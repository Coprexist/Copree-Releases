"""PyInstaller 产物布局：定位运行期的 _MEIPASS 目录。

Windows 与 Linux 的产物是 dist/<产品>，运行期内容在 _internal；
macOS 的产物是 dist/<产品>.app，运行期内容在 Contents/Frameworks。
调用方也可以直接传入 _MEIPASS 目录本身。
"""
from __future__ import annotations

import sys
from pathlib import Path


def meipass_dir(bundle: Path) -> Path:
    """返回产物的 _MEIPASS 目录；布局无法识别时抛出 ValueError。"""
    internal = bundle / "_internal"
    if internal.is_dir():
        return internal
    frameworks = bundle / "Contents" / "Frameworks"
    if frameworks.is_dir():
        return frameworks
    if (bundle / "_tcl_data").is_dir():
        return bundle
    raise ValueError(
        f"无法定位 _MEIPASS：{bundle} 下没有 _internal、Contents/Frameworks 或 _tcl_data"
    )


def runtime_dir(meipass: Path) -> Path:
    """随包 Python 运行时的注入目录。

    Windows 与 Linux 为 _MEIPASS/python。macOS 的 _MEIPASS/python 是 PyInstaller
    bootloader 加载 Python 共享库的路径，不能占用；运行时改放 Contents/MacOS/python，
    与 _MEIPASS/python 一样可由脚本沙箱的随包解释器候选路径找到。
    """
    if sys.platform == "darwin":
        return meipass.parent / "MacOS" / "python"
    return meipass / "python"
