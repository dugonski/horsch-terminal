"""Procura materiais pelo texto breve (ex.: *dt(2)*) e mostra o estoque de cada um na LS24.

1. Na LS24, abre a busca de material (F4) e pesquisa o texto breve com curingas.
2. Fica só com os resultados em português.
3. Para cada material encontrado, consulta a LS24 e soma o "Estoque total".
No fim, mostra todos os encontrados (primeiro os que têm estoque) e copia a lista
para o Ctrl+V: material, texto breve e quantidade, um por linha.
"""
import re
import unicodedata

from src.formatos import decimal, numero
from src.sap import ErroSap
from src.tela import BOM, FRACO, RUIM

COMANDO = "estoque"
TITULO = "Estoque LS24"
DESCRICAO = "Procura materiais pelo texto breve (ex.: *dt(2)*) e mostra o estoque na LS24"
ROTULO = "buscas"
ROTULO_SINGULAR = "busca"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços

IDIOMA = "PT"
SEPARADOR_DECIMAL = ","  # quantidades no formato do SAP em português (4,000 = quatro)
CAMPO_MATERIAL = "wnd[0]/usr/ctxtRL01S-MATNR"
RESTRICOES = "wnd[1]/usr/tabsG_SELONETABSTRIP/tabpTAB001/ssubSUBSCR_PRESEL:SAPLSDH4:0220/"
CAMPO_TEXTO_BREVE = RESTRICOES + "sub:SAPLSDH4:0220/txtG_SELFLD_TAB-LOW[0,24]"
# "Nº máximo de ocorrências" da busca (o padrão do SAP costuma ser 500).
CAMPOS_MAXIMO = (RESTRICOES + "sub:SAPLSDH4:0220/txtDDSHF4CTRL-MAXRECORDS", RESTRICOES + "txtDDSHF4CTRL-MAXRECORDS")
MAXIMO_DE_RESULTADOS = "5000"

# O app troca estas duas antes de rodar: andamento na tela e Esc para cancelar.
andamento = lambda texto: None  # noqa: E731
cancelado = lambda: False  # noqa: E731


def inicio(sap):
    """Abre a LS24 numa janela nova do SAP, para não mexer na janela em que você está."""
    return sap.nova_janela("ls24")


def fim(sap):
    sap.fechar()


def por_item(sap, busca):
    padrao = busca if "*" in busca else "*%s*" % busca
    andamento("Procurando %s..." % padrao)
    materiais = _procurar(sap, padrao)
    if not materiais:
        raise ErroSap("nenhum material com o texto %s em %s" % (padrao, IDIOMA))

    itens, interrompida = [], False
    for posicao, (material, texto) in enumerate(materiais, 1):
        if cancelado():
            interrompida = True
            break
        andamento("Estoque %d/%d · %s" % (posicao, len(materiais), material))
        try:
            quantidade, unidade = _estoque(sap, material)
            itens.append(Item(material, texto, quantidade, unidade))
        except ErroSap as erro:
            itens.append(Item(material, texto, None, "", str(erro)))
    return Busca(padrao, itens, len(materiais), interrompida)


# ---------------------------------------------------------------------------
# Busca pelo texto breve (F4 do campo Material da LS24)
# ---------------------------------------------------------------------------

def _procurar(sap, padrao):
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
                sap.texto(campo, MAXIMO_DE_RESULTADOS)
                break
        sap.texto(CAMPO_TEXTO_BREVE, padrao)
        sap.clicar("wnd[1]/tbar[0]/btn[0]")
        linhas = sap.linhas_da_lista("wnd[1]/usr") if sap.existe("wnd[1]") else []
    finally:
        _fechar_janela_de_busca(sap)
    return ler_resultado_da_busca(linhas)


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


def _sem_acento(texto):
    """Minúsculas sem acento, com o mesmo número de caracteres (as colunas não mudam)."""
    return "".join(unicodedata.normalize("NFKD", letra)[0] for letra in texto.lower())


def _colunas(cabecalho):
    """{nome da coluna: (início, fim)} a partir das palavras do cabeçalho."""
    palavras = [(achado.start(), achado.group(0)) for achado in re.finditer(r"\S+", _sem_acento(cabecalho))]
    inicios = {}
    for inicio, palavra in palavras:
        inicios[palavra.strip("|")] = inicio  # a última ocorrência vale ("TxtBreveMaterial ... Material")
    return inicios


def ler_resultado_da_busca(linhas):
    """[(material, texto breve)] em português, na ordem do SAP, sem repetir."""
    for indice, linha in enumerate(linhas):
        colunas = _colunas(linha)
        idioma = colunas.get("idioma", colunas.get("language"))
        material = colunas.get("material")
        if idioma is not None and material is not None:
            break
    else:
        return []
    outras = [inicio for nome, inicio in colunas.items() if nome not in ("idioma", "language", "material")]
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


# ---------------------------------------------------------------------------
# Estoque na LS24
# ---------------------------------------------------------------------------

def _estoque(sap, material):
    sap.texto("wnd[0]/tbar[0]/okcd", "/nls24")
    sap.tecla("wnd[0]", 0)
    sap.texto(CAMPO_MATERIAL, material)
    sap.tecla("wnd[0]", 0)
    if sap.existe(CAMPO_MATERIAL):  # continuou na tela inicial: o SAP recusou o material
        _, texto = sap.status()
        raise ErroSap(texto or "a LS24 não abriu a lista de estoque")
    return somar_estoque(sap.linhas_da_lista("wnd[0]/usr"))


def somar_estoque(linhas):
    """(quantidade, unidade) somando a coluna "Estoque total" das linhas com unidade."""
    if any("nao contem dados" in _sem_acento(linha) or "no data" in _sem_acento(linha) for linha in linhas):
        return 0.0, ""
    for indice, linha in enumerate(linhas):
        inicio = _sem_acento(linha).find("estoque total")
        if inicio >= 0:
            break
    else:
        raise ErroSap('não achei a coluna "Estoque total" na LS24')
    cabecalho = _sem_acento(linhas[indice])
    # O número fica alinhado à direita entre o fim da coluna anterior e o começo da seguinte.
    comeco = len(cabecalho[:inicio].rstrip())
    seguinte = re.search(r"\S", cabecalho[inicio + len("estoque total"):])
    fim = inicio + len("estoque total") + seguinte.start() if seguinte else None
    unidade_em = _colunas(linhas[indice]).get("umb")

    total, unidade = 0.0, ""
    for linha in linhas[indice + 1:]:
        quantidade = numero(linha[comeco:fim].strip(), SEPARADOR_DECIMAL)
        sigla = linha[unidade_em:unidade_em + 3].strip() if unidade_em is not None else "?"
        # A 2ª linha de cada posição (Estoq.a armaz.) não tem unidade e não entra na soma.
        if quantidade is not None and sigla:
            total += quantidade
            unidade = unidade or sigla
    return total, unidade


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

class Item:
    def __init__(self, material, texto, quantidade, unidade, erro=""):
        self.material, self.texto, self.quantidade, self.unidade, self.erro = material, texto, quantidade, unidade, erro

    def quantidade_texto(self):
        return decimal(self.quantidade or 0, minimo=0, maximo=3)


class Busca:
    def __init__(self, padrao, itens, encontrados, interrompida):
        self.padrao, self.itens, self.encontrados, self.interrompida = padrao, itens, encontrados, interrompida

    @property
    def com_estoque(self):
        return [item for item in self.itens if item.quantidade]

    def __str__(self):
        texto = "%d %s · %d com estoque" % (self.encontrados, "encontrado" if self.encontrados == 1 else "encontrados",
                                           len(self.com_estoque))
        if self.interrompida:
            texto += " · interrompido em %d de %d" % (len(self.itens), self.encontrados)
        return texto


def concluir(linhas, resultados):
    """Tabela com todos os encontrados (primeiro os com estoque) e cópia para o Ctrl+V."""
    from src import area_de_transferencia

    saida, copia = [], []
    for busca in (resultados.get(linha) for linha in dict.fromkeys(linhas)):
        if not busca:
            continue
        itens = busca.com_estoque + [item for item in busca.itens if not item.quantidade]
        largura_material = max(len(item.material) for item in itens)
        largura_texto = min(40, max(len(item.texto) for item in itens))
        largura_numero = max(len(item.quantidade_texto()) for item in itens)
        for item in itens:
            texto = item.texto if len(item.texto) <= largura_texto else item.texto[:largura_texto - 1] + "…"
            colunas = "%s  %s" % (item.material.ljust(largura_material), texto.ljust(largura_texto))
            if item.erro:
                saida.append([("    × ", RUIM), (colunas + "  " + item.erro, RUIM)])
            elif item.quantidade:
                saida.append([("    √ ", BOM), colunas + "  ", (item.quantidade_texto().rjust(largura_numero) + " " + item.unidade, BOM)])
            else:
                saida.append([("    · ", FRACO), (colunas + "  " + "0".rjust(largura_numero), FRACO)])
            copia.append("%s\t%s\t%s" % (item.material, item.texto, "" if item.erro else item.quantidade_texto()))
    if copia and area_de_transferencia.copiar("\n".join(copia)):
        saida.append("Conteúdo copiado para o Ctrl+V")
    return saida
