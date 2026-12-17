"""Application entry point for PhotoPrint Pro with single-instance & clean-exit support."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from app import __app_name__, __version__
from app.ui.main_window import MainWindow

_INSTANCE_KEY = "PhotoPrintPro_SingleInstance_v1"


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(True)

    # Single-instance check: if already running, bring existing window to front and exit
    probe = QLocalSocket()
    probe.connectToServer(_INSTANCE_KEY)
    if probe.waitForConnected(250):
        probe.write(b"RAISE")
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        return 0

    # Clean up any stale socket from an abnormal previous exit
    QLocalServer.removeServer(_INSTANCE_KEY)
    server = QLocalServer(app)
    server.listen(_INSTANCE_KEY)

    try:
        win = MainWindow()

        def _on_new_connection() -> None:
            sock = server.nextPendingConnection()
            if sock:
                sock.waitForReadyRead(100)
                sock.close()
            win.showNormal()
            win.raise_()
            win.activateWindow()

        server.newConnection.connect(_on_new_connection)
        win.show()
        code = app.exec()
        server.close()
        return code
    except Exception as exc:
        server.close()
        QMessageBox.critical(None, f"{__app_name__} Error", f"Fatal startup error:\n{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
