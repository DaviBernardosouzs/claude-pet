"""Ponto de entrada do hook no pacote autonomo: so a biblioteca padrao, para iniciar rapido a cada ferramenta do Claude Code."""
import os, sys

if __name__ == "__main__":
    try:
        sys.path.insert(0, os.path.join(getattr(sys, "_MEIPASS", ""), "claude_pet"))
        import hook                    # claude_pet/hook.py, copiado como dado (nao importa o Qt)
        hook.main()
    except Exception:
        pass
    sys.exit(0)
