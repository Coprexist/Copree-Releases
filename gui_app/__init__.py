"""
Copree 桌面启动器 GUI 包
=========================
分层结构：
- theme        设计令牌（青碧色品牌色 / 圆角 / 字体）
- widgets      可复用组件（状态点 / 卡片 / 日志面板 / 模式切换）
- controller   后端服务生命周期（启动 / 停止 / 健康轮询 / 日志泵）
- main         主窗口（CopreeGUI）

对外公开入口保持 `from gui import CopreeGUI` 兼容不变。
`CopreeGUI` 延迟导入：只测控制器时不必加载 customtkinter / tkinter。
"""
from __future__ import annotations

__all__ = ["CopreeGUI"]


def __getattr__(name: str):
    if name == "CopreeGUI":
        from .main import CopreeGUI
        return CopreeGUI
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
