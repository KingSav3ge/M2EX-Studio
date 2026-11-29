"""Shut Qt down in order at the end of a run: PySide6 crashed on exit when the
QApplication outlived the widgets the tests left behind."""
import gc


def pytest_sessionfinish(session, exitstatus):
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in QApplication.topLevelWidgets():
        w.close()
        w.deleteLater()
    QApplication.processEvents()
    QApplication.sendPostedEvents(None, 0)
    gc.collect()
    app.processEvents()
