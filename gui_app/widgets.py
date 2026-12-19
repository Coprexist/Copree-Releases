"""
Copree 启动器可复用 UI 组件
=============================
精致、专业的 UI 组件，细节体现品质。
"""
from __future__ import annotations

import customtkinter as ctk

from . import theme


class StatusDot(ctk.CTkFrame):
    """状态指示点（带微妙的发光效果感）。"""

    def __init__(self, master, size: int = 10, color: str = theme.STATUS_STOPPED):
        super().__init__(
            master,
            width=size,
            height=size,
            corner_radius=max(1, size // 2),
            fg_color=color,
        )
        self._size = size

    def set_color(self, color: str) -> None:
        self.configure(fg_color=color)


class Card(ctk.CTkFrame):
    """白色圆角卡片（精致版）：细微边框 + 干净圆角。"""

    def __init__(self, master, corner_radius: int = theme.RADIUS_CARD, **kwargs):
        super().__init__(
            master,
            corner_radius=corner_radius,
            fg_color=theme.SURFACE,
            border_color=theme.BORDER,
            border_width=1,
            **kwargs,
        )

    def retheme(self) -> None:
        self.configure(fg_color=theme.SURFACE, border_color=theme.BORDER)


class PillSwitch(ctk.CTkSegmentedButton):
    """胶囊式多选切换。

    基于 CustomTkinter 自带的 CTkSegmentedButton：每个分段按钮铺满轨道，由
    background_corner_colors 把外侧角交还给父级底色。原先用 CTkFrame 包一排
    CTkButton，子按钮的矩形画布会在外层圆角外露出方形底色。
    """

    _BTN_WIDTH = 64
    _BTN_HEIGHT = 32

    def __init__(self, master, items: list[tuple[str, str]], command=None,
                 btn_width: int | None = None):
        self._items = list(items)
        self._value_to_label = {value: label for value, label in self._items}
        self._value_by_label = {label: value for value, label in self._items}
        # CTkSegmentedButton 自己占用 _command 字段，界面回调另存。
        self._ui_command = command
        btn_width = btn_width or self._BTN_WIDTH
        super().__init__(
            master,
            values=[label for _, label in self._items],
            command=self._on_select,
            width=btn_width * len(self._items) + 12,
            height=self._BTN_HEIGHT,
            corner_radius=theme.RADIUS_PILL,
            border_width=2,
            font=(theme.FONT_UI, 11),
            fg_color=theme.ELEVATED,
            selected_color=theme.PRIMARY,
            selected_hover_color=theme.PRIMARY_HOVER,
            unselected_color=theme.SURFACE,
            unselected_hover_color=theme.BORDER,
            text_color=theme.TEXT_SECONDARY,
            text_color_disabled=theme.TEXT_MUTED,
        )
        self._value = self._items[0][0] if self._items else ""
        if self._items:
            self.set(self._value_to_label[self._value], from_variable_callback=True)

    def _on_select(self, label: str) -> None:
        value = self._value_by_label.get(label)
        if value is None:
            return
        self._value = value
        if self._ui_command is not None:
            self._ui_command(value)

    def get_value(self) -> str:
        return self._value

    def set_value(self, value: str, notify: bool = True) -> None:
        label = self._value_to_label.get(value)
        if label is None:
            return
        self._value = value
        if self.get() != label:
            self.set(label, from_variable_callback=True)
        if notify and self._ui_command is not None:
            self._ui_command(value)

    def retheme(self) -> None:
        self.configure(
            fg_color=theme.ELEVATED,
            selected_color=theme.PRIMARY,
            selected_hover_color=theme.PRIMARY_HOVER,
            unselected_color=theme.SURFACE,
            unselected_hover_color=theme.BORDER,
            text_color=theme.TEXT_SECONDARY,
            text_color_disabled=theme.TEXT_MUTED,
        )


class LogPanel(Card):
    """日志面板（精致版）：干净的标题栏 + 舒适的阅读体验。"""

    _RENDER_BATCH_LIMIT = 60

    def __init__(self, master, header_widget=None):
        super().__init__(master)
        self._lines: list[tuple[str, str, bool]] = []
        self._detailed = False
        self._batch_remaining = self._RENDER_BATCH_LIMIT

        # ── 标题栏（精致排版）──
        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=20, pady=(12, 4))
        self.header_frame.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            self.header_frame, text="运行日志",
            font=(theme.FONT_UI, 12, "bold"),
            text_color=theme.TEXT_PRIMARY, anchor="w")
        self.title_label.grid(row=0, column=0, sticky="w")

        self.hint_label = ctk.CTkLabel(
            self.header_frame, text="",
            font=(theme.FONT_UI, 10),
            text_color=theme.TEXT_MUTED, anchor="e")
        self.hint_label.grid(row=0, column=1, sticky="e", padx=(8, 0))

        if header_widget is not None:
            self.set_header_widget(header_widget)

        # ── 日志文本框（舒适阅读）──
        self._text = ctk.CTkTextbox(
            self,
            font=(theme.FONT_MONO, theme.FONT_LOG_SIZE),
            fg_color=theme.ELEVATED,
            text_color=theme.LOG_DEFAULT,
            corner_radius=theme.RADIUS_TEXTBOX,
            border_width=0,
            wrap="word",
            padx=12,
            pady=10,
        )
        self._text.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self._text.configure(state="disabled")

        # 日志级别着色
        for tag, color in self._tag_colors().items():
            self._text._textbox.tag_config(tag, foreground=color)

        self.set_detailed(False)

    def set_header_widget(self, widget) -> None:
        widget.grid(row=0, column=2, sticky="e", padx=(10, 0))

    def reset_batch(self) -> None:
        self._batch_remaining = self._RENDER_BATCH_LIMIT

    def append(self, msg: str, key: bool = False) -> None:
        tag = theme.classify_log(msg)
        self._lines.append((msg, tag, key))
        if self._detailed or key or theme.is_brief_error(msg):
            if self._batch_remaining > 0:
                self._raw_insert(msg, tag)
                self._batch_remaining -= 1

    def set_detailed(self, detailed: bool) -> None:
        was_detailed = self._detailed
        self._detailed = bool(detailed)
        self.hint_label.configure(
            text="全部日志" if self._detailed else "关键状态")
        if was_detailed and not self._detailed:
            self._render()
        elif not was_detailed and self._detailed:
            self._append_hidden_lines()

    def clear(self) -> None:
        self._lines.clear()
        self._render()

    def set_log_font_size(self, size: int) -> None:
        self._text.configure(font=(theme.FONT_MONO, size))

    def retheme(self) -> None:
        self.configure(fg_color=theme.SURFACE, border_color=theme.BORDER)
        self.title_label.configure(text_color=theme.TEXT_PRIMARY)
        self.hint_label.configure(text_color=theme.TEXT_MUTED)
        self._text.configure(
            fg_color=theme.ELEVATED, text_color=theme.LOG_DEFAULT)
        for tag, color in self._tag_colors().items():
            self._text._textbox.tag_config(tag, foreground=color)

    def get_all_text(self) -> str:
        return "\n".join(msg for msg, _, _ in self._lines)

    @staticmethod
    def _tag_colors() -> dict[str, str]:
        return {
            "info": theme.LOG_DEFAULT,
            "ok": theme.LOG_OK,
            "warn": theme.LOG_WARN,
            "error": theme.LOG_ERROR,
        }

    def _raw_insert(self, msg: str, tag: str) -> None:
        self._text.configure(state="normal")
        self._text.insert("end", msg + "\n", tag)
        self._text.see("end")
        self._text.configure(state="disabled")

    def _append_hidden_lines(self) -> None:
        self._text.configure(state="normal")
        for msg, tag, key in self._lines:
            if not key and not theme.is_brief_error(msg):
                self._text.insert("end", msg + "\n", tag)
        self._text.see("end")
        self._text.configure(state="disabled")

    def _render(self) -> None:
        self._text.configure(state="normal")
        self._text.delete("1.0", "end")
        for msg, tag, key in self._lines:
            if self._detailed or key or theme.is_brief_error(msg):
                self._text.insert("end", msg + "\n", tag)
        self._text.see("end")
        self._text.configure(state="disabled")
