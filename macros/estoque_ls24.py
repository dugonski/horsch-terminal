"""Procura materiais pelo texto breve (ex.: *dt(2)*) e mostra o estoque disponível de cada um.

1. Na LS24, abre a busca de material (F4) e pesquisa o texto breve com curingas.
2. Fica só com os resultados em português.
3. Estoque disponível:
   - até 5 materiais: consulta a LS24 de um por um;
   - mais de 5: vai direto para a LX02, sem ler a lista da busca, e faz uma consulta
     só, filtrada pelo mesmo texto (posições PERDA não contam). Se a LX02 falhar,
     volta para a LS24.
LS24 e LX02 sempre no depósito 850 e no centro 8500.
No fim, mostra só os materiais com estoque e copia a lista para o Ctrl+V:
material, texto breve e quantidade, um por linha. Com as buscas vindas de um .xlsx
(coluna A), o resultado também é gravado numa planilha nova ao lado dela.
"""
import os
import re
import time
import unicodedata

from src.formatos import decimal, numero
from src.sap import ErroSap
from src.tela import BOM, FRACO, RUIM

COMANDO = "estoque"
TITULO = "Estoque"
DESCRICAO = "Procura materiais pelo texto breve (ex.: *dt(2)*) e mostra o estoque disponível"
ROTULO = "buscas"
ROTULO_SINGULAR = "busca"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços
# Na planilha de entrada, a linha 1 só é cabeçalho se for um destes títulos (uma busca
# como "cabo ext" não tem números e não pode ser confundida com cabeçalho).
CABECALHOS = ("busca", "buscas", "pesquisa", "texto", "texto breve", "descricao", "descrição", "material", "materiais")
PLANILHA_NOVA = True  # o resultado vai para "<planilha> - estoque.xlsx"; a de entrada não muda

IDIOMA = "PT"
CENTRO = "8500"
DEPOSITO = "850"  # nº do depósito (sistema de depósito)
# Campos fixados na tela inicial de cada transação: (id, valor).
SELECAO_LS24 = (("wnd[0]/usr/ctxtRL01S-LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtRL01S-WERKS", CENTRO))
SELECAO_LX02 = (("wnd[0]/usr/ctxtS1_LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtWERKS-LOW", CENTRO))
# Posição de depósito: fica vazia, para a consulta pegar todas as posições.
POSICAO_LX02 = "wnd[0]/usr/ctxtS1_LGPLA-LOW"
SEPARADOR_DECIMAL = ","  # quantidades no formato do SAP em português (4,000 = quatro)
CAMPO_MATERIAL = "wnd[0]/usr/ctxtRL01S-MATNR"
RESTRICOES = "wnd[1]/usr/tabsG_SELONETABSTRIP/tabpTAB001/ssubSUBSCR_PRESEL:SAPLSDH4:0220/"
CAMPO_TEXTO_BREVE = RESTRICOES + "sub:SAPLSDH4:0220/txtG_SELFLD_TAB-LOW[0,24]"
# "Nº máximo de ocorrências" da busca (o padrão do SAP costuma ser 500).
CAMPOS_MAXIMO = (RESTRICOES + "sub:SAPLSDH4:0220/txtDDSHF4CTRL-MAXRECORDS", RESTRICOES + "txtDDSHF4CTRL-MAXRECORDS")
MAXIMO_DE_RESULTADOS = "5000"

LIMITE_DA_LS24 = 5  # acima disso, o estoque vem da LX02 numa consulta só
FILTRO = "wnd[1]/usr/subSUB_CONFIGURATION:SAPLSALV_CUL_FILTER_CRITERIA:0600/"
FILTRO_COLUNAS = FILTRO + "cntlCONTAINER1_FILT/shellcont/shell"
FILTRO_ADICIONAR = FILTRO + "btnAPP_WL_SING"
FILTRO_VALORES = FILTRO + "btn600_BUTTON"
FILTRO_VALOR = "wnd[2]/usr/ssub%_SUBSCREEN_FREESEL:SAPLSSEL:1105/ctxt%%DYN001-LOW"
POSICOES_IGNORADAS = ("PERDA",)
# Colunas da LX02: nome técnico e títulos aceitos.
COLUNAS_LX02 = {
    "posicao": (("LGPLA",), ("posdeposit", "posicao no deposito")),
    "material": (("MATNR",), ("material",)),
    "quantidade": (("VERME",), ("estq.dispon.", "estoque disponivel")),
    "unidade": (("MEINS",), ("umb",)),
    "texto": (("MAKTX",), ("texto breve material", "texto breve")),
}
# Colunas que, se aparecerem na lista, servem para conferir centro e depósito.
CONFERIDAS_LX02 = {
    "centro": (("WERKS",), ("cen.", "centro")),
    "deposito": (("LGNUM",), ("nºdep.", "no dep.", "numero do deposito", "sistema de deposito")),
}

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
    inicio = time.monotonic()
    andamento("Procurando %s..." % padrao)
    entradas, materiais = _procurar(sap, padrao)
    if not entradas and not materiais:
        raise ErroSap("nenhum material com o texto %s em %s" % (padrao, IDIOMA))

    aviso = ""
    if materiais is None:  # passou do limite: a lista da busca nem foi lida
        andamento("Consultando o estoque na LX02...")
        try:
            itens = estoques_lx02(sap, padrao)
            return Busca(padrao, itens, None, False, "LX02", time.monotonic() - inicio)
        except ErroSap as erro:
            _fechar_janelas(sap)
            aviso = "LX02 falhou (%s); usada a LS24" % erro
            andamento("Lendo a lista da busca...")
            _, materiais = _procurar(sap, padrao, ler_tudo=True)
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
    return Busca(padrao, itens, len(materiais), interrompida, "LS24", time.monotonic() - inicio, aviso)


# ---------------------------------------------------------------------------
# Busca pelo texto breve (F4 do campo Material da LS24)
# ---------------------------------------------------------------------------

def _procurar(sap, padrao, ler_tudo=False):
    """(entradas, materiais). Se a busca tiver mais entradas que o limite da LS24,
    devolve materiais=None sem ler a lista, que pode ter milhares de linhas."""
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
        if not sap.existe("wnd[1]"):
            return 0, []
        entradas = _entradas(sap.titulo("wnd[1]"))
        if entradas is not None and entradas > LIMITE_DA_LS24 and not ler_tudo:
            return entradas, None
        linhas = sap.linhas_da_lista("wnd[1]/usr")
    finally:
        _fechar_janela_de_busca(sap)
    materiais = ler_resultado_da_busca(linhas)
    if len(materiais) > LIMITE_DA_LS24 and not ler_tudo:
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


def _fixar_selecao(sap, campos, transacao):
    """Preenche depósito e centro na tela inicial. Sem esses campos, não há como
    garantir de onde vem o estoque: melhor parar do que somar outro centro."""
    for campo, valor in campos:
        if not sap.existe(campo):
            raise ErroSap("o campo %s não apareceu na tela da %s; não dá para garantir o centro %s e o depósito %s" % (
                campo.rsplit("/", 1)[-1][4:].replace("-LOW", ""), transacao, CENTRO, DEPOSITO))
        sap.texto(campo, valor)


# ---------------------------------------------------------------------------
# Estoque na LS24
# ---------------------------------------------------------------------------

def _estoque(sap, material):
    sap.texto("wnd[0]/tbar[0]/okcd", "/nls24")
    sap.tecla("wnd[0]", 0)
    _fixar_selecao(sap, SELECAO_LS24, "LS24")
    sap.texto(CAMPO_MATERIAL, material)
    sap.tecla("wnd[0]", 0)
    if sap.existe(CAMPO_MATERIAL):  # continuou na tela inicial: o SAP recusou o material
        _, texto = sap.status()
        raise ErroSap(texto or "a LS24 não abriu a lista de estoque")
    return somar_estoque(sap.linhas_da_lista("wnd[0]/usr"))


COLUNA_DA_LS24 = "estoque disponivel"


def somar_estoque(linhas):
    """(quantidade, unidade) somando a coluna "Estoque disponível" das linhas com unidade."""
    if any("nao contem dados" in _sem_acento(linha) or "no data" in _sem_acento(linha) for linha in linhas):
        return 0.0, ""
    for indice, linha in enumerate(linhas):
        inicio = _sem_acento(linha).find(COLUNA_DA_LS24)
        if inicio >= 0:
            break
    else:
        raise ErroSap('não achei a coluna "Estoque disponível" na LS24')
    cabecalho = _sem_acento(linhas[indice])
    # O número fica alinhado à direita entre o fim da coluna anterior e o começo da seguinte.
    comeco = len(cabecalho[:inicio].rstrip())
    seguinte = re.search(r"\S", cabecalho[inicio + len(COLUNA_DA_LS24):])
    fim = inicio + len(COLUNA_DA_LS24) + seguinte.start() if seguinte else None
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
# Estoque na LX02 (todos de uma vez)
# ---------------------------------------------------------------------------

def estoques_lx02(sap, padrao):
    """[Item] dos materiais cujo texto breve casa com o padrão, com o estoque
    disponível somado das posições de depósito (menos as ignoradas)."""
    sap.texto("wnd[0]/tbar[0]/okcd", "/nlx02")
    sap.tecla("wnd[0]", 0)
    _fixar_selecao(sap, SELECAO_LX02, "LX02")
    if sap.existe(POSICAO_LX02):
        sap.texto(POSICAO_LX02, "")
    sap.clicar("wnd[0]/tbar[1]/btn[8]")  # Executar
    if sap.grade() is None:
        _, texto = sap.status()
        raise ErroSap(texto or "a LX02 não mostrou a lista de estoque")

    # Filtro da lista pelo texto breve, como no script gravado.
    sap.clicar("wnd[0]/tbar[1]/btn[38]")
    linha = _linha_do_texto_breve(sap.grade_em(FILTRO_COLUNAS))
    sap.definir(FILTRO_COLUNAS, "currentCellRow", linha)
    sap.definir(FILTRO_COLUNAS, "selectedRows", str(linha))
    sap.clicar(FILTRO_ADICIONAR)
    sap.clicar(FILTRO_VALORES)
    sap.texto(FILTRO_VALOR, padrao)
    sap.clicar("wnd[2]/tbar[0]/btn[0]")

    grade = sap.grade()
    if grade is None:
        raise ErroSap("a lista da LX02 sumiu depois do filtro")
    colunas = _colunas_da_grade(grade.colunas(), COLUNAS_LX02)
    # Centro e depósito, se estiverem na lista: confere linha a linha além da seleção.
    extras = _colunas_da_grade(grade.colunas(), CONFERIDAS_LX02, obrigatorias=False)
    colunas.update(extras)
    conferir = {chave: valor for chave, valor in (("centro", CENTRO), ("deposito", DEPOSITO)) if chave in extras}
    estoques = {}
    for linha in grade.valores(list(colunas.values())):
        if any(linha[colunas[chave]].strip() not in ("", valor) for chave, valor in conferir.items()):
            continue
        if any(ignorada in linha[colunas["posicao"]].upper() for ignorada in POSICOES_IGNORADAS):
            continue
        quantidade = numero(linha[colunas["quantidade"]], SEPARADOR_DECIMAL)
        material = linha[colunas["material"]].strip()
        if quantidade is None or not material:
            continue  # linhas de subtotal
        item = estoques.setdefault(_chave(material), Item(material, " ".join(linha[colunas["texto"]].split()), 0.0, ""))
        item.quantidade += quantidade
        item.unidade = item.unidade or linha[colunas["unidade"]]
    return sorted(estoques.values(), key=lambda item: (item.texto, item.material))


def _linha_do_texto_breve(lista):
    """Linha de "Texto breve material" na lista de colunas da janela de filtro."""
    nomes = [nome for nome, _ in lista.colunas()]
    for indice, linha in enumerate(lista.valores(nomes)):
        if any("texto breve" in _sem_acento(valor) for valor in linha.values()):
            return indice
    raise ErroSap('não achei a coluna "Texto breve material" no filtro da LX02')


def _colunas_da_grade(disponiveis, procuradas, obrigatorias=True):
    nomes = {nome.upper(): nome for nome, _ in disponiveis}
    titulos = {_sem_acento(titulo).strip(): nome for nome, titulo in disponiveis if titulo}
    achadas = {}
    for chave, (tecnicos, rotulos) in procuradas.items():
        nome = next((nomes[t] for t in tecnicos if t in nomes), None) or next((titulos[r] for r in rotulos if r in titulos), None)
        if not nome and not obrigatorias:
            continue
        if not nome:
            raise ErroSap("a LX02 não mostrou a coluna %s; colunas na tela: %s" % (
                rotulos[0], ", ".join(titulo or nome for nome, titulo in disponiveis)))
        achadas[chave] = nome
    return achadas


def _chave(material):
    """O mesmo material pode vir com ou sem zeros à esquerda."""
    material = material.strip().upper()
    return (material.lstrip("0") or "0") if material.isdigit() else material


def _fechar_janelas(sap):
    for janela in ("wnd[2]", "wnd[1]"):
        if sap.existe(janela):
            try:
                sap.tecla(janela, 12)
            except ErroSap:
                pass


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

class Item:
    def __init__(self, material, texto, quantidade, unidade, erro=""):
        self.material, self.texto, self.quantidade, self.unidade, self.erro = material, texto, quantidade, unidade, erro

    def quantidade_texto(self):
        return decimal(self.quantidade or 0, minimo=0, maximo=3)


class Busca:
    def __init__(self, padrao, itens, encontrados, interrompida, metodo="", segundos=0.0, aviso=""):
        self.padrao, self.itens, self.encontrados, self.interrompida = padrao, itens, encontrados, interrompida
        self.metodo, self.segundos, self.aviso = metodo, segundos, aviso

    @property
    def com_estoque(self):
        return [item for item in self.itens if item.quantidade]

    def __str__(self):
        texto = "%d com estoque" % len(self.com_estoque)
        if self.encontrados is not None:
            texto = "%d %s · %s" % (self.encontrados, "encontrado" if self.encontrados == 1 else "encontrados", texto)
        if self.interrompida:
            texto += " · interrompido em %d de %d" % (len(self.itens), self.encontrados)
        if self.metodo:
            texto += " · %s em %.0f s" % (self.metodo, self.segundos)
        return texto


def concluir(linhas, resultados):
    """Tabela dos materiais com estoque (e dos que deram erro) e cópia para o Ctrl+V."""
    from src import area_de_transferencia

    saida, copia = [], []
    for busca in (resultados.get(linha) for linha in dict.fromkeys(linhas)):
        if not busca:
            continue
        if busca.aviso:
            saida.append([("    " + busca.aviso, FRACO)])
        itens = busca.com_estoque + [item for item in busca.itens if item.erro]
        if not itens:
            continue
        largura_material = max(len(item.material) for item in itens)
        largura_texto = min(40, max(len(item.texto) for item in itens))
        largura_numero = max(len(item.quantidade_texto()) for item in itens)
        for item in itens:
            texto = item.texto if len(item.texto) <= largura_texto else item.texto[:largura_texto - 1] + "…"
            colunas = "%s  %s" % (item.material.ljust(largura_material), texto.ljust(largura_texto))
            if item.erro:
                saida.append([("    × ", RUIM), (colunas + "  " + item.erro, RUIM)])
            else:
                saida.append([("    √ ", BOM), colunas + "  ", (item.quantidade_texto().rjust(largura_numero) + " " + item.unidade, BOM)])
                copia.append("%s\t%s\t%s" % (item.material, item.texto, item.quantidade_texto()))
    if copia and area_de_transferencia.copiar("\n".join(copia)):
        saida.append("Conteúdo copiado para o Ctrl+V")
    return saida


def preencher_planilha(caminho, linhas, cabecalho, resultados):
    """Mostra a mesma tabela da tela e grava os materiais com estoque em
    "<planilha> - estoque.xlsx", na mesma pasta: busca, material, texto breve,
    quantidade e unidade."""
    from src import planilha

    saida = concluir([busca for _, busca in linhas], resultados)
    dados = []
    for busca in dict.fromkeys(busca for _, busca in linhas):
        resultado = resultados.get(busca)
        for item in resultado.com_estoque if resultado else []:
            dados.append((resultado.padrao, item.material, item.texto, round(item.quantidade, 3), item.unidade))
    if not dados:
        return saida + ["Nenhum material com estoque; nenhuma planilha foi gravada."]
    base, _ = os.path.splitext(caminho)
    destino = base + " - estoque.xlsx"
    planilha.criar(destino, ("Busca", "Material", "Texto breve", "Estoque disponível", "UMB"), dados, aba="Estoque")
    return saida + ["Planilha salva: " + os.path.basename(destino)]
