"""O /ajuda: a lista de todos os comandos e uma página por comando.

    /ajuda              comandos do SAP e do app, com o que fazem e um exemplo
    /ajuda precos       como usar e o que sai daquele comando

Os textos vêm de cada comando: resumo, exemplo, usos e saídas. Nas macros, são as
constantes RESUMO, EXEMPLO, USOS e SAIDAS do arquivo delas (veja macros/precos_me2m.py).
"""
from .tela import BOM, FAIXA, FRACO, NORMAL

MARGEM = "    "      # antes de cada linha dentro de uma seção
LARGURA_DA_FAIXA = 88  # a faixa cinza dos títulos não passa disso, nem da largura da tela

# Teclas mostradas no fim da lista de comandos: (tecla, o que faz).
TECLAS = (
    ("/", "abre o menu de comandos"),
    ("Enter Enter", "roda a lista colada (o 2º Enter com a linha vazia)"),
    ("Esc", "cancela a lista ou interrompe a macro"),
    ("↑ ↓", "comandos anteriores"),
)


def _faixa(texto, largura_da_tela):
    largura = max(len(texto) + 2, min(LARGURA_DA_FAIXA, largura_da_tela - 2))
    return [(("  " + texto).ljust(largura), FAIXA)]


def geral(comandos, grupos, versao, largura_da_tela):
    """Linhas da tela (listas de trechos) com todos os comandos, separados por grupo."""
    nome = max(len(c.nome) for c in comandos) + 4    # "/" + nome + espaço
    resumo = max(len(c.resumo) for c in comandos) + 4
    exemplo = max(len(c.exemplo) for c in comandos)
    # Numa tela estreita, a coluna de exemplo sai para o resto caber.
    com_exemplo = len(MARGEM) + nome + resumo + exemplo <= largura_da_tela
    titulo_do_nome = (len(MARGEM) + nome) - 2  # a faixa começa com 2 espaços

    linhas = [[], [("  Horsch Terminal", BOM), ("  ·  v" + versao, FRACO), ("  ·  ", FRACO),
               ("/ajuda <comando>", BOM), (" para exemplos", FRACO)], []]
    for indice, grupo in enumerate(grupos):
        do_grupo = [c for c in comandos if c.grupo == grupo]
        if not do_grupo:
            continue
        titulo = grupo
        if indice == 0:  # o primeiro grupo leva os títulos das colunas
            titulo = grupo.ljust(titulo_do_nome) + "O QUE FAZ".ljust(resumo) + ("EXEMPLO" if com_exemplo else "")
        linhas.append(_faixa(titulo, largura_da_tela))
        for comando in do_grupo:
            linha = [MARGEM, (("/" + comando.nome).ljust(nome), BOM)]
            if com_exemplo and comando.exemplo:
                linha += [(comando.resumo.ljust(resumo), NORMAL), (comando.exemplo, FRACO)]
            else:
                linha.append((comando.resumo, NORMAL))
            linhas.append(linha)
        linhas.append([])
    linhas.append(_faixa("TECLAS", largura_da_tela))
    for tecla, texto in TECLAS:
        linhas.append([MARGEM, (tecla.ljust(nome), BOM), (texto, NORMAL)])
    return linhas


def pagina(comando, largura_da_tela):
    """Linhas da página de um comando: descrição, como usar e o que sai."""
    linhas = [[], [("  /" + comando.nome, BOM), ("   " + comando.descricao, FRACO)]]
    if comando.usos:
        largura = max(len(uso) for uso, _ in comando.usos) + 4
        linhas += [[], _faixa("COMO USAR", largura_da_tela)]
        linhas += [[MARGEM, (uso.ljust(largura), NORMAL), (nota, FRACO)] for uso, nota in comando.usos]
    if comando.saidas:
        largura = max(len(chave) for chave, _ in comando.saidas) + 3
        linhas += [[], _faixa("O QUE SAI", largura_da_tela)]
        linhas += [[MARGEM, (chave.ljust(largura), BOM), (texto, NORMAL)] for chave, texto in comando.saidas]
    return linhas
