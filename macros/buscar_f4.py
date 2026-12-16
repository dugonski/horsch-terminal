"""Part numbers e descrições pelo texto breve, sem consultar estoque.

Cada nome da lista é procurado de um por vez na busca de material (F4) da LS24, só
em português; sem asteriscos, em qualquer parte do texto ("cabo ext" vira
"*cabo ext*"). No fim, os materiais de todas as buscas viram uma lista final só,
sem repetir part number, que vai para o Ctrl+V: part number e descrição, um por
linha. Com os nomes vindos de um .xlsx (coluna A), a lista também é gravada numa
planilha nova ao lado dela.
"""
import os
import time

from src import busca_material
from src.sap import ErroSap
from src.tela import FRACO

COMANDO = "buscar"
TITULO = "Busca de materiais"
DESCRICAO = "Part numbers e descrições pelo texto breve (ex.: *dt(2)*), sem estoque"
RESUMO = "Part numbers e descrições pelo texto breve"  # texto curto do menu de comandos
ROTULO = "nomes"
ROTULO_SINGULAR = "nome"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços
# Na planilha de entrada, a linha 1 só é cabeçalho se for um destes títulos.
CABECALHOS = ("busca", "buscas", "pesquisa", "nome", "nomes", "texto", "texto breve", "descricao", "descrição")
PLANILHA_NOVA = True  # o resultado vai para "<planilha> - busca.xlsx"; a de entrada não muda

# O app troca esta antes de rodar: andamento na tela.
andamento = lambda texto: None  # noqa: E731


def inicio(sap):
    """Abre a LS24 numa janela nova do SAP, para não mexer na janela em que você está."""
    return sap.nova_janela("ls24")


def fim(sap):
    sap.fechar()


def por_item(sap, busca):
    padrao = busca_material.padrao_de(busca)
    comeco = time.monotonic()
    andamento("Procurando %s..." % padrao)
    entradas, materiais = busca_material.procurar(sap, padrao)
    if not materiais:
        raise ErroSap("nenhum material com o texto %s em %s" % (padrao, busca_material.IDIOMA))
    cortada = entradas >= busca_material.MAXIMO_DE_RESULTADOS
    return Busca(padrao, materiais, cortada, time.monotonic() - comeco)


class Busca:
    def __init__(self, padrao, materiais, cortada=False, segundos=0.0):
        self.padrao, self.materiais, self.cortada, self.segundos = padrao, materiais, cortada, segundos

    def __str__(self):
        quantidade = len(self.materiais)
        texto = "%d %s · %.0f s" % (quantidade, "encontrado" if quantidade == 1 else "encontrados", self.segundos)
        if self.cortada:
            texto += " · lista cortada no máximo de %d do SAP; refine a busca" % busca_material.MAXIMO_DE_RESULTADOS
        return texto


def _chave(material):
    """O mesmo material pode vir com ou sem zeros à esquerda."""
    material = material.strip().upper()
    return (material.lstrip("0") or "0") if material.isdigit() else material


def lista_final(buscas, resultados):
    """[(nomes que acharam, part number, descrição)] de todas as buscas, na ordem da
    lista colada, sem repetir part number."""
    final, por_chave = [], {}
    for busca in dict.fromkeys(buscas):
        resultado = resultados.get(busca)
        if not resultado:
            continue
        for material, texto in resultado.materiais:
            chave = _chave(material)
            if chave in por_chave:
                if resultado.padrao not in por_chave[chave][0]:
                    por_chave[chave][0].append(resultado.padrao)
                continue
            por_chave[chave] = ([resultado.padrao], material, texto)
            final.append(por_chave[chave])
    return final


def concluir(linhas, resultados):
    """Mostra a lista final e copia para o Ctrl+V: part number e descrição."""
    from src import area_de_transferencia

    final = lista_final(linhas, resultados)
    if not final:
        return []
    saida = ["Lista final · %d %s" % (len(final), "part number" if len(final) == 1 else "part numbers")]
    largura = max(len(material) for _, material, _ in final)
    for _, material, texto in final:
        saida.append(["    " + material.ljust(largura) + "  ", (texto, FRACO)])
    copia = "\n".join("%s\t%s" % (material, texto) for _, material, texto in final)
    if area_de_transferencia.copiar(copia):
        saida.append("Conteúdo copiado para o Ctrl+V")
    return saida


def preencher_planilha(caminho, linhas, cabecalho, resultados):
    """Mostra a mesma lista da tela e grava em "<planilha> - busca.xlsx", na mesma
    pasta, uma linha por part number: nomes que o acharam, part number e descrição."""
    from src import planilha

    buscas = [busca for _, busca in linhas]
    saida = concluir(buscas, resultados)
    dados = [(", ".join(nomes), material, texto) for nomes, material, texto in lista_final(buscas, resultados)]
    if not dados:
        return saida + ["Nenhum material encontrado; nenhuma planilha foi gravada."]
    base, _ = os.path.splitext(caminho)
    destino = base + " - busca.xlsx"
    planilha.criar(destino, ("Busca", "Part number", "Descrição"), dados, aba="Busca")
    return saida + ["Planilha salva: " + os.path.basename(destino)]
