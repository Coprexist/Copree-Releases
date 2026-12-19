"""
后端服务生命周期控制器
=======================
与界面解耦：只负责 启动 / 停止 / 健康轮询 / 日志泵，
通过 `poll()` 返回状态迁移事件，由主窗口驱动 UI 刷新。

后端运行在一条常驻事件循环线程里：启动失败或停止后重试仍复用同一条循环，
模块导入时创建的 asyncio.Queue / Event 不会因为换了循环而报
"bound to a different event loop"。启动时由控制器先绑定端口，失败时给出
可执行的错误说明（被占用 / 被系统保留），不再让 uvicorn 直接退出线程。

健康检查在后台线程执行，避免阻塞 tkinter 主线程导致界面卡顿。
"""
from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request

from . import logging_utils

# 注意：server_core 在导入时会加载整个后端（FastAPI 应用），
# 因此改为在启动协程内延迟导入，保证启动器窗口能立刻出现。

# ── 服务状态 ──
STATE_STOPPED = "stopped"      # 已停止
STATE_STARTING = "starting"    # 启动中
STATE_RUNNING = "running"      # 运行中
STATE_STOPPING = "stopping"    # 停止中

# ── 迁移事件（poll 返回值）──
EVENT_STARTED = STATE_RUNNING          # 启动完成 → 运行中
EVENT_STOPPED = STATE_STOPPED          # 停止完成
EVENT_FAILED = "failed"                # 启动失败
EVENT_CRASHED = "crashed"              # 运行中异常退出

_ACTIVE_STATES = (STATE_STARTING, STATE_RUNNING, STATE_STOPPING)


def _port_error_message(port: int, exc: OSError) -> str:
    """把绑定失败翻译成用户可执行的说明。"""
    code = getattr(exc, "winerror", None) or exc.errno
    text = str(exc)
    lowered = text.lower()
    if code in (48, 98, 10048) or "address already in use" in lowered or "通常每个套接字地址" in text:
        return f"启动失败：端口 {port} 已被占用。请关闭占用该端口的程序，或在「设置」中更换端口。"
    if code in (13, 10013) or "permission" in lowered or "访问权限" in text or "访问套接字" in text:
        return (
            f"启动失败：端口 {port} 已被占用，或被系统保留/禁止访问。"
            "请关闭占用该端口的程序，或在「设置」中更换端口，例如 5228 或 18000。"
        )
    return f"启动失败：无法监听 127.0.0.1:{port}（{text}）。请在「设置」中更换端口。"


class ServerController:
    """服务状态机：stopped → starting → running → stopping → stopped。"""

    def __init__(self, port: int = 8000):
        self.server = None
        self.thread: threading.Thread | None = None
        self.state = STATE_STOPPED
        self.port = port
        # 复用别的实例已经起好的服务（第二个启动器 / 上次没退干净）
        self.external = False
        # 最近一次启动失败的用户可读说明；成功启动时清空。
        self.failure_message = ""

        self._health_ok = False
        self._health_lock = threading.Lock()
        self._health_checker: threading.Thread | None = None
        self._start_time = 0.0
        self._start_seq = 0

        self._loop: asyncio.AbstractEventLoop | None = None
        self._loop_ready = threading.Event()
        self._serve_future: asyncio.Future | None = None

    # ── 状态查询 ──

    def is_active(self) -> bool:
        return self.state in _ACTIVE_STATES

    def is_running(self) -> bool:
        return self.state == STATE_RUNNING

    # ── 常驻事件循环 ──

    def _ensure_loop(self) -> bool:
        """确保后端事件循环线程在跑；返回循环是否可用。"""
        if self.thread is not None and self.thread.is_alive() and self._loop is not None:
            return True
        self._loop_ready.clear()
        self._loop = None
        self.thread = threading.Thread(
            target=self._loop_thread, daemon=True, name="copree-backend-loop")
        self.thread.start()
        if not self._loop_ready.wait(5.0):
            return False
        return self._loop is not None

    def _loop_thread(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._loop_ready.set()
        try:
            loop.run_forever()
        finally:
            try:
                tasks = [task for task in asyncio.all_tasks(loop) if not task.done()]
                for task in tasks:
                    task.cancel()
                if tasks:
                    loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
            except Exception:
                pass
            try:
                loop.close()
            finally:
                self._loop = None

    def shutdown(self) -> None:
        """应用退出时停掉事件循环线程。"""
        loop = self._loop
        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout=2.0)
        self.thread = None

    # ── 启动 / 停止 ──

    def start(self) -> None:
        """启动后端服务（幂等：已在运行则忽略）。

        后端导入较重（FastAPI 应用），放入常驻事件循环执行，
        主线程（界面）立即返回，窗口不会卡在"启动中"。
        健康检查在独立后台线程执行，不阻塞 tkinter 主循环。
        """
        if self.state in _ACTIVE_STATES:
            return
        # 端口上已经有 Copree 后端在跑：直接附着。再起一份只会得到
        # [Errno 10048] address already in use，然后「服务异常退出」。
        if self._probe_health(0.6):
            self.external = True
            self.state = STATE_RUNNING
            self.failure_message = ""
            return
        self.state = STATE_STARTING
        self.external = False
        self.failure_message = ""
        self._health_ok = False
        self._start_time = time.monotonic()
        self._start_seq += 1
        seq = self._start_seq
        self._health_checker = None
        self._serve_future = None

        logging_utils.setup_logging()
        if not self._ensure_loop() or self._loop is None:
            self.state = STATE_STOPPED
            self.failure_message = "后台事件循环未能启动。请重新打开启动器后再试。"
            raise RuntimeError(self.failure_message)
        loop = self._loop
        self._serve_future = asyncio.run_coroutine_threadsafe(self._serve_session(), loop)

        # 启动后台健康探测线程，避免同步阻塞主线程
        self._health_checker = threading.Thread(
            target=self._health_probe_loop, args=(seq,), daemon=True)
        self._health_checker.start()

    def _port_in_use(self) -> bool:
        """端口上是否已有监听服务。Windows 的 SO_REUSEADDR 允许重复绑定，先连一次确认。"""
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=0.3):
                return True
        except OSError:
            return False

    def _bind_socket(self) -> socket.socket:
        """在进入 uvicorn 前绑定端口，把绑定失败留在控制器里处理。

        Windows 不设置 SO_REUSEADDR：它允许两个监听套接字绑同一端口；默认行为
        在端口被占用时直接失败，TIME_WAIT 下的连接也不妨碍重启。POSIX 保留
        SO_REUSEADDR 以避免 TIME_WAIT 误报；活跃监听仍会让 bind 失败。
        """
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", self.port))
        except OSError:
            sock.close()
            # Windows 上被占用的端口以 WSAEACCES 报出，和系统保留端口同一个错误码；
            # 能连上说明确实有服务在监听，改按「已占用」报告。
            if os.name == "nt" and self._port_in_use():
                raise OSError(10048, "address already in use") from None
            raise
        return sock

    async def _serve_session(self) -> None:
        """在常驻事件循环里跑一次后端服务；结束（停止或失败）后返回。"""
        try:
            sock = self._bind_socket()
        except OSError as exc:
            self.failure_message = _port_error_message(self.port, exc)
            logging_utils.log_queue.put(self.failure_message)
            return

        try:
            from server_core import create_server
        except BaseException:
            try:
                sock.close()
            except OSError:
                pass
            self._log_exception()
            self.failure_message = "启动失败：后端模块加载失败，详见下方日志。"
            return

        # 后端导入时会执行自己的 dictConfig 日志配置，清掉 GUI 的队列处理器；
        # 这里补挂回去（与后端的文件/控制台处理器共存），保证日志进面板。
        logging_utils.attach_queue_handler()

        try:
            server = create_server(port=self.port, log_level="info", log_config=None)
            self.server = server
            # 导入或绑定期间用户已要求停止 → 启动后立即退出
            if self.state != STATE_STARTING:
                server.should_exit = True
            await server.serve(sockets=[sock])
        except BaseException:
            self._log_exception()
            if not self.failure_message:
                self.failure_message = "启动失败：后端异常退出，详见下方日志。"
        finally:
            self.server = None
            try:
                sock.close()
            except OSError:
                pass

    def _log_exception(self) -> None:
        """把异常堆栈送进日志队列（界面可见）与标准错误（打包调试可见）。"""
        tb = traceback.format_exc()
        for line in tb.splitlines():
            logging_utils.log_queue.put(line)
        if sys.stderr is not None:
            try:
                sys.stderr.write(tb + "\n")
                sys.stderr.flush()
            except Exception:
                pass

    def _health_probe_loop(self, seq: int) -> None:
        """后台健康探测线程：每秒尝试一次 HTTP 健康检查，直到成功或服务结束。

        结果通过 self._health_ok（线程安全标志）通知 poll()，主线程零阻塞。
        """
        while True:
            time.sleep(0.5)  # 首次 0.5s 后开始探测

            # 已不在启动态（用户取消 / 启动失败 / 已运行 / 已重新启动）→ 退出
            if self.state != STATE_STARTING or self._start_seq != seq:
                return

            # 本次服务的协程已结束 → poll() 会处理失败
            future = self._serve_future
            if future is None or future.done():
                return

            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2):
                    pass
                # 探测成功 → 标记健康，poll() 下次轮询会消费
                with self._health_lock:
                    self._health_ok = True
                return  # 使命完成，退出探测线程
            except Exception:
                # 探测失败 → 继续重试
                continue

    def _probe_health(self, timeout: float) -> bool:
        """同步探一下端口上是不是已经有后端在跑（只在启动前调用，最多几百毫秒）。"""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=timeout):
                return True
        except Exception:
            return False

    def stop(self) -> None:
        """请求优雅停止（仅对启动中 / 运行中生效）。"""
        if self.state not in (STATE_STARTING, STATE_RUNNING):
            return
        if self.external:
            # 别人的服务不归我们关，只解除附着
            self.external = False
            self.state = STATE_STOPPED
            return
        self.state = STATE_STOPPING
        server = self.server
        if server is not None:
            server.should_exit = True

    # ── 周期推进（由界面定时调用）──

    def _session_done(self) -> bool:
        future = self._serve_future
        return future is None or future.done()

    def poll(self) -> str | None:
        """
        推进状态机；发生状态迁移时返回事件名，否则返回 None。
        事件：EVENT_STARTED / EVENT_STOPPED / EVENT_FAILED / EVENT_CRASHED

        注意：所有 I/O（网络请求）已移至后台线程，此方法始终非阻塞。
        """
        if self.state == STATE_STARTING:
            # 检查后台线程是否已探测到健康
            with self._health_lock:
                if self._health_ok:
                    self.state = STATE_RUNNING
                    return EVENT_STARTED
            # 服务协程已结束且未成功 → 启动失败
            if self._session_done():
                self.state = STATE_STOPPED
                return EVENT_FAILED
            return None

        if self.state == STATE_RUNNING:
            # 外部附着的服务不由我们监控；运行中协程结束 → 服务崩溃
            if self.external:
                return None
            if self._session_done():
                self.state = STATE_STOPPED
                return EVENT_CRASHED
            return None

        if self.state == STATE_STOPPING:
            if self._session_done():
                self.state = STATE_STOPPED
                return EVENT_STOPPED
            return None

        return None

    # ── 日志泵 ──

    def pump_logs(self) -> list[str]:
        """排空日志队列，返回新产生的日志行列表。"""
        msgs: list[str] = []
        try:
            while True:
                msgs.append(logging_utils.log_queue.get_nowait())
        except Exception:
            pass
        return msgs
