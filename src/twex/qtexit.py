"""Take the windows down before Python does.

A closed window stays in memory as long as its buttons' functions hold on to it. Python would then destroy it, with all
its widgets, after the application object, and Qt can crash there. The more windows and pages, the more often.
"""
from __future__ import annotations

import atexit

_registered = False


def tidy() -> int:
    """Destroy every window still there, while the application is. Gives how many."""
    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication
    import shiboken6
    if QApplication.instance() is None:
        return 0
    QThreadPool.globalInstance().waitForDone(3000)       # jobs report to the windows
    n = 0
    for w in QApplication.topLevelWidgets():
        if shiboken6.isValid(w) and w.parent() is None:
            shiboken6.delete(w)
            n += 1
    return n


def at_exit() -> None:
    """Have tidy run as Python ends. PySide's own clean-up registered first, so it runs after this."""
    global _registered
    if not _registered:
        _registered = True
        atexit.register(tidy)
