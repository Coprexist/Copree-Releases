"""启动器守卫：控制器的事件循环复用、端口错误提示与分段控件实现。

不加载 tkinter / customtkinter：只测与界面无关的部分，三平台构建机都能跑。

跑法：
    python scripts/check_launcher.py
"""
import asyncio
import contextlib
import io
import os
import socket
import sys
import threading
import time
import types

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

failures: list[str] = []


def check(label: str, ok: bool, detail="") -> None:
    print(("  OK   " if ok else "  FAIL ") + label + ("" if ok else " :: " + str(detail)))
    if not ok:
        failures.append(label)


# ── 1. 端口错误分类 ──
from gui_app.controller import (  # noqa: E402
    EVENT_FAILED, EVENT_STARTED, EVENT_STOPPED, ServerController, STATE_STOPPED,
    _port_error_message,
)

msg = _port_error_message(8000, OSError(10048, "address already in use"))
check("端口占用给出更换端口提示", "已被占用" in msg and "设置" in msg, msg)
msg = _port_error_message(8000, PermissionError(13, "access denied"))
check("端口保留 / 权限错误给出更换端口示例", "系统保留" in msg and "5228" in msg, msg)
msg = _port_error_message(8000, PermissionError(10013, "access denied"))
check("WSAEACCES 同时说明占用与保留", "已被占用" in msg and "系统保留" in msg and "5228" in msg, msg)
msg = _port_error_message(8000, OSError(9999, "other failure"))
check("未知绑定错误保留原始原因", "无法监听 127.0.0.1:8000" in msg and "other failure" in msg, msg)

# ── 2. 分段控件使用 CTkSegmentedButton（子按钮圆角角由控件处理，不再露方形底色） ──
widgets = open(os.path.join(ROOT, "gui_app", "widgets.py"), encoding="utf-8").read()
check("PillSwitch 基于 CTkSegmentedButton", "class PillSwitch(ctk.CTkSegmentedButton):" in widgets)
check("PillSwitch 提供 retheme", "def retheme(self)" in widgets)

# ── 3. 启动失败与重试复用同一条事件循环 ──
loop_ids: list[int] = []
fail_once = {"value": True}
created = threading.Event()


class FakeServer:
    def __init__(self, port):
        self.port = port
        self.should_exit = False

    async def serve(self, sockets=None):
        loop_ids.append(id(asyncio.get_running_loop()))
        assert sockets and len(sockets) == 1
        created.set()
        if fail_once["value"]:
            fail_once["value"] = False
            raise RuntimeError("fake startup failure")
        while not self.should_exit:
            await asyncio.sleep(0.02)


fake = types.ModuleType("server_core")
fake.create_server = lambda port=8000, log_level="info", log_config=None: FakeServer(port)
sys.modules["server_core"] = fake


def wait_event(controller: ServerController, timeout: float = 5.0):
    end = time.time() + timeout
    while time.time() < end:
        event = controller.poll()
        if event:
            return event
        time.sleep(0.02)
    raise AssertionError("waiting for controller event timed out")


blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
blocker.bind(("127.0.0.1", 0))
blocker.listen(5)
port = blocker.getsockname()[1]


def _drain_blocker():
    while True:
        try:
            conn, _ = blocker.accept()
            conn.close()
        except OSError:
            return


threading.Thread(target=_drain_blocker, daemon=True).start()
c = ServerController(port=port)
c.start()
event = wait_event(c)
check("端口被占用时启动失败", event == EVENT_FAILED, event)
check("失败说明写入控制器", "已被占用" in c.failure_message, c.failure_message)
c.shutdown()
blocker.close()

probe = socket.socket()
probe.bind(("127.0.0.1", 0))
free_port = probe.getsockname()[1]
probe.close()
fail_once["value"] = True
c = ServerController(port=free_port)
with contextlib.redirect_stderr(io.StringIO()):
    c.start()
    event = wait_event(c)
check("首次启动失败返回 failed", event == EVENT_FAILED, event)
first_loop = loop_ids[-1] if loop_ids else 0
created.clear()
c.start()
check("重试时后端服务真的启动", created.wait(5.0))
with c._health_lock:
    c._health_ok = True
event = wait_event(c)
check("重试启动成功", event == EVENT_STARTED, event)
check("重试复用同一条事件循环", bool(loop_ids) and loop_ids[-1] == first_loop, (first_loop, loop_ids))
c.stop()
event = wait_event(c)
check("停止返回 stopped", event == EVENT_STOPPED, event)
check("停止后状态归零", c.state == STATE_STOPPED, c.state)
c.shutdown()

print()
if failures:
    print("FAILED: " + "；".join(failures))
    raise SystemExit(1)
print("launcher checks ok")
