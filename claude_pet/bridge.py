"""Recebe eventos dos hooks do Claude Code por um socket unix local."""
import json, os
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer

def sock_path() -> str:
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "claude-pet.sock")

class Bridge(QObject):
    event = Signal(dict)

    def __init__(self):
        super().__init__()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        QLocalServer.removeServer(sock_path())
        self.ok = self.server.listen(sock_path())
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while (c := self.server.nextPendingConnection()):
            buf = bytearray()
            def read(c=c, buf=buf):
                buf.extend(bytes(c.readAll()))
            c.readyRead.connect(read)
            c.disconnected.connect(lambda c=c, buf=buf: self._done(c, buf))

    def _done(self, c, buf):
        buf.extend(bytes(c.readAll()))
        for line in bytes(buf).decode("utf-8", "replace").splitlines():
            try:
                self.event.emit(json.loads(line))
            except ValueError:
                pass
        c.deleteLater()
