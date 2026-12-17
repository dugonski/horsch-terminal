"""Busca de material pelo texto breve, na ajuda de pesquisa (F4) do campo Material
da LS24. Usada pelo /estoque e pelo /buscar.

Devolve part number e texto breve em português, na ordem do SAP e sem repetir.
"""
import re
import unicodedata

from .sap import ErroSap

IDIOMA = "PT"
CAMPO_MATERIAL = "wnd[0]/usr/ctxtRL01S-MATNR"
RESTRICOES = "wnd[1]/usr/tabsG_SELONETABSTRIP/tabpTAB001/ssubSUBSCR_PRESEL:SAPLSDH4:0220/"
CAMPO_TEXTO_BREVE = RESTRICOES + "sub:SAPLSDH4:0220/txtG_SELFLD_TAB-LOW[0,24]"
# "Nº máximo de ocorrências" da busca (o padrão do SAP costuma ser 500).
CAMPOS_MAXIMO = (RESTRICOES + "sub:SAPLSDH4:0220/txtDDSHF4CTRL-MAXRECORDS", RESTRICOES + "txtDDSHF4CTRL-MAXRECORDS")
MAXIMO_DE_RESULTADOS = 5000


def padrao_de(busca):
    """Sem asteriscos, procura as palavras em qualquer parte do texto e em qualquer
    distância uma da outra: "dnh 1000" vira "*dnh*1000*". Com asteriscos, vai como
    foi digitado."""
    return busca if "*" in busca else "*%s*" % "*".join(busca.split())


def procurar(sap, padrao, limite=None):
    """(entradas, materiais), com materiais = [(part number, texto breve)]. Com limite,
    se a busca tiver mais entradas que ele, devolve materiais=None sem ler a lista,
    que pode ter milhares de linhas."""
    sap.texto("wnd[0]/tbar[0]/okcd", "/nls24")
    sap.tecla("wnd[0]", 0)
    sap.texto(CAMPO_MATERIAL, "")
    sap.focar(CAMPO_MATERIAL)
    sap.tecla("wnd[0]", 4)  # F4
    if not sap.existe("wnd[1]"):
        raise ErroSap("a busca de material (F4) da LS24 não abriu")
    try:
        for campo in CAMPOS_MAXIMO:
            if sap.existe(campo):
                sap.texto(campo, str(MAXIMO_DE_RESULTADOS))
                break
        sap.texto(CAMPO_TEXTO_BREVE, padrao)
        sap.clicar("wnd[1]/tbar[0]/btn[0]")
        if not sap.existe("wnd[1]"):
            return 0, []
        entradas = _entradas(sap.titulo("wnd[1]"))
        if limite is not None and entradas is not None and entradas > limite:
            return entradas, None
        linhas = sap.linhas_da_lista("wnd[1]/usr")
    finally:
        _fechar_janela_de_busca(sap)
    materiais = ler_resultado_da_busca(linhas)
    if limite is not None and len(materiais) > limite:
        return len(materiais), None  # título sem o número: decide depois de ler
    return len(materiais), materiais


def _entradas(titulo):
    """Número de entradas da busca, pelo título da janela ("... 20 Entradas")."""
    achado = re.search(r"(\d[\d.]*)\s+(?:entradas?|entries|entry|ocorr)", titulo, re.I)
    return int(achado.group(1).replace(".", "")) if achado else None


def _fechar_janela_de_busca(sap):
    if not sap.existe("wnd[1]"):
        return
    try:
        sap.clicar("wnd[1]/tbar[0]/btn[12]")  # Cancelar
    except ErroSap:
        try:
            sap.tecla("wnd[1]", 12)
        except ErroSap:
            pass


def sem_acento(texto):
    """Minúsculas sem acento, com o mesmo número de caracteres (as colunas não mudam)."""
    return "".join(unicodedata.normalize("NFKD", letra)[0] for letra in texto.lower())


def colunas(cabecalho):
    """{nome da coluna: início} a partir das palavras do cabeçalho."""
    palavras = [(achado.start(), achado.group(0)) for achado in re.finditer(r"\S+", sem_acento(cabecalho))]
    inicios = {}
    for inicio, palavra in palavras:
        inicios[palavra.strip("|")] = inicio  # a última ocorrência vale ("TxtBreveMaterial ... Material")
    return inicios


def ler_resultado_da_busca(linhas):
    """[(material, texto breve)] em português, na ordem do SAP, sem repetir."""
    for indice, linha in enumerate(linhas):
        achadas = colunas(linha)
        idioma = achadas.get("idioma", achadas.get("language"))
        material = achadas.get("material")
        if idioma is not None and material is not None:
            break
    else:
        return []
    outras = [inicio for nome, inicio in achadas.items() if nome not in ("idioma", "language", "material")]
    if not outras:
        return []
    texto = min(outras)
    ordem = sorted([("texto", texto), ("idioma", idioma), ("material", material)], key=lambda par: par[1])
    trechos = {nome: (inicio, ordem[i + 1][1] if i + 1 < len(ordem) else None) for i, (nome, inicio) in enumerate(ordem)}

    achados, vistos = [], set()
    for linha in linhas[indice + 1:]:
        valores = {nome: linha[inicio:fim].strip(" |") for nome, (inicio, fim) in trechos.items()}
        codigo = valores["material"].split()[0] if valores["material"].split() else ""
        if valores["idioma"].upper() != IDIOMA or not codigo or codigo in vistos:
            continue
        vistos.add(codigo)
        achados.append((codigo, " ".join(valores["texto"].split())))
    return achados


CAMPO_MATERIAL_MM03 = "wnd[0]/usr/ctxtRMMG1-MATNR"
# Texto breve na aba Dados básicos 1 da MM03; se o caminho mudar, é procurado pelo nome.
CAMPO_TEXTO_MM03 = ("wnd[0]/usr/tabsTABSPR1/tabpSP01/ssubTABFRA1:SAPLMGMM:2004/"
                    "subSUB1:SAPLMGD1:1002/txtMAKT-MAKTX")


def texto_da_mm03(sap, material):
    """Texto breve do material na MM03 (usado quando a transação da consulta não o
    mostra). Material que não existe falha com a mensagem do SAP."""
    sap.texto("wnd[0]/tbar[0]/okcd", "/nmm03")
    sap.tecla("wnd[0]", 0)
    sap.texto(CAMPO_MATERIAL_MM03, material)
    sap.tecla("wnd[0]", 0)
    sap.conferir_status()  # material que não existe
    if sap.existe("wnd[1]"):  # seleção de visões: confirma as que já vêm marcadas
        sap.tecla("wnd[1]", 0)
        sap.conferir_status()
    try:
        return str(sap.ler(CAMPO_TEXTO_MM03) or "")
    except ErroSap:
        try:
            return sap.ler_por_nome("MAKT-MAKTX")
        except ErroSap:
            return ""  # sem descrição, mas o part number continua na lista
