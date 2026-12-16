"""Horsch Terminal: terminal para executar macros do SAP GUI.

Abra com `python main.py` (ou pelo horsch-terminal.cmd). Só usa a biblioteca
padrão do Python 3.8 ou mais novo: não precisa instalar nenhum pacote.
"""
import os
import sys

from src import registro, sap
from src.app import App

VERSAO = "0.11.11-alpha"


def main():
    # --simular executa as macros sem o SAP, para testar o app.
    sap.SIMULAR = "--simular" in sys.argv[1:]
    raiz = os.path.dirname(os.path.abspath(__file__))
    registro.iniciar(VERSAO, sap.SIMULAR)
    try:
        App(VERSAO, raiz).executar()
    except Exception as erro:
        # Queda do app: o rastro vai para o registro, e a tela mostra onde achá-lo.
        registro.erro("o app fechou por um erro inesperado", erro)
        print("\nO Horsch Terminal fechou por um erro inesperado: %s" % erro)
        print("Detalhes em %s (digite /log na próxima vez para abrir)." % registro.ARQUIVO)
        sys.exit(1)
    registro.info("app fechado")


if __name__ == "__main__":
    main()
