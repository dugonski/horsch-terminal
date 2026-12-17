"""Tabela de resultados das macros.

Uma macro com a função tabela(itens, resultados, erros) devolve uma Tabela, e o app
a desenha no fim da execução:

    Buscas   *cabo ext*  4 com estoque     *nada*  nenhum          <- selos (opcional)

     PART NUMBER   DESCRIÇÃO            PREÇO UN.   ÚLT. PEDIDO    <- faixa cinza
  ▌  60118639      Relé 12V 25A         R$ 127,89   04.12.2026     <- barra verde: deu certo
  ▌  60149998      Relé 12V 25A NA     sem pedido   -              <- barra vermelha: não deu

  ▌ 5 encontrados   ▌ 1 sem pedido   ·   4,1 s   ·   Copiado para o Ctrl+V

A largura de cada coluna é a maior entre o título e os valores, então o cabeçalho
nunca empurra as linhas.
"""
from . import erros
from .tela import BOM, FAIXA, FRACO, NORMAL, RUIM, SELO_FALHA, SELO_OK, VERDE

# concluir() devolve esta linha quando copiou para a área de transferência; o app a
# leva para o resumo no fim da tabela.
COPIADO = "Copiado para o Ctrl+V"

# Cores das células, pelo nome que as macros usam.
CORES = {"forte": BOM, "normal": NORMAL, "fraco": FRACO, "ruim": RUIM}

LARGURA_MAXIMA = 40  # coluna de texto mais larga que isso é cortada com "…"
MINIMO_ENCOLHIDO = 16  # a descrição não encolhe menos que isso numa tela estreita
ESPACO = "   "       # entre colunas
MARGEM = "  "        # antes da barra
BARRA = "▌  "


class Tabela:
    def __init__(self, colunas, linhas=(), resumo=(), selos=(), avisos=(), problemas=()):
        """colunas: [(título, "<" ou ">")], alinhamento à esquerda ou à direita.
        linhas: [(ok, [(texto, cor), ...])], com cor em CORES; ok=True põe a barra
        verde, False a vermelha.
        resumo: [(texto, ok)], ex.: [("5 encontrados", True), ("1 sem pedido", False)].
        selos: [(nome, texto, ok)], uma linha de selos acima da tabela (as buscas).
        avisos: textos que aparecem em cinza acima da tabela.
        problemas: erros.Problema mostrados em bloco acima de tudo (ex.: sem cotação)."""
        self.colunas, self.linhas = list(colunas), list(linhas)
        self.resumo, self.selos, self.avisos = list(resumo), list(selos), list(avisos)
        self.problemas = list(problemas)


def _cortar(texto, largura=LARGURA_MAXIMA):
    texto = " ".join(str(texto).split())  # sem tabs ou quebras, para não desalinhar
    return texto if len(texto) <= largura else texto[:largura - 1] + "…"


def desenhar(tabela, largura_da_tela):
    """Linhas da tela (listas de trechos): avisos, selos, cabeçalho e linhas."""
    saida = []
    for problema in tabela.problemas:
        saida += erros.desenhar(problema, largura_da_tela) + [[]]
    saida += [[(MARGEM + aviso, FRACO)] for aviso in tabela.avisos]
    if tabela.selos:
        saida += _selos(tabela.selos, largura_da_tela)
    if tabela.selos or tabela.avisos:
        saida.append([])  # uma linha em branco antes do cabeçalho
    if not tabela.linhas:
        return saida
    celulas = [[(_cortar(texto), cor) for texto, cor in valores] for _, valores in tabela.linhas]
    larguras = [max([len(titulo)] + [len(linha[indice][0]) for linha in celulas if indice < len(linha)])
                for indice, (titulo, _) in enumerate(tabela.colunas)]

    _caber_na_tela(tabela.colunas, celulas, larguras, largura_da_tela)

    def alinhar(texto, indice):
        return texto.rjust(larguras[indice]) if tabela.colunas[indice][1] == ">" else texto.ljust(larguras[indice])

    titulos = ESPACO.join(alinhar(titulo, indice) for indice, (titulo, _) in enumerate(tabela.colunas))
    saida.append([(MARGEM + " " * len(BARRA) + titulos + MARGEM, FAIXA)])
    for (ok, _), linha in zip(tabela.linhas, celulas):
        trechos = [MARGEM, (BARRA, VERDE if ok else RUIM)]
        for indice, (texto, cor) in enumerate(linha):
            final = indice == len(linha) - 1 and tabela.colunas[indice][1] == "<"
            texto = texto if final else alinhar(texto, indice)  # sem espaços sobrando no fim
            trechos.append(((ESPACO if indice else "") + texto, CORES.get(cor, cor)))
        saida.append(trechos)
    return saida


def _caber_na_tela(colunas, celulas, larguras, largura_da_tela):
    """Se a tabela passar da largura da tela, a coluna de texto mais larga (a
    descrição) encolhe, cortada com "…", em vez de as últimas colunas sumirem."""
    total = len(MARGEM + BARRA) + sum(larguras) + len(ESPACO) * (len(larguras) - 1) + len(MARGEM)
    textos = [indice for indice, (_, lado) in enumerate(colunas) if lado == "<" and indice > 0]
    if total <= largura_da_tela or not textos:
        return
    indice = max(textos, key=lambda i: larguras[i])
    larguras[indice] = max(len(colunas[indice][0]), MINIMO_ENCOLHIDO, larguras[indice] - (total - largura_da_tela))
    for linha in celulas:
        if indice < len(linha):
            linha[indice] = (_cortar(linha[indice][0], larguras[indice]), linha[indice][1])


def _selos(selos, largura_da_tela):
    """Selos das buscas, quebrando a linha quando não cabem na largura da tela."""
    linhas, atual, usado = [], [(MARGEM + "Buscas  ", FRACO)], len(MARGEM + "Buscas  ")
    for nome, texto, ok in selos:
        selo = " %s  %s " % (_cortar(nome, 30), texto)
        if usado + len(selo) > largura_da_tela and len(atual) > 1:
            linhas.append(atual)
            atual, usado = [" " * len(MARGEM + "Buscas  ")], len(MARGEM + "Buscas  ")
        atual += [(selo, SELO_OK if ok else SELO_FALHA), "  "]
        usado += len(selo) + 2
    linhas.append(atual)
    return linhas


def linha_de_resumo(resumo, segundos=None, copiado=False):
    """▌ 5 encontrados   ▌ 1 sem pedido   ·   4,1 s   ·   Copiado para o Ctrl+V"""
    trechos = [MARGEM]
    for indice, (texto, ok) in enumerate(resumo):
        cor = VERDE if ok else RUIM
        trechos += [("   " if indice else ""), ("▌ " + texto, cor)]
    extras = []
    if segundos is not None:
        extras.append(("%s s" % ("%.1f" % segundos).replace(".", ","), FRACO))
    if copiado:
        extras.append((COPIADO, BOM))
    for texto, cor in extras:
        trechos += [("   ·   " if len(trechos) > 1 else ""), (texto, cor)]
    return trechos
