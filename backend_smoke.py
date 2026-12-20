"""冻结产物的后端导入冒烟。

构建完成后在无界面模式下导入 server_core 与 app 下的全部模块，并调用登录请求用到的
auth_scheme_of 延迟导入链。后端模块以源码文件形式放在 _MEIPASS/app，标准库与第三方依赖
必须由 PyInstaller 在构建期收集；任一模块缺失时本冒烟返回 1。

用法：Copree --backend-smoke [--report PATH]
"""
from __future__ import annotations

import argparse
import importlib
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "app"
    return Path(__file__).resolve().parent / "backend" / "app"


def _module_names(app_dir: Path) -> list[str]:
    names: list[str] = []
    for path in sorted(app_dir.rglob("*.py")):
        if "__pycache__" in path.parts or "_vendor" in path.parts:
            continue
        parts = list(path.relative_to(app_dir).with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts.pop()
        names.append(".".join(["app", *parts]))
    return names


def _write_report(path: Path | None, text: str) -> None:
    if path is not None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"无法写入报告：{exc}", file=sys.stderr)
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            stream.write(text)
            stream.flush()
        except (OSError, ValueError):
            pass


def run(report_path: Path | None = None) -> int:
    lines: list[str] = []
    failures: list[tuple[str, str]] = []
    app_dir = _app_dir()
    package_root = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )
    data_dir = package_root / "data"
    data_existed = data_dir.exists()

    try:
        import server_core  # noqa: F401  设置后端环境，加载 app.main、路由与中间件

        lines.append("server_core: ok")
        from app.services.agent.api_config_resolver import auth_scheme_of

        scheme = auth_scheme_of(SimpleNamespace(protocol="", kind="llm"))
        if scheme != "api-key":
            failures.append(("auth_scheme_of", f"返回了意外值 {scheme!r}"))
        else:
            lines.append("auth_scheme_of: ok (api-key)")
        from app.utils.pure.qr import png_b64

        if not png_b64("https://coprexist.com"):
            failures.append(("qr.png_b64", "没有生成二维码 PNG"))
        else:
            lines.append("qr.png_b64: ok")

        modules = _module_names(app_dir)
        if not modules:
            failures.append(("app", f"没有找到后端模块：{app_dir}"))
        for name in modules:
            if name == "app.main":
                continue
            try:
                importlib.import_module(name)
            except BaseException as exc:  # noqa: BLE001
                detail = f"{type(exc).__name__}: {exc}".splitlines()[0][:200]
                failures.append((name, detail))
        lines.append(f"backend modules: {len(modules)} imported")
    except BaseException as exc:  # noqa: BLE001
        detail = f"{type(exc).__name__}: {exc}".splitlines()[0][:300]
        failures.append(("setup", detail))
    finally:
        if not data_existed and data_dir.exists():
            shutil.rmtree(data_dir, ignore_errors=True)

    lines.append("result: ok" if not failures else f"result: failed ({len(failures)})")
    for name, detail in failures[:30]:
        lines.append(f"FAIL {name}: {detail}")
    if len(failures) > 30:
        lines.append(f"... 另有 {len(failures) - 30} 项失败")
    _write_report(report_path, "\n".join(lines) + "\n")
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="Copree --backend-smoke",
        description="导入冻结产物内的 server_core 与后端全部模块，检查依赖是否齐全。",
    )
    parser.add_argument("--report", type=Path, help="把检查结果同时写入该文件")
    args = parser.parse_args(argv)
    return run(args.report)
