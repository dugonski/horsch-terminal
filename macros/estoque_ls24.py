"""Estoque disponível por part number ou pelo texto breve (ex.: *dt(2)*).

Part numbers (só números, como 60126038): até 10, um por um na LS24; mais de 10,
todos numa consulta só da LX02. A tela
dela não tem campo de material, então a lista do depósito vem inteira e o app fica
só com as linhas dos part numbers. Se a LX02 falhar, cada um é consultado na LS24.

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

from src import busca_material
from src.busca_material import colunas as _colunas, sem_acento as _sem_acento
from src.formatos import decimal, numero
from src.sap import ErroSap
from src.tabela import COPIADO, Tabela

COMANDO = "estoque"
TITULO = "Estoque"
DESCRICAO = "Estoque disponível por part number ou pelo texto breve (ex.: *dt(2)*)"
RESUMO = "Estoque por part number ou texto breve"  # texto curto do menu de comandos
ROTULO = "itens"
ROTULO_SINGULAR = "item"
TEXTO_LIVRE = True  # a busca vai inteira, mesmo com espaços
CONTEXTO = "depósito 850  ·  centro 8500"  # aparece no título, ao lado da quantidade
# /ajuda: o exemplo da lista de comandos, os jeitos de usar e o que sai.
EXEMPLO = "/estoque cabo ext"
USOS = (("/estoque 60126038 60126040", "até 10: LS24 · mais de 10: LX02"),
        ("/estoque cabo ext", "texto breve: vira *cabo*ext*"),
        ("/estoque + Ctrl+V + Enter + Enter", "pode misturar part numbers e nomes"),
        ("/estoque C:\\buscas.xlsx", 'grava "buscas - estoque.xlsx"'))
SAIDAS = (("Ctrl+V", "part number · descrição · quantidade (sem estoque = 0)"),
          ("PERDA", "posições PERDA não contam"))
# Na planilha de entrada, a linha 1 só é cabeçalho se for um destes títulos (uma busca
# como "cabo ext" não tem números e não pode ser confundida com cabeçalho).
CABECALHOS = ("busca", "buscas", "pesquisa", "texto", "texto breve", "descricao", "descrição", "material", "materiais",
              "pn", "pns", "part number", "part numbers", "partnumber", "codigo", "código")
PLANILHA_NOVA = True  # o resultado vai para "<planilha> - estoque.xlsx"; a de entrada não muda

IDIOMA = busca_material.IDIOMA
CENTRO = "8500"
DEPOSITO = "850"  # nº do depósito (sistema de depósito)
# Campos fixados na tela inicial de cada transação: (id, valor).
SELECAO_LS24 = (("wnd[0]/usr/ctxtRL01S-LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtRL01S-WERKS", CENTRO))
SELECAO_LX02 = (("wnd[0]/usr/ctxtS1_LGNUM", DEPOSITO), ("wnd[0]/usr/ctxtWERKS-LOW", CENTRO))
# Posição de depósito: fica vazia, para a consulta pegar todas as posições.
POSICAO_LX02 = "wnd[0]/usr/ctxtS1_LGPLA-LOW"
SEPARADOR_DECIMAL = ","  # quantidades no formato do SAP em português (4,000 = quatro)
CAMPO_MATERIAL = busca_material.CAMPO_MATERIAL

LIMITE_DA_LS24 = 5  # buscas por texto: acima disso, o estoque vem da LX02 numa consulta só
# Part numbers: até este número, um por um na LS24. A LX02 traz o depósito inteiro (a
# tela dela não filtra por material), o que só compensa com listas maiores.
LIMITE_DE_PNS_NA_LS24 = 10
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
    """Mais de 10 part numbers: todos numa consulta só da LX02. Com até 10, devolve {}
    e eles seguem um por um na LS24 com por_item(), como as buscas por texto."""
    pns = [item for item in itens if eh_pn(item)]
    if len(pns) <= LIMITE_DE_PNS_NA_LS24:
        return {}
    inicio = time.monotonic()
    andamento("Consultando %d part numbers na LX02..." % len(pns))
    estoques = estoques_por_pn_lx02(sap, pns)
    segundos = time.monotonic() - inicio
    resultado = {pn: EstoquePn(pn, estoques.get(_chave(pn)), "LX02", segundos) for pn in pns}
    EstoquePn.ajustar_colunas(list(resultado.values()))
    return resultado


def por_item(sap, busca):
    if eh_pn(busca):  # até 10 part numbers, ou quando a LX02 não deu: um por um na LS24
        inicio = time.monotonic()
        andamento("Estoque de %s na LS24..." % busca)
        quantidade, unidade, texto = _estoque(sap, busca)
        # Sem estoque, o item fica com quantidade 0 só para levar a descrição.
        item = Item(busca, texto, quantidade, unidade) if quantidade or texto else None
        return EstoquePn(busca, item, "LS24", time.monotonic() - inicio)
    padrao = busca_material.padrao_de(busca)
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
            quantidade, unidade, _ = _estoque(sap, material)
            itens.append(Item(material, texto, quantidade, unidade))
        except ErroSap as erro:
            itens.append(Item(material, texto, None, "", str(erro)))
    return Busca(padrao, itens, len(materiais), interrompida, "LS24", time.monotonic() - inicio, aviso)


def _procurar(sap, padrao, ler_tudo=False):
    """(entradas, materiais) da busca F4; acima do limite da LS24, materiais=None."""
    return busca_material.procurar(sap, padrao, None if ler_tudo else LIMITE_DA_LS24)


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
    linhas = sap.linhas_da_lista("wnd[0]/usr")
    return somar_estoque(linhas) + (texto_do_cabecalho(linhas, material),)


def texto_do_cabecalho(linhas, material):
    """Texto breve do cabeçalho da LS24: "Material   60149998 Chicote DT04 IN-Relé"."""
    for linha in linhas:
        partes = linha.split(None, 2)
        if len(partes) == 3 and _sem_acento(partes[0]) == "material" and _chave(partes[1]) == _chave(material):
            return " ".join(partes[2].split())
    return ""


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
    """{chave do material: Item} só dos part numbers com estoque disponível. A tela da
    LX02 não tem campo de material: a consulta traz o depósito inteiro e, na leitura,
    só as linhas dos part numbers são lidas por completo."""
    _abrir_lx02(sap)
    sap.clicar("wnd[0]/tbar[1]/btn[8]")  # Executar
    grade = sap.grade()
    if grade is None:
        tipo, texto = sap.status()
        # Sem nenhuma posição com estoque, a LX02 só avisa na barra de status.
        if tipo != "E" and _sem_acento(texto or "").startswith(("nenhum", "nao ", "no ")):
            return {}
        raise ErroSap(texto or "a LX02 não mostrou a lista de estoque")
    return _somar_lx02(grade, {_chave(pn) for pn in pns})


def _abrir_lx02(sap):
    sap.texto("wnd[0]/tbar[0]/okcd", "/nlx02")
    sap.tecla("wnd[0]", 0)
    _fixar_selecao(sap, SELECAO_LX02, "LX02")
    if sap.existe(POSICAO_LX02):
        sap.texto(POSICAO_LX02, "")


def _somar_lx02(grade, materiais=None):
    """{chave do material: Item} com o estoque disponível somado por material. Com
    materiais (chaves), só as linhas deles são lidas."""
    colunas = _colunas_da_grade(grade.colunas(), COLUNAS_LX02)
    # Centro e depósito, se estiverem na lista: confere linha a linha além da seleção.
    extras = _colunas_da_grade(grade.colunas(), CONFERIDAS_LX02, obrigatorias=False)
    colunas.update(extras)
    conferir = {chave: valor for chave, valor in (("centro", CENTRO), ("deposito", DEPOSITO)) if chave in extras}
    estoques = {}
    filtro = (colunas["material"], lambda valor: _chave(valor) in materiais) if materiais else None
    for linha in grade.valores(list(colunas.values()), filtro=filtro):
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
    number, entra uma vez). Devolve (linhas, avisos); cada linha é
    (buscas que acharam o material, Item ou None, part number ou "")."""
    final, por_chave, avisos = [], {}, []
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
                if resultado.padrao not in por_chave[chave][0]:
                    por_chave[chave][0].append(resultado.padrao)
                continue
            linha = ([resultado.padrao], item, pn)
            por_chave[chave] = linha
            final.append(linha)
    return final, avisos


def concluir(linhas, resultados):
    """Copia a lista final, sem repetidos, para o Ctrl+V: material, texto breve e
    quantidade. Part numbers entram mesmo sem estoque (0)."""
    from src import area_de_transferencia

    copia = []
    for _, item, pn in _lista_final(linhas, resultados)[0]:
        if pn:
            copia.append("%s\t%s\t%s" % (pn, item.texto if item else "", item.quantidade_texto() if item and item.quantidade else "0"))
        elif not item.erro:
            copia.append("%s\t%s\t%s" % (item.material, item.texto, item.quantidade_texto()))
    if copia and area_de_transferencia.copiar("\n".join(copia)):
        return [COPIADO]
    return []


def tabela(buscas, resultados, erros):
    """Selos com cada busca por texto e a lista final, sem repetidos, com part number,
    descrição, estoque disponível e a busca que achou cada material."""
    selos, avisos = [], []
    for busca in buscas:
        if eh_pn(busca):
            continue
        resultado = resultados.get(busca)
        if resultado:
            texto = "%d com estoque" % len(resultado.com_estoque)
            if resultado.interrompida:
                texto += " · interrompida"
            selos.append((resultado.padrao, texto, True))
        else:
            erro = str(erros.get(busca, ""))
            nenhum = erro.startswith("nenhum material")
            selos.append((busca_material.padrao_de(busca), "nenhum" if nenhum else "erro", False))
            if not nenhum:
                avisos.append("%s: %s" % (busca, erro))
    final, avisos_das_buscas = _lista_final(buscas, resultados)
    avisos = avisos_das_buscas + avisos

    linhas, contagem = [], {"com": 0, "sem": 0, "erro": 0}
    for padroes, item, pn in final:
        busca = ", ".join(padroes)
        if pn and not (item and item.quantidade):
            contagem["sem"] += 1
            linhas.append((False, [(pn, "forte"), (item.texto if item else "", "normal"), ("sem estoque", "ruim"), (busca, "fraco")]))
        elif item.erro:
            contagem["erro"] += 1
            linhas.append((False, [(item.material, "forte"), (item.texto, "normal"), (item.erro, "ruim"), (busca, "fraco")]))
        else:
            contagem["com"] += 1
            linhas.append((True, [(pn or item.material, "forte"), (item.texto, "normal"),
                                  (item.quantidade_texto() + " " + item.unidade, "forte"), (busca, "fraco")]))
    for busca in buscas:  # part number que falhou na LS24
        if eh_pn(busca) and busca in erros:
            contagem["erro"] += 1
            linhas.append((False, [(busca, "forte"), ("", "normal"), (str(erros[busca]), "ruim"), (busca, "fraco")]))

    resumo = [("%d com estoque" % contagem["com"], True)]
    if contagem["sem"]:
        resumo.append(("%d sem estoque" % contagem["sem"], False))
    if contagem["erro"]:
        resumo.append(("%d com erro" % contagem["erro"], False))
    colunas = (("PART NUMBER", "<"), ("DESCRIÇÃO", "<"), ("DISPONÍVEL", ">"), ("BUSCA", "<"))
    return Tabela(colunas, linhas, resumo, selos, avisos)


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
