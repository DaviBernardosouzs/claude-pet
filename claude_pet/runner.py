"""Executor do Claude Code em modo stream-json (um processo vivo por conversa ou tarefa)."""
import json, os, shutil, sys
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from . import history
from .hook import describe

MODE_NAMES = {"acceptEdits": "aceitar edições", "plan": "só planejar", "auto": "automático", "manual": "perguntar sempre", "dontAsk": "não perguntar"}

def session_updates(suggestions: list) -> list:
    """Sugestoes do Claude (setMode, addRules, addDirectories) com o destino forcado para 'session': vale so ate fechar a conversa."""
    out = []
    for sg in suggestions or []:
        if isinstance(sg, dict) and sg.get("type") in ("setMode", "addRules", "addDirectories"):
            if sg.get("type") == "setMode" and sg.get("mode") not in MODE_NAMES:
                continue                                    # nunca sobe para "sem travas" por este botao
            out.append({**sg, "destination": "session"})
    return out

def session_label(suggestions: list) -> str:
    """Texto curto do botao: o que 'permitir nesta sessao' realmente libera."""
    for sg in session_updates(suggestions):
        t = sg["type"]
        if t == "setMode":
            return f"Modo «{MODE_NAMES[sg['mode']]}» nesta sessão"
        if t == "addDirectories":
            return "Liberar " + ", ".join(sg.get("directories", [])[:2]) + " nesta sessão"
        if t == "addRules":
            r = (sg.get("rules") or [{}])[0]
            return f"Sempre permitir {r.get('toolName', 'isto')}" + (f" em {r['ruleContent']}" if r.get("ruleContent") else "") + " nesta sessão"
    return ""

class RunnerAsk:
    """Pedido de permissao de uma ferramenta, vindo do Claude que o chat esta rodando."""
    chat = True

    def __init__(self, runner, request_id: str, tool: str, tool_input: dict, suggestions: list = None):
        self.runner, self.id, self.tool, self.input, self.done = runner, request_id, tool, tool_input, False
        self.suggestions = suggestions or []

    def answer(self, decision: str):
        if self.done:
            return
        self.done = True
        if decision == "session":
            body = {"behavior": "allow", "updatedInput": self.input, "updatedPermissions": session_updates(self.suggestions)}
        elif decision == "allow":
            body = {"behavior": "allow", "updatedInput": self.input}
        else:
            msg = "O usuário recusou no claude-pet." if decision == "deny" else "Sem resposta do usuário no claude-pet."
            body = {"behavior": "deny", "message": msg}
        self.runner._reply(self.id, body)

class ClaudeRunner(QObject):
    """Mantem um `claude` vivo em modo stream-json: respostas em streaming, permissoes respondidas pelo pet,
    troca de modelo, Claude in Chrome e retomada de sessoes antigas."""
    delta = Signal(str)
    tool = Signal(str)
    started = Signal()
    finished = Signal(bool)
    permission = Signal(dict, object)      # resumo para a caixa Sim/Nao, RunnerAsk
    permission_gone = Signal(str)
    usage = Signal(dict)                   # contexto e custo depois de cada resposta

    def __init__(self, cwd: str):
        super().__init__()
        self.cwd = cwd
        self.session_id: str | None = None
        self.model = ""                    # "" = padrao do Claude Code
        self.chrome = False
        self.prompt = ""                  # texto do perfil do projeto, somado ao prompt de sistema (--append-system-prompt)
        self.mcp_off: list = []            # nomes de MCPs sem ferramentas neste chat (--disallowedTools mcp__<nome>)
        self.computer = False              # controle do PC (mouse, teclado, tela); desligado = as ferramentas nem sao carregadas
        self.mode = ""                     # "" | manual | acceptEdits | plan
        self._proc: QProcess | None = None
        self._buf = ""
        self._err = ""
        self._turn = False
        self._got_text = False
        self._asks: dict[str, RunnerAsk] = {}
        self.ctx_tokens = 0                # tokens no contexto agora
        self.ctx_window = 0                # janela do modelo
        self.cost_total = 0.0              # US$ desta conversa
        self._cost_seen = 0.0

    @property
    def busy(self) -> bool:
        return self._turn

    # ---- processo
    def _spawn(self):
        args = ["--print", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--include-partial-messages", "--permission-prompts", "host", "--permission-prompt-tool", "stdio"]
        if self.model:
            args += ["--model", self.model]
        args += ["--chrome"] if self.chrome else ["--no-chrome"]
        if self.prompt:
            args += ["--append-system-prompt", self.prompt]
        if self.mcp_off:
            from .mcps import disallowed
            args += ["--disallowedTools"] + disallowed(self.mcp_off)
        if self.computer:
            keep = ("XDG_RUNTIME_DIR", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "XDG_SESSION_TYPE", "QT_QPA_PLATFORM", "HOME", "PATH")
            env = {k: v for k, v in os.environ.items() if k in keep or k.startswith("CLAUDE_PET_")}     # o Claude Code nao repassa tudo aos MCPs
            from .launch import module_cmd
            cmd, cargs = module_cmd("claude_pet.computer.server")
            cfg = json.dumps({"mcpServers": {"pet-computer": {"command": cmd, "args": cargs, "env": env}}})
            args += ["--mcp-config", cfg, "--allowedTools", "mcp__pet-computer"]      # a aprovacao de cada acao e do pet, nao do Claude
        if self.mode:
            args += ["--permission-mode", self.mode]
        if self.session_id:
            args += ["--resume", self.session_id]
        p = self._proc = QProcess(self)
        p.setWorkingDirectory(self.cwd)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self._read)
        p.readyReadStandardError.connect(lambda: setattr(self, "_err", (self._err + bytes(p.readAllStandardError()).decode("utf-8", "replace"))[-600:]))
        p.finished.connect(lambda code, _s, p=p: self._exited(p, code))
        self._buf = ""; self._err = ""
        p.start("claude", args)
        self._write({"type": "control_request", "request_id": "pet-init", "request": {"subtype": "initialize"}})

    def _write(self, obj: dict):
        if self._proc:
            self._proc.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())

    def _reply(self, request_id: str, body: dict):
        self._asks.pop(request_id, None)
        self._write({"type": "control_response", "response": {"subtype": "success", "request_id": request_id, "response": body}})

    def pid(self) -> int:
        return int(self._proc.processId()) if self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning else 0

    def stop(self):
        """Encerra o processo (a sessao continua no disco e pode ser retomada)."""
        for a in list(self._asks.values()):
            a.done = True; self.permission_gone.emit(a.id)
        self._asks.clear()
        p, self._proc = self._proc, None
        if p:
            p.finished.disconnect(); p.kill()
        if self._turn:
            self._turn = False; self.finished.emit(False)

    def reset(self):
        self.stop(); self.session_id = None
        self.ctx_tokens = 0; self.cost_total = 0.0; self._cost_seen = 0.0

    def restart_next(self):
        """Mudou modelo/Chrome/modo: o processo atual e descartado e o proximo envio retoma a sessao."""
        if not self._turn:
            self.stop()

    # ---- conversa
    def ask(self, prompt: str):
        if self._turn:
            return
        if not shutil.which("claude"):
            self.delta.emit("`claude` não foi encontrado no PATH."); self.finished.emit(False); return
        if self._proc is None:
            self._spawn()
        self._got_text = False; self._turn = True
        self._write({"type": "user", "message": {"role": "user", "content": prompt}, "parent_tool_use_id": None})
        self.started.emit()

    def cancel(self):
        if not self._turn:
            return
        self._write({"type": "control_request", "request_id": "pet-int", "request": {"subtype": "interrupt"}})
        QTimer.singleShot(2500, lambda: self._turn and self.stop())      # se nao parar, mata

    # ---- leitura
    def _read(self):
        self._buf += bytes(self._proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self._buf = self._buf.split("\n")
        for line in lines:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            t = ev.get("type")
            if t == "system" and ev.get("subtype") == "init" and ev.get("session_id"):
                self.session_id = ev["session_id"]
            elif t == "stream_event":
                d = ev.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta":
                    self._got_text = True; self.delta.emit(d["text"])
            elif t == "assistant":
                for blk in ev.get("message", {}).get("content", []):
                    if isinstance(blk, dict) and blk.get("type") == "tool_use":
                        self.tool.emit(describe(blk.get("name", ""), blk.get("input") or {}))
            elif t == "control_request":
                self._control(ev)
            elif t == "control_cancel_request":
                a = self._asks.pop(ev.get("request_id", ""), None)
                if a:
                    a.done = True; self.permission_gone.emit(a.id)
            elif t == "result":
                self.session_id = ev.get("session_id", self.session_id)
                if not self._got_text and ev.get("result"):
                    self.delta.emit(ev["result"])
                self._read_usage(ev)
                self._turn = False
                if self.session_id:
                    from .sessions import make_visible
                    make_visible(self.session_id)          # a conversa entra no historico normal do Claude
                    from . import sessions
                    if sessions.broken:
                        self.delta.emit("\n\n> ⚠ O Claude Code mudou o formato das sessões: esta conversa pode não aparecer no histórico dele. Rode `claude-pet doctor`."); sessions.broken = False
                self.finished.emit(not ev.get("is_error", False))

    def _read_usage(self, ev: dict):
        """Contexto = entrada + cache da ultima chamada; janela = a do modelo que mais trabalhou; custo acumulado."""
        try:
            u = ev.get("usage") or {}
            it = (u.get("iterations") or [u])[-1]
            self.ctx_tokens = int(it.get("input_tokens", 0)) + int(it.get("cache_read_input_tokens", 0)) + int(it.get("cache_creation_input_tokens", 0))
            mu = ev.get("modelUsage") or {}
            if mu:
                main = max(mu.values(), key=lambda m: m.get("inputTokens", 0) + m.get("cacheReadInputTokens", 0) + m.get("outputTokens", 0))
                self.ctx_window = int(main.get("contextWindow") or self.ctx_window or 200_000)
            total = float(ev.get("total_cost_usd") or 0.0)
            self.cost_total += (total - self._cost_seen) if total >= self._cost_seen else total
            self._cost_seen = total
        except (TypeError, ValueError):
            return
        self.usage.emit({"ctx": self.ctx_tokens, "window": self.ctx_window, "cost": self.cost_total})

    def _control(self, ev: dict):
        rq = ev.get("request", {})
        rid = ev.get("request_id", "")
        if rq.get("subtype") == "can_use_tool":
            from .hook import ask_summary
            tool, inp = rq.get("tool_name", ""), rq.get("input") or {}
            q, detail, danger = ask_summary(tool, inp)
            sugg = rq.get("permission_suggestions") or []
            ask = RunnerAsk(self, rid, tool, inp, sugg); self._asks[rid] = ask
            self.permission.emit({"question": q, "detail": detail, "danger": danger, "always": "" if danger else session_label(sugg),
                                  "cwd": history.os.path.basename(self.cwd.rstrip("/")), "id": rid}, ask)
        else:
            self._write({"type": "control_response", "response": {"subtype": "error", "request_id": rid, "error": "nao suportado pelo claude-pet"}})

    def _exited(self, proc, code):
        try:
            self._exited_inner(proc, code)
        except RuntimeError:
            pass                      # o executor ja foi apagado (fechando o app): nada a fazer

    def _exited_inner(self, proc, code):
        if proc is not self._proc:
            return
        self._proc = None
        for a in list(self._asks.values()):
            a.done = True; self.permission_gone.emit(a.id)
        self._asks.clear()
        if self._turn:
            self._turn = False
            if self._err.strip():
                self.delta.emit("\n\n⚠ " + self._err.strip().splitlines()[-1])
            self.finished.emit(False)
