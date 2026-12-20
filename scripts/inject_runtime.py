#!/usr/bin/env python3
"""把随包 Python 运行时注入 PyInstaller 产物。

runtime/python 带有 python312.dll、_tkinter.pyd、tcl86t.dll 等二进制。把这个目录作为
datas 交给 PyInstaller 时，PyInstaller 会重新归类这些文件并做依赖分析，把运行时版本的
Tcl/Tk 与打包解释器的同名库写进 _MEIPASS 根目录。根目录的 _tkinter 由打包解释器加载，
_tcl_data 也来自打包解释器；运行时库覆盖同名文件后，启动器会在 ctk.CTk() 处报 Tcl
版本冲突。因此本脚本在 PyInstaller 完成后把目录原样复制到 _MEIPASS/python（macOS 为
Contents/MacOS/python，避开 bootloader 加载 Python 共享库的 _MEIPASS/python），三平台共用。

用法：python scripts/inject_runtime.py --runtime runtime/python --bundle dist/Copree
  macOS: --bundle dist/Copree.app
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from bundle_layout import meipass_dir, runtime_dir

_LAUNCHER_CANDIDATES = ("python.exe", "bin/python3", "bin/python")


def _interpreter(runtime_root: Path) -> Path:
    for relative in _LAUNCHER_CANDIDATES:
        candidate = runtime_root / relative
        if candidate.is_file():
            return candidate
    raise ValueError(f"随包运行时里没有解释器：{runtime_root}")


def _verify_interpreter(interpreter: Path) -> None:
    try:
        result = subprocess.run(
            [str(interpreter), "-c", "import sys; print(sys.version.split()[0])"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"随包解释器无法启动：{interpreter}（{exc}）") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"随包解释器无法启动：{interpreter}（{detail}）")
    print(f"runtime ok: {result.stdout.strip()}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass

    parser = argparse.ArgumentParser(description="把随包 Python 运行时注入 PyInstaller 产物。")
    parser.add_argument(
        "--runtime", type=Path, default=Path("runtime/python"),
        help="运行时目录（默认 runtime/python）",
    )
    parser.add_argument(
        "--bundle", type=Path, required=True,
        help="PyInstaller 产物：Windows/Linux 的 dist/<产品>，macOS 的 dist/<产品>.app",
    )
    args = parser.parse_args(argv)

    runtime_root = args.runtime
    if not runtime_root.is_dir():
        print(
            f"缺少运行时目录：{runtime_root}（先运行 scripts/python_runtime.py fetch）",
            file=sys.stderr,
        )
        return 1
    try:
        meipass = meipass_dir(args.bundle)
        interpreter = _interpreter(runtime_root)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    target = runtime_dir(meipass)
    if target.exists() or target.is_symlink():
        print(f"replacing existing runtime target: {target}", file=sys.stderr)
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)

    shutil.copytree(runtime_root, target)
    print(f"runtime injected: {target}")
    try:
        _verify_interpreter(target / interpreter.relative_to(runtime_root))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
