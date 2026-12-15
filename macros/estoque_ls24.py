"""Estoque disponível por part number ou pelo texto breve (ex.: *dt(2)*).

Part numbers (só números, como 60126038) vão todos numa consulta só da LX02, filtrada
pelos materiais (seleção múltipla); se a LX02 falhar, cada um é consultado na LS24.

Busca por texto breve:
1. Na LS24, abre a busca de material (F4) e pesquisa o texto breve com curingas.
2. Fica só com os resultados em português.
3. Estoque disponível:
   - até 5 materiais: consulta a LS24 de um por um;
   - mais de 5: vai direto para a LX02, sem ler a lista da busca, e faz uma consulta
     só, filtrada pelo mesmo texto (posições PERDA não contam). Se a LX02 falhar,
     volta para a LS24.
LS24 e LX02 sempre no depósito 850 e no centro 8500.
Cada nome da lista é consultado de um por vez; no fim, os materiais de todas as
buscas viram uma lista final só, sem repetidos (o mesmo material achado por dois
nomes entra uma vez). Ela mostra só os materiais com estoque e vai para o Ctrl+V:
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
DESCRICAO = "Estoque disponível por part number ou pelo texto breve (ex.: *dt(2)*)"
ROTULO = "itens"
ROTULO_SINGULAR = "item"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços
# Na planilha de entrada, a linha 1 só é cabeçalho se for um destes títulos (uma busca
# como "cabo ext" não tem números e não pode ser confundida com cabeçalho).
CABECALHOS = ("busca", "buscas", "pesquisa", "texto", "texto breve", "descricao", "descrição", "material", "materiais",
              "pn", "pns", "part number", "part numbers", "partnumber", "codigo", "código")
PLANILHA_NOVA = True  # o resultado vai para "<planilha> - estoque.xlsx"; a de entrada não muda

IDIOMA = "PT"
CENTRO = "8500"
DEPOSITO = "850"  # nº do depósito (sistema de depósito)
# Campos fixados na tela inicial de cada transação: (id, valor).
SELECAO_LS24 = (("wnd[0]/usr/ctxtRL01S-LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtRL01S-WERKS", CENTRO))
SELECAO_LX02 = (("wnd[0]/usr/ctxtS1_LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtWERKS-LOW", CENTRO))
# Material na LX02: seleção múltipla com os part numbers da lista.
CAMPO_MATERIAL_LX02 = "wnd[0]/usr/ctxtS1_MATNR-LOW"
SELECAO_MATERIAL_LX02 = "wnd[0]/usr/btn%_S1_MATNR_%_APP_%-VALU_PUSH"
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


def eh_pn(item):
    """Part number: só números (60126038, 00347357). Qualquer outra coisa é texto breve."""
    return bool(re.fullmatch(r"\d{6,18}", item.strip()))


def dividir(linha):
    """Vários part numbers na mesma linha ("60126038 60126040") viram itens separados;
    uma busca por texto ("cabo ext 1000") continua inteira."""
    partes = [parte for parte in re.split(r"[\s,;]+", linha) if parte]
    return partes if len(partes) > 1 and all(eh_pn(parte) for parte in partes) else [linha]


def por_lote(sap, itens):
    """Todos os part numbers da lista numa consulta só da LX02. As buscas por texto
    não vêm aqui: seguem uma por uma com por_item()."""
    pns = [item for item in itens if eh_pn(item)]
    if not pns:
        return {}
    inicio = time.monotonic()
    andamento("Consultando %d part numbers na LX02..." % len(pns))
    estoques = estoques_por_pn_lx02(sap, pns)
    segundos = time.monotonic() - inicio
    resultado = {pn: EstoquePn(pn, estoques.get(_chave(pn)), "LX02", segundos) for pn in pns}
    EstoquePn.ajustar_colunas(list(resultado.values()))
    return resultado


def por_item(sap, busca):
    if eh_pn(busca):  # só quando a LX02 não deu: um por um na LS24
        inicio = time.monotonic()
        andamento("Estoque de %s na LS24..." % busca)
        quantidade, unidade = _estoque(sap, busca)
        item = Item(busca, "", quantidade, unidade) if quantidade else None
        return EstoquePn(busca, item, "LS24", time.monotonic() - inicio)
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
    _abrir_lx02(sap)
    if sap.existe(CAMPO_MATERIAL_LX02):
        sap.texto(CAMPO_MATERIAL_LX02, "")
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
    estoques = _somar_lx02(grade)
    return sorted(estoques.values(), key=lambda item: (item.texto, item.material))


def estoques_por_pn_lx02(sap, pns):
    """{chave do material: Item} só dos part numbers com estoque disponível."""
    _abrir_lx02(sap)
    sap.texto(CAMPO_MATERIAL_LX02, "")
    sap.selecao_multipla(SELECAO_MATERIAL_LX02, pns)
    sap.clicar("wnd[0]/tbar[1]/btn[8]")  # Executar
    grade = sap.grade()
    if grade is None:
        tipo, texto = sap.status()
        # Sem nenhuma posição com estoque, a LX02 só avisa na barra de status.
        if tipo != "E" and _sem_acento(texto or "").startswith(("nenhum", "nao ", "no ")):
            return {}
        raise ErroSap(texto or "a LX02 não mostrou a lista de estoque")
    return _somar_lx02(grade)


def _abrir_lx02(sap):
    sap.texto("wnd[0]/tbar[0]/okcd", "/nlx02")
    sap.tecla("wnd[0]", 0)
    _fixar_selecao(sap, SELECAO_LX02, "LX02")
    if sap.existe(POSICAO_LX02):
        sap.texto(POSICAO_LX02, "")


def _somar_lx02(grade):
    """{chave do material: Item} com o estoque disponível somado por material."""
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
    return estoques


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


class EstoquePn:
    """Estoque de um part number. item é None quando não há estoque disponível."""
    por_pn, aviso = True, ""
    LARGURA_DO_TEXTO = 40

    def __init__(self, pn, item, metodo, segundos=0.0):
        self.pn, self.item, self.metodo, self.segundos = pn, item, metodo, segundos
        self.padrao = pn
        self.largura_do_texto, self.largura_do_numero = self.LARGURA_DO_TEXTO, 0

    @property
    def itens(self):
        return [self.item] if self.item else []

    @property
    def com_estoque(self):
        return [self.item] if self.item and self.item.quantidade else []

    @property
    def quantidade_texto(self):
        return self.item.quantidade_texto() if self.com_estoque else "0"

    @classmethod
    def ajustar_colunas(cls, resultados):
        """Consulta única: colunas com a largura do maior texto e do maior número."""
        if not resultados:
            return
        texto = min(cls.LARGURA_DO_TEXTO, max(len(r.item.texto) if r.item else 0 for r in resultados))
        numero_ = max(len(r.quantidade_texto) for r in resultados)
        for resultado in resultados:
            resultado.largura_do_texto, resultado.largura_do_numero = texto, numero_

    def __str__(self):
        if not self.com_estoque:
            return "sem estoque disponível no depósito %s" % DEPOSITO
        texto = self.item.texto
        if len(texto) > self.largura_do_texto:
            texto = texto[:self.largura_do_texto - 1] + "…"
        colunas = [self.item.quantidade_texto().rjust(self.largura_do_numero) + " " + self.item.unidade]
        if self.largura_do_texto and texto:
            colunas.insert(0, texto.ljust(self.largura_do_texto))
        return "  ".join(colunas)


def _lista_final(buscas, resultados):
    """Junta o resultado de todas as buscas numa lista só, na ordem da lista colada,
    sem repetir material (o mesmo material achado por dois nomes, ou por nome e part
    number, entra uma vez). Devolve (linhas, avisos, repetidos); cada linha é
    (buscas que acharam o material, Item ou None, part number ou "")."""
    final, por_chave, avisos, repetidos = [], {}, [], 0
    for busca in dict.fromkeys(buscas):
        resultado = resultados.get(busca)
        if not resultado:
            continue
        if getattr(resultado, "por_pn", False):
            # Part number: entra mesmo sem estoque (quantidade 0).
            entradas = [(resultado.item, resultado.pn)]
        else:
            if resultado.aviso:
                avisos.append(resultado.aviso)
            entradas = [(item, "") for item in resultado.com_estoque + [item for item in resultado.itens if item.erro]]
        for item, pn in entradas:
            chave = _chave(pn or item.material)
            if chave in por_chave:
                repetidos += 1
                if resultado.padrao not in por_chave[chave][0]:
                    por_chave[chave][0].append(resultado.padrao)
                continue
            linha = ([resultado.padrao], item, pn)
            por_chave[chave] = linha
            final.append(linha)
    return final, avisos, repetidos


def concluir(linhas, resultados):
    """Lista final dos materiais com estoque achados pelos nomes (e dos que deram
    erro), sem repetidos, e cópia para o Ctrl+V: material, texto breve e quantidade."""
    from src import area_de_transferencia

    final, avisos, repetidos = _lista_final(linhas, resultados)
    saida = [[("    " + aviso, FRACO)] for aviso in avisos]
    copia = []
    for _, item, pn in final:
        if pn:  # part number: já saiu na própria linha
            copia.append("%s\t%s\t%s" % (pn, item.texto if item else "", item.quantidade_texto() if item and item.quantidade else "0"))
        elif not item.erro:
            copia.append("%s\t%s\t%s" % (item.material, item.texto, item.quantidade_texto()))

    itens = [item for _, item, pn in final if not pn]
    if itens:
        com_estoque = len([item for item in itens if not item.erro])
        resumo = "Lista final · %d %s com estoque" % (com_estoque, "material" if com_estoque == 1 else "materiais")
        if repetidos:
            resumo += " · %d %s" % (repetidos, "repetido removido" if repetidos == 1 else "repetidos removidos")
        saida.append(resumo)  # texto puro: o app mostra em destaque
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
    if copia and area_de_transferencia.copiar("\n".join(copia)):
        saida.append("Conteúdo copiado para o Ctrl+V")
    return saida


def preencher_planilha(caminho, linhas, cabecalho, resultados):
    """Mostra a mesma lista da tela e grava em "<planilha> - estoque.xlsx", na mesma
    pasta, uma linha por material (sem repetidos): buscas que o acharam, material,
    texto breve, quantidade e unidade. Part numbers entram mesmo sem estoque (0)."""
    from src import planilha

    buscas = [busca for _, busca in linhas]
    saida = concluir(buscas, resultados)
    dados = []
    for padroes, item, pn in _lista_final(buscas, resultados)[0]:
        if pn:
            com_estoque = item and item.quantidade
            dados.append((", ".join(padroes), pn, item.texto if item else "",
                          round(item.quantidade, 3) if com_estoque else 0, item.unidade if com_estoque else ""))
        elif not item.erro:
            dados.append((", ".join(padroes), item.material, item.texto, round(item.quantidade, 3), item.unidade))
    if not dados:
        return saida + ["Nenhum material com estoque; nenhuma planilha foi gravada."]
    base, _ = os.path.splitext(caminho)
    destino = base + " - estoque.xlsx"
    planilha.criar(destino, ("Busca", "Material", "Texto breve", "Estoque disponível", "UMB"), dados, aba="Estoque")
    return saida + ["Planilha salva: " + os.path.basename(destino)]
