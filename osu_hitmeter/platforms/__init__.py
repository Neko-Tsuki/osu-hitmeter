"""按平台选择鼠标穿透 / 窗口增强实现。"""

import sys

if sys.platform.startswith("win"):
    from ._windows import set_click_through, prepare_window
elif sys.platform == "darwin":
    from ._macos import set_click_through, prepare_window
else:
    from ._linux import set_click_through, prepare_window

__all__ = ["set_click_through", "prepare_window"]
