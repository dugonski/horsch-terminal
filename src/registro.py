"""Registro (log) do que o app fez e dos erros, em ~/.horsch-terminal/log.txt.

Serve para entender uma falha depois: o /log abre o arquivo para você mandar.
Guarda comandos, macros, itens que falharam (com o rastro do erro) e quedas do app.
Nunca grava senhas: o /login só registra se deu certo ou a mensagem de erro do SAP.
O arquivo fica com até ~1 MB; ao passar disso, o anterior vira log.1.txt.
"""
import logging
import logging.handlers
import os
import platform
import sys

from .credenciais import PASTA

ARQUIVO = os.path.join(PASTA, "log.txt")
TAMANHO_MAXIMO = 1024 * 1024

_registro = logging.getLogger("horsch-terminal")
_registro.addHandler(logging.NullHandler())  # sem iniciar() (ex.: nos testes), não grava nada
_registro.propagate = False
_registro.setLevel(logging.INFO)


class _Rotativo(logging.handlers.RotatingFileHandler):
    def rotation_filename(self, nome):
        # log.txt.1 vira log.1.txt, que abre com dois cliques no Bloco de Notas
        base, numero = nome.rsplit(".", 1)
        raiz, extensao = os.path.splitext(base)
        return "%s.%s%s" % (raiz, numero, extensao)


def iniciar(versao, simulando=False):
    """Liga a gravação em arquivo. Se não der para gravar, o app segue sem log."""
    try:
        os.makedirs(PASTA, exist_ok=True)
        arquivo = _Rotativo(ARQUIVO, maxBytes=TAMANHO_MAXIMO, backupCount=1, encoding="utf-8")
    except OSError:
        return
    arquivo.setFormatter(logging.Formatter("%(asctime)s %(levelname)-5s %(message)s", "%Y-%m-%d %H:%M:%S"))
    _registro.addHandler(arquivo)
    info("--- app aberto · v%s%s · Python %s (%d bits) · %s", versao, " · simulação" if simulando else "",
         platform.python_version(), 64 if sys.maxsize > 2 ** 32 else 32, platform.platform())


def info(mensagem, *argumentos):
    # Formatado aqui: textos com % vindos do SAP ou da lista não quebram o registro.
    _registro.info(mensagem % argumentos if argumentos else mensagem)


def erro(mensagem, excecao=None):
    """Registra um erro; com a exceção, grava também o rastro (onde no código falhou)."""
    rastro = None
    if isinstance(excecao, BaseException) and excecao.__traceback__ is not None:
        rastro = (type(excecao), excecao, excecao.__traceback__)
        mensagem += ": %s: %s" % (type(excecao).__name__, excecao)
    elif excecao is not None:
        mensagem += ": %s" % excecao
    _registro.error(mensagem, exc_info=rastro)
