"""Confere o número da versão (VERSAO no main.py) no GitHub Actions.

    python .github/versao.py pr <branch de destino>   PR para a main: a versão tem de subir
    python .github/versao.py tag <tag>                 tag v0.11.5-alpha: tem de bater com o VERSAO

Sem a versão nova, o /atualizar das pessoas não percebe que há mudança.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.atualizador import mais_nova, versao_do_codigo  # noqa: E402

# No runner Windows a saída é cp1252: sem isto, acentos e setas derrubam o script.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def versao_atual():
    with open("main.py", encoding="utf-8") as arquivo:
        return versao_do_codigo(arquivo.read())


def versao_em(ramo):
    texto = subprocess.run(["git", "show", "origin/%s:main.py" % ramo], capture_output=True, text=True, check=True).stdout
    return versao_do_codigo(texto)


def falhar(mensagem):
    print("::error file=main.py::" + mensagem)
    sys.exit(1)


def main():
    modo, alvo = sys.argv[1], sys.argv[2]
    atual = versao_atual()
    if not atual:
        falhar("não achei VERSAO = \"...\" no main.py")
    if modo == "pr":
        anterior = versao_em(alvo)
        if not mais_nova(atual, anterior):
            falhar("a versão precisa subir antes de entrar na %s: está %s, e a %s já tem %s. "
                   "Mude VERSAO no main.py (ex.: chore: versao x.y.z)." % (alvo, atual, alvo, anterior))
        print("versão %s -> %s: ok" % (anterior, atual))
    elif modo == "tag":
        if alvo.lstrip("v") != atual:
            falhar("a tag %s não bate com VERSAO = \"%s\" no main.py" % (alvo, atual))
        print("tag %s = VERSAO: ok" % alvo)
    else:
        falhar("modo desconhecido: %s" % modo)


if __name__ == "__main__":
    main()
