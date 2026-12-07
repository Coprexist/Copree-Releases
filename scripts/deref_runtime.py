"""把 runtime/python 里的符号链接解引用成实体文件。

为什么需要这一步
----------------
PyInstaller 的 datas 复制默认保留符号链接，而 python-build-standalone 的 install_only
布局里 `bin/python3` 指向 `python3.12`。macOS 上 COLLECT 会先把
`_internal/python/bin` 误建成普通文件，随后再写 `bin/` 下的条目就
`NotADirectoryError: [Errno 20] Not a directory`——2026-12-07 的 mac 构建失败即此。

解引用还有一层好处：产物里的解释器不再依赖相对链接。安装器解压、dmg 拷贝、
用户移动安装目录、把 tar.gz 解到别的路径，链接断了就是一个能启动但跑不了脚本的包。

用法：python scripts/deref_runtime.py [目录，默认 runtime/python]
"""
import os
import shutil
import sys
from pathlib import Path


def _symlinks(root: Path) -> list[Path]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in (*dirnames, *filenames):
            path = Path(dirpath) / name
            if path.is_symlink():
                found.append(path)
    return found


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "runtime/python")
    if not root.is_dir():
        print(f"跳过：{root} 不存在（没跑 fetch）")
        return 0

    resolved = 0
    for path in _symlinks(root):
        target = path.resolve()
        if not target.exists():
            return f"符号链接指向不存在的目标：{path} -> {target}" and 1
        path.unlink()
        if target.is_dir():
            shutil.copytree(target, path)
        else:
            shutil.copy2(target, path)
        resolved += 1

    leftover = _symlinks(root)
    if leftover:
        print(f"仍有 {len(leftover)} 个符号链接未解引用：{leftover[:3]}", file=sys.stderr)
        return 1

    print(f"{root}: 解引用 {resolved} 个符号链接")
    return 0


if __name__ == "__main__":
    sys.exit(main())
