#!/usr/bin/env python3
"""检查打包产物的 Tcl/Tk 与随包 Python 运行时布局。

用产物内的 _tkinter、Tcl 共享库与 _tcl_data 实际初始化一次 Tcl 解释器，核对
info patchlevel 与 _tcl_data/init.tcl 要求的版本一致。运行时未注入、Tcl 库被运行时的
同名文件覆盖，或 _tcl_data 与 _tkinter 不配套时，这一步在构建阶段失败。

用法：python scripts/check_bundle.py <bundle>
  Windows / Linux: dist/Copree
  macOS: dist/Copree.app
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from bundle_layout import meipass_dir, runtime_dir

_SMOKE_SCRIPT = """\
import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path

meipass = Path(sys.argv[1]).resolve()
suffixes = tuple(importlib.machinery.EXTENSION_SUFFIXES)
search_dirs = [meipass] + sorted(
    path for path in meipass.glob("python3.*/lib-dynload") if path.is_dir()
)
candidates = [
    path
    for directory in search_dirs
    for path in directory.iterdir()
    if path.is_file() and path.name.startswith("_tkinter") and path.name.endswith(suffixes)
]
if not candidates:
    raise SystemExit("产物内缺少 _tkinter 扩展模块（_MEIPASS 根目录或 python3.x/lib-dynload）")

if os.name == "nt":
    dll_dir = os.add_dll_directory(str(meipass))

extension_path = candidates[0]

loader = importlib.machinery.ExtensionFileLoader("_tkinter", str(extension_path))
spec = importlib.util.spec_from_loader("_tkinter", loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)
sys.modules["_tkinter"] = module

import tkinter

tcl = tkinter.Tcl()
print("extension=" + os.path.realpath(module.__file__))
print("patchlevel=" + tcl.eval("info patchlevel"))
print("library=" + tcl.eval("info library"))
"""

_LAUNCHER_CANDIDATES = ("python.exe", "bin/python3", "bin/python")


def _fail(message: str) -> None:
    print(f"bundle check failed: {message}", file=sys.stderr)
    raise SystemExit(1)


def _read_tcl_requirement(init_tcl: Path) -> str:
    match = re.search(
        r"package require -exact Tcl\s+([0-9]+(?:\.[0-9]+)+)",
        init_tcl.read_text(encoding="utf-8", errors="replace"),
    )
    if not match:
        _fail(f"{init_tcl} 中找不到 package require -exact Tcl 版本")
    return match.group(1)


def _check_runtime(meipass: Path) -> None:
    runtime_root = runtime_dir(meipass)
    if not runtime_root.is_dir():
        _fail(f"缺少随包 Python 运行时：{runtime_root}")
    if not any((runtime_root / name).is_file() for name in _LAUNCHER_CANDIDATES):
        _fail(f"随包 Python 运行时里没有解释器：{runtime_root}")
    conflicts = [
        path.name
        for path in runtime_root.iterdir()
        if path.is_file()
        and (
            re.fullmatch(r"python3\d+\.dll", path.name)
            or (path.name.startswith("libpython3") and (".so" in path.name or ".dylib" in path.name))
        )
        and (meipass / path.name).exists()
    ]
    if conflicts:
        _fail(
            "根目录出现了随包解释器的同名库 "
            + "、".join(sorted(conflicts))
            + "：运行时的二进制被 PyInstaller 收集进了根目录"
        )


def _check_tcl_library(meipass: Path) -> None:
    search_dirs = [meipass]
    resources = meipass.parent / "Resources"
    if resources.is_dir():
        search_dirs.append(resources)
    candidates: list[Path] = []
    for directory in search_dirs:
        candidates.extend(directory.glob("tcl*.dll"))
        candidates.extend(directory.glob("libtcl*.so*"))
        candidates.extend(directory.glob("libtcl*.dylib"))
        candidates.extend(
            directory / name for name in ("Tcl", "Tcl.framework") if (directory / name).exists()
        )
    if not candidates:
        _fail("产物根目录缺少 Tcl 共享库（tcl86t.dll、libtcl8.6.so、libtcl8.6.dylib 或 Tcl.framework）")


def _smoke_env(meipass: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["TCL_LIBRARY"] = str(meipass / "_tcl_data")
    env["TK_LIBRARY"] = str(meipass / "_tk_data")
    if sys.platform == "win32":
        env["PATH"] = os.pathsep.join(
            filter(None, [str(meipass), env.get("PATH", "")])
        )
    elif sys.platform == "darwin":
        env["DYLD_LIBRARY_PATH"] = os.pathsep.join(
            filter(None, [str(meipass), env.get("DYLD_LIBRARY_PATH", "")])
        )
    else:
        env["LD_LIBRARY_PATH"] = os.pathsep.join(
            filter(None, [str(meipass), env.get("LD_LIBRARY_PATH", "")])
        )
    return env


def _same_path(left: str, right: Path) -> bool:
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def _under_dir(path: str, directory: Path) -> bool:
    real_path = os.path.normcase(os.path.realpath(path))
    real_dir = os.path.normcase(os.path.realpath(directory))
    try:
        return os.path.commonpath([real_path, real_dir]) == real_dir
    except ValueError:  # Windows 不同盘符
        return False


def _smoke_tcl(meipass: Path, expected_version: str) -> None:
    meipass = meipass.resolve()
    try:
        result = subprocess.run(
            [sys.executable, "-c", _SMOKE_SCRIPT, str(meipass)],
            env=_smoke_env(meipass),
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        _fail(f"无法运行 Tcl 初始化检查：{exc}")
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        _fail("产物内的 _tkinter 无法初始化 Tcl：\n" + "\n".join(lines[-6:]))
    values = dict(
        line.split("=", 1) for line in result.stdout.splitlines() if "=" in line
    )
    extension = values.get("extension")
    patchlevel = values.get("patchlevel")
    library = values.get("library")
    if not extension or not patchlevel or not library:
        _fail(f"Tcl 初始化检查缺少输出：{result.stdout.strip() or result.stderr.strip()}")
    if not _under_dir(extension, meipass):
        _fail(f"Tcl 初始化加载了产物外的 _tkinter：{extension}（期望位于 {meipass} 下）")
    if patchlevel != expected_version:
        _fail(
            f"Tcl 实际版本 {patchlevel} 与 _tcl_data/init.tcl 要求的 {expected_version} 不一致"
        )
    if not _same_path(library, meipass / "_tcl_data"):
        _fail(f"Tcl 库路径不是产物内的 _tcl_data：{library}")
    print(f"bundle check ok: Tcl {patchlevel}（_tkinter 与 _tcl_data 均来自产物）")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass

    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("用法: python scripts/check_bundle.py <bundle 目录>", file=sys.stderr)
        return 2
    try:
        meipass = meipass_dir(Path(args[0]))
    except ValueError as exc:
        _fail(str(exc))

    init_tcl = meipass / "_tcl_data" / "init.tcl"
    if not init_tcl.is_file():
        _fail(f"缺少 Tcl 数据目录：{init_tcl}")
    if not (meipass / "_tk_data").is_dir():
        _fail(f"缺少 Tk 数据目录：{meipass / '_tk_data'}")
    expected_version = _read_tcl_requirement(init_tcl)
    _check_tcl_library(meipass)
    _check_runtime(meipass)
    _smoke_tcl(meipass, expected_version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
