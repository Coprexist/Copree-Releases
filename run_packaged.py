"""
EXE 打包专用启动入口：图形化界面（tkinter）。
支持 --minimized 参数启动时最小化到托盘；--backend-smoke 供构建期冒烟，不启动图形界面。
"""
import sys

if __name__ == "__main__":
    if "--backend-smoke" in sys.argv:
        from backend_smoke import main as backend_smoke_main

        raise SystemExit(backend_smoke_main(sys.argv[sys.argv.index("--backend-smoke") + 1:]))

    from gui import CopreeGUI

    start_minimized = "--minimized" in sys.argv
    gui = CopreeGUI(start_minimized=start_minimized)
    gui.run()
