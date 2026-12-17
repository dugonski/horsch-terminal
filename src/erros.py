"""Erros e avisos explicados: o que aconteceu, por quê e o que fazer.

    ✕  SAP não encontrado                                  <- título (erro: vermelho)
       O SAP Logon não está aberto, ou está aberto sem...  <- causa

       → Abra o SAP e faça login, ou digite /login         <- passos; `trechos` em branco
       → Depois, ↑ + Enter roda o mesmo comando de novo

Erros conhecidos (SAP fechado, scripting desligado, planilha aberta no Excel, sem
internet...) viram um texto escrito para quem usa o app; os outros mostram a mensagem
como veio, com a dica de mandar o /log. O detalhe técnico vai sempre para o log.
"""
import os
import textwrap
import unicodedata

from .tela import BOM

ERRO, AVISO = "erro", "aviso"
LARGURA = 86  # largura do bloco, se a tela deixar

# Cores de cada nível: (fundo, título, texto, ícone).
_CORES = {
    ERRO: ("48;2;40;14;18", "1;38;2;255;210;214", "38;2;220;180;185", "✕"),
    AVISO: ("48;2;42;34;14", "1;38;2;245;215;140", "38;2;215;195;150", "!"),
}

REPETIR = "Depois, `↑` + `Enter` roda o mesmo comando de novo"
MANDAR_LOG = "Se continuar, mande o `/log` para quem cuida do app"


class Problema:
    def __init__(self, titulo, causa=(), passos=(), nivel=ERRO):
        """causa: linhas de texto. passos: linhas com `trechos` que saem em branco."""
        self.titulo, self.nivel = titulo, nivel
        self.causa = [causa] if isinstance(causa, str) else list(causa)
        self.passos = list(passos)

    def __str__(self):
        return " · ".join([self.titulo] + self.causa)


def _sem_acento(texto):
    texto = unicodedata.normalize("NFKD", str(texto).lower())
    return "".join(letra for letra in texto if not unicodedata.combining(letra))


def explicar(erro, titulo="Não foi possível concluir", planilha=None):
    """O Problema de um erro. titulo: o que dizer quando o erro não é conhecido.
    planilha: o caminho do .xlsx, para nomear o arquivo quando ele está aberto."""
    if isinstance(erro, Problema):
        return erro
    texto = str(erro).strip()
    simples = _sem_acento(texto)
    if "sap nao encontrado" in simples:
        return Problema("SAP não encontrado",
                        "O SAP Logon não está aberto, ou está aberto sem nenhuma sessão logada.",
                        ["Abra o SAP e faça login, ou digite `/login`", REPETIR,
                         "Ainda não funciona? `/diagnostico` mostra em que passo falha"])
    if "scripting" in simples and ("indisponivel" in simples or "habilitado" in simples):
        return Problema("O SAP não deixa o app controlar a tela",
                        "O SAP GUI Scripting está desligado neste computador.",
                        ["No SAP: `Alt+F12` > Opções > Acessibilidade e scripts > Scripting",
                         "Marque `Habilitar scripting` e desmarque os dois avisos abaixo",
                         "Se a opção estiver cinza, a TI precisa liberar o scripting no servidor"])
    if "feche o arquivo no excel" in simples or "aberto e bloqueado" in simples:
        nome = os.path.basename(planilha) if planilha else "A planilha"
        return Problema("A planilha está aberta no Excel",
                        "%s está aberta e o Windows não deixa o app usar o arquivo." % nome,
                        ["Feche o arquivo no Excel e rode de novo com `↑` + `Enter`"])
    if "github" in simples:
        return Problema("Sem acesso ao GitHub",
                        "A versão nova não foi baixada. O app continua na versão atual e funciona normal.",
                        ["Confira a internet ou a VPN e tente de novo mais tarde",
                         "Se a rede da empresa bloqueia o GitHub, peça à TI para liberar `github.com`"])
    if "saplogon.exe nao encontrado" in simples:
        return Problema("SAP Logon não encontrado neste computador",
                        "O app não achou o saplogon.exe nas pastas de costume.",
                        ["Abra o sap.ini e informe o caminho na linha `saplogon =`"])
    return Problema(titulo, texto[:1].upper() + texto[1:], [MANDAR_LOG])


def sem_cotacao(moeda, quantidade):
    """Aviso de part numbers que ficaram sem preço porque a cotação não veio."""
    return Problema("Sem a cotação do %s" % moeda,
                    ["O site do Banco Central não respondeu. %d part numbers em %s ficaram sem preço;" % (
                        quantidade, moeda),
                     "os outros saíram normalmente."] if quantidade > 1 else [
                        "O site do Banco Central não respondeu. 1 part number em %s ficou sem preço." % moeda],
                    ["Confira a internet e rode de novo com `↑` + `Enter`"], nivel=AVISO)


def desenhar(problema, largura_da_tela):
    """Linhas da tela (listas de trechos) do bloco do problema."""
    fundo, cor_do_titulo, cor_do_texto, icone = _CORES[problema.nivel]
    largura = max(40, min(LARGURA, largura_da_tela - 4))

    def linha(*trechos):
        usado = sum(len(texto) for texto, _ in trechos)
        return ["  "] + [(texto, cor + ";" + fundo) for texto, cor in trechos] + [(" " * max(0, largura - usado), fundo)]

    linhas = [linha(("  %s  %s" % (icone, problema.titulo), cor_do_titulo))]
    for texto in problema.causa:
        for parte in textwrap.wrap(texto, largura - 6) or [""]:
            linhas.append(linha(("     " + parte, cor_do_texto)))
    if problema.passos:
        linhas.append(linha())
        for passo in problema.passos:
            trechos = [("     → ", cor_do_texto)]
            for indice, pedaco in enumerate(passo.split("`")):
                if pedaco:
                    trechos.append((pedaco, BOM if indice % 2 else cor_do_texto))
            linhas.append(linha(*trechos))
    return linhas
