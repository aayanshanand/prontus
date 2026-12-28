"""Single instance and tray controls via a per-user local Qt pipe."""
from __future__ import annotations

import json
import uuid

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def name(cfg):
    return "prontus-" + uuid.uuid5(uuid.NAMESPACE_URL, str(cfg.home.resolve()).casefold()).hex


def send(cfg, message):
    _app = QCoreApplication.instance() or QCoreApplication([])
    socket = QLocalSocket()
    socket.connectToServer(name(cfg))
    if not socket.waitForConnected(500):
        return None
    socket.write(json.dumps(message).encode() + b"\n")
    socket.flush()
    if not socket.waitForReadyRead(3000):
        return {"ok": False, "message": "No reply from Prontus"}
    try:
        return json.loads(bytes(socket.readAll()))
    except ValueError:
        return {"ok": False, "message": "Invalid response from Prontus"}


def serve(window):
    server = QLocalServer(window)
    server.setSocketOptions(QLocalServer.UserAccessOption)

    def receive(socket):
        if socket.bytesAvailable() > 32768:
            socket.abort()
            return
        if not socket.canReadLine():
            return
        try:
            data = json.loads(bytes(socket.readLine()))
            command = data.get("do")
            if not isinstance(command, str) or len(command) > 64:
                raise ValueError("Invalid command")
            if command in ("window", "show"):
                if hasattr(window, "dashboard"):
                    window.dashboard.open_home()
                else:
                    window.reveal()
            elif command == "stop":
                window.stop()
            elif command == "picture":
                folder = window.cfg.home / "pictures"
                folder.mkdir(exist_ok=True, parents=True)
                if not window.grab().save(str(folder / "prontus.png")):
                    raise ValueError("Could not save the window")
            elif command == "ask" and window.cfg.allow_scripts:
                text = data.get("text")
                if not isinstance(text, str) or not 0 < len(text) <= 4000 or window.busy or window.listening:
                    raise ValueError("Invalid request or Prontus is busy")
                window.entry.setText(text)
                window.status.setText("A script supplied this request. Review it before pressing Run.")
                window.reveal()
            else:
                raise ValueError("Unsupported command or script requests disabled")
            response = {"ok": True}
        except (AttributeError, ValueError, OSError) as exc:
            response = {"ok": False, "message": str(exc)}
        socket.write(json.dumps(response).encode())
        socket.disconnectFromServer()

    def accept():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            socket.setReadBufferSize(32769)
            socket.readyRead.connect(lambda s=socket: receive(s))
            socket.disconnected.connect(socket.deleteLater)
            QTimer.singleShot(5000, socket, socket.abort)
            receive(socket)

    server.newConnection.connect(accept)
    if not server.listen(name(window.cfg)):
        raise OSError(server.errorString())
    return server
