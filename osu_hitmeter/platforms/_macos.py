"""macOS：用 PyObjC 设置 NSWindow 的点击穿透与显示层级。

PyObjC 通过 pip 安装（pyobjc-framework-Cocoa）。没有安装时优雅降级，
悬浮窗仍可正常显示，只是鼠标穿透不可用。
"""

NSFloatingWindowLevel = 3
NSStatusWindowLevel = 25


def _ns_window(root):
    import objc
    view = objc.objc_object(c_void_p=int(root.winfo_id()))
    return view.window()


def prepare_window(root):
    """让窗口浮在所有空间上，并尽量置顶。"""
    try:
        from AppKit import (NSWindowCollectionBehaviorCanJoinAllSpaces,
                            NSWindowCollectionBehaviorStationary,
                            NSWindowCollectionBehaviorIgnoresCycle)
        win = _ns_window(root)
        win.setLevel_(NSFloatingWindowLevel)
        behavior = (NSWindowCollectionBehaviorCanJoinAllSpaces |
                    NSWindowCollectionBehaviorStationary |
                    NSWindowCollectionBehaviorIgnoresCycle)
        win.setCollectionBehavior_(behavior)
        win.setOpaque_(False)
        win.setHasShadow_(False)
        return True
    except Exception:
        return False


def set_click_through(root, enable):
    try:
        win = _ns_window(root)
        win.setIgnoresMouseEvents_(bool(enable))
        return True
    except Exception:
        return False
