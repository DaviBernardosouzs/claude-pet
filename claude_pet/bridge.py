"""Recebe eventos dos hooks do Claude Code por um socket unix local (e devolve respostas Sim/Nao)."""
import json, os
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer

def sock_path() -> str:
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "claude-pet.sock")

class AskHandle:
    """Conexao aberta de um hook que espera resposta."""
    def __init__(self, conn, id_: str):
        self.conn, self.id, self.done = conn, id_, False

    def answer(self, decision: str):
        """decision: 'allow' | 'deny' | '' (devolve ao terminal)."""
        if self.done:
            return
        self.done = True
        if decision:
            self.conn.write((json.dumps({"decision": decision}) + "\n").encode()); self.conn.flush()
        self.conn.disconnectFromServer()

class Bridge(QObject):
    event = Signal(dict)
    ask = Signal(dict, object)      # mensagem, AskHandle
    ask_cancelled = Signal(str)     # id: o hook desistiu (timeout, Ctrl+C, resposta dada no terminal)

    def __init__(self):
        super().__init__()
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        QLocalServer.removeServer(sock_path())
        self.ok = self.server.listen(sock_path())
        self.server.newConnection.connect(self._accept)

    def _accept(self):
        while (c := self.server.nextPendingConnection()):
            st = {"buf": bytearray(), "ask": None}
            c.readyRead.connect(lambda c=c, st=st: self._read(c, st))
            c.disconnected.connect(lambda c=c, st=st: self._closed(c, st))

    def _read(self, c, st):
        st["buf"].extend(bytes(c.readAll()))
        while b"\n" in st["buf"]:
            line, _, rest = bytes(st["buf"]).partition(b"\n")
            st["buf"] = bytearray(rest)
            try:
                msg = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue
            if msg.get("ask"):
                st["ask"] = AskHandle(c, str(msg.get("id", "")))
                self.ask.emit(msg, st["ask"])
            else:
                self.event.emit(msg)

    def _closed(self, c, st):
        self._read(c, st)
        h = st["ask"]
        if h is not None and not h.done:
            h.done = True
            self.ask_cancelled.emit(h.id)
        c.deleteLater()
