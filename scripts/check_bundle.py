#!/usr/bin/env python3
"""打包产物守卫：随包 Python 运行时与 PyInstaller 收集的 Tcl/Tk 不能混用。

用法：python scripts/check_bundle.py <bundle 目录>
  Windows / Linux: dist/Copree
  macOS: dist/Copree.app/Contents/Frameworks

runtime/python 带有 Python 3.12 的二进制（python.exe、python312.dll、_tkinter.pyd、
tcl86t.dll 等）。把它作为 datas 交给 PyInstaller 时，PyInstaller 会对这些二进制做依赖
分析，把 runtime 的 Tcl/Tk 与打包解释器的同名库混进 _MEIPASS 根目录，运行期 _tkinter
加载的 Tcl 就与 _tcl_data/init.tcl 要求的版本不一致。运行时必须在 PyInstaller 之后
原样注入，根目录的 Tcl/Tk 只能来自打包解释器。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def _fail(message: str) -> None:
    print(f"bundle check failed: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python scripts/check_bundle.py <bundle 目录>", file=sys.stderr)
        return 2

    bundle = Path(sys.argv[1])
    meipass = bundle / "_internal" if (bundle / "_internal").is_dir() else bundle

    init_tcl = meipass / "_tcl_data" / "init.tcl"
    if not init_tcl.is_file():
        _fail(f"缺少 Tcl 数据目录：{init_tcl}")
    match = re.search(
        r"package require -exact Tcl\s+([0-9]+(?:\.[0-9]+)+)",
        init_tcl.read_text(encoding="utf-8", errors="replace"),
    )
    if not match:
        _fail(f"{init_tcl} 中找不到 package require -exact Tcl 版本")
    tcl_version = match.group(1)
    if not (meipass / "_tk_data").is_dir():
        _fail(f"缺少 Tk 数据目录：{meipass / '_tk_data'}")

    runtime = meipass / "python"
    if not runtime.is_dir():
        _fail(f"缺少随包 Python 运行时：{runtime}")
    if not any((runtime / name).is_file() for name in ("python.exe", "bin/python3", "bin/python")):
        _fail(f"随包 Python 运行时里没有解释器：{runtime}")

    conflicting = []
    for path in runtime.iterdir():
        if not path.is_file():
            continue
        is_python_lib = re.fullmatch(r"python3\d+\.dll", path.name) or (
            path.name.startswith("libpython3") and ".so" in path.name
        )
        if is_python_lib and (meipass / path.name).exists():
            conflicting.append(path.name)
    if conflicting:
        _fail(
            "根目录出现了随包解释器的同名库 "
            + "、".join(sorted(conflicting))
            + "：runtime/python 的二进制被 PyInstaller 收集进了根目录"
        )

    tcl_libs = sorted(
        list(meipass.glob("tcl*.dll"))
        + list(meipass.glob("libtcl*.so*"))
        + list(meipass.glob("libtcl*.dylib"))
    )
    if not tcl_libs:
        _fail("根目录没有 Tcl 共享库（如 tcl86t.dll 或 libtcl8.6.so）")
    for lib in tcl_libs:
        data = lib.read_bytes()
        if tcl_version.encode() not in data and tcl_version.encode("utf-16le") not in data:
            _fail(f"{lib.name} 与 _tcl_data/init.tcl 要求的 Tcl {tcl_version} 不一致")

    print(f"bundle check ok: Tcl {tcl_version} 与根目录库一致，runtime/python 独立于根目录")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
