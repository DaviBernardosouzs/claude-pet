"""Humor do bichinho ao longo do dia: animado depois de testes que passam, desanimado depois de erros seguidos, cansado depois de horas de trabalho."""
import time

HAPPY_S, SAD_S, TIRED_S = 10 * 60, 15 * 60, 4 * 3600

class Mood:
    def __init__(self, now=time.monotonic):
        self.now = now; self.start = now(); self.fail = 0; self.good = 0; self.last_fail = 0.0; self.last_good = 0.0; self.tired_said = False

    def event(self, kind: str):
        t = self.now()
        if kind == "fail":
            self.fail += 1; self.good = 0; self.last_fail = t
        elif kind == "ok":
            self.good += 1; self.fail = 0; self.last_good = t

    def hours(self) -> float:
        return (self.now() - self.start) / 3600

    def state(self) -> str:
        t = self.now()
        if self.fail >= 3 and t - self.last_fail < SAD_S:
            return "sad"
        if self.good >= 2 and t - self.last_good < HAPPY_S:
            return "happy"
        if t - self.start > TIRED_S:
            return "tired"
        return "normal"

    def idle_anim(self) -> str:
        return {"sad": "error", "happy": "happy", "tired": "idle-breathe"}.get(self.state(), "idle")

    def tired_message(self):
        """Uma vez por sessao, depois de horas de trabalho."""
        if not self.tired_said and self.now() - self.start > TIRED_S:
            self.tired_said = True
            return f"Já são {int(self.hours())} h de trabalho. Que tal uma pausa?"
        return None

def greeting(hour: int) -> str:
    return "Bom dia!" if 5 <= hour < 12 else "Boa tarde!" if 12 <= hour < 18 else "Boa noite!"
