"""Part numbers e descrições pelo texto breve, sem consultar estoque.

Cada nome da lista é procurado de um por vez na busca de material (F4) da LS24, só
em português; sem asteriscos, em qualquer parte do texto ("cabo ext" vira
"*cabo*ext*"). No fim, os materiais de todas as buscas viram uma lista final só,
sem repetir part number, que vai para o Ctrl+V: part number e descrição, um por
linha. Com os nomes vindos de um .xlsx (coluna A), a lista também é gravada numa
planilha nova ao lado dela.
"""
import os
import time

from src import busca_material
from src.sap import ErroSap
from src.tabela import COPIADO, Tabela

COMANDO = "buscar"
TITULO = "Busca de materiais"
DESCRICAO = "Part numbers e descrições pelo texto breve (ex.: *dt(2)*), sem estoque"
RESUMO = "Part numbers e descrições pelo texto breve"  # texto curto do menu de comandos
ROTULO = "nomes"
ROTULO_SINGULAR = "nome"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços
CONTEXTO = "em português"  # aparece no título, ao lado da quantidade
# /ajuda: o exemplo da lista de comandos, os jeitos de usar e o que sai.
EXEMPLO = "/buscar dnh 1000"
USOS = (("/buscar dnh 1000", "vira *dnh*1000*"),
        ("/buscar *dnh 1000*", "com asterisco: exatamente como foi digitado"),
        ("/buscar + Ctrl+V + Enter + Enter", "uma lista de nomes, um de cada vez"),
        ("/buscar C:\\nomes.xlsx", 'grava "nomes - busca.xlsx"'))
SAIDAS = (("Ctrl+V", "part number · descrição, sem repetidos"),
          ("Limite", "5000 materiais por nome"))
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
    """Copia a lista final para o Ctrl+V: part number e descrição."""
    from src import area_de_transferencia

    final = lista_final(linhas, resultados)
    if not final:
        return []
    copia = "\n".join("%s\t%s" % (material, texto) for _, material, texto in final)
    return [COPIADO] if area_de_transferencia.copiar(copia) else [
        "Não foi possível copiar automaticamente; a lista está na tabela acima."]


def tabela(buscas, resultados, erros):
    """Selos com cada nome e quantos achou, e a lista final sem repetidos."""
    selos, avisos = [], []
    for busca in buscas:
        resultado = resultados.get(busca)
        if resultado:
            selos.append((resultado.padrao, "%d%s" % (len(resultado.materiais), "+" if resultado.cortada else ""), True))
            if resultado.cortada:
                avisos.append("%s: a lista parou no máximo de %d do SAP; refine a busca" % (
                    resultado.padrao, busca_material.MAXIMO_DE_RESULTADOS))
        else:
            erro = str(erros.get(busca, ""))
            selos.append((busca_material.padrao_de(busca), "0" if erro.startswith("nenhum material") else "erro", False))
            if not erro.startswith("nenhum material"):
                avisos.append("%s: %s" % (busca, erro))
    final = lista_final(buscas, resultados)
    linhas = [(True, [(material, "forte"), (texto, "normal"), (", ".join(nomes), "fraco")]) for nomes, material, texto in final]
    resumo = [("%d %s" % (len(final), "part number" if len(final) == 1 else "part numbers"), True)]
    sem = len([busca for busca in buscas if busca in erros])
    if sem:
        resumo.append(("%d %s" % (sem, "nome sem resultado" if sem == 1 else "nomes sem resultado"), False))
    colunas = (("PART NUMBER", "<"), ("DESCRIÇÃO", "<"), ("BUSCA", "<"))
    return Tabela(colunas, linhas, resumo, selos, avisos)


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
