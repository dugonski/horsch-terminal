"""Testes do Horsch Terminal, só com a biblioteca padrão (unittest).

Rode na pasta do app:  python -m unittest discover -s tests -t . -v

Tudo roda contra o SAP simulado (src/simulacao.py), numa pasta de usuário
temporária: os testes não tocam no SAP, nem no seu sap.ini, histórico ou log.
"""
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

# Pasta de usuário de mentira, antes de importar qualquer coisa de src/.
HOME = tempfile.mkdtemp(prefix="horsch-terminal-testes-")
os.environ["HOME"] = os.environ["USERPROFILE"] = HOME

from src import sap, simulacao  # noqa: E402

sap.SIMULAR = True
simulacao.time.sleep = lambda *_: None  # o SAP simulado não precisa fingir demora


def carregar_macro(nome):
    """Carrega macros/<nome>.py do mesmo jeito que o app."""
    import importlib.util

    caminho = os.path.join(RAIZ, "macros", nome + ".py")
    especificacao = importlib.util.spec_from_file_location("macros_" + nome, caminho)
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo
