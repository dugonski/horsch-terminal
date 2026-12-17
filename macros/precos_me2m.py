"""Preço do pedido de compra mais recente de cada part number, lido direto da ME2M.

A lista da ME2M é lida na tela do SAP, sem exportar para planilha. Os preços são
divididos pela unidade de preço (preço por 100 vira preço por 1) e, no fim, vão
para a área de transferência na mesma ordem da lista colada, para colar de volta
no Excel ou no Google Sheets. Preços em outra moeda (EUR, USD...) são convertidos
para reais pela cotação PTAX de venda mais recente do Banco Central; os em euro
ainda são multiplicados pela taxa da empresa (FATORES).
"""
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

from src import busca_material, cambio, erros as _erros, sap as _sap
from src.formatos import data_iso, decimal, numero
from src.sap import ErroSap
from src.tabela import COPIADO, Tabela
from src.tela import FRACO, RUIM

COMANDO = "precos"
TITULO = "Preços ME2M"
DESCRICAO = "Preço em reais do pedido de compra mais recente de cada part number (ME2M, centro 8500)"
RESUMO = "Preço do último pedido de compra (ME2M)"  # texto curto do menu de comandos
ROTULO = "part numbers"
ROTULO_SINGULAR = "part number"
LINHAS = True  # uma linha colada = um item, para os preços voltarem alinhados
CONTEXTO = "centro 8500"  # aparece no título, ao lado da quantidade
# /ajuda: o exemplo da lista de comandos, os jeitos de usar e o que sai.
EXEMPLO = "/precos 60126038"
USOS = (("/precos 60126038 60152681", "vários part numbers de uma vez"),
        ("/precos + Ctrl+V + Enter + Enter", "coluna copiada do Excel ou do Sheets"),
        ("/precos C:\\lista.xlsx", "preenche a planilha (colunas B a F)"))
SAIDAS = (("Ctrl+V", "part number · descrição · preço R$ · preço original · moeda"),
          ("EUR", "valor × PTAX × 1,3 (taxa de importação)"),
          ("Preço", "sempre 2 casas, mínimo 0,01"))

CENTRO = "8500"
# Depois da conversão pela PTAX, o preço nessas moedas é multiplicado pela taxa da
# empresa: 10,00 EUR com a PTAX a 6,20 vira 10,00 × 6,20 × 1,3 = R$ 80,60.
FATORES = {"EUR": 1.3}
CAMPO_MATERIAL = "wnd[0]/usr/ctxtEM_MATNR-LOW"
CAMPO_CENTRO = "wnd[0]/usr/ctxtEM_WERKS-LOW"
SELECAO_MULTIPLA = "wnd[0]/usr/btn%_EM_MATNR_%_APP_%-VALU_PUSH"

# Colunas procuradas na lista: primeiro pelo nome técnico, depois pelo título na tela.
COLUNAS = {
    "data": (("BEDAT",), ("data doc.", "data documento", "data do documento")),
    "preco": (("NETPR",), ("preço líq.", "preço líquido", "preço liq.")),
    "por": (("PEINH",), ("unidade preço", "unid.preço", "unidade de preço", "por")),
    "moeda": (("WAERS",), ("moeda",)),
    "documento": (("EBELN",), ("documento compras", "documento de compras", "doc.compra")),
    "item": (("EBELP",), ("item",)),
    "material": (("MATNR",), ("material",)),
    "texto": (("TXZ01",), ("texto breve", "txt.breve")),
    "centro": (("WERKS",), ("cen.", "centro")),
}
OBRIGATORIAS = ("data", "preco", "por")


def inicio(sap):
    """Abre a ME2M numa janela nova do SAP, para não mexer na janela em que você está."""
    return sap.nova_janela("me2m")


def fim(sap):
    """Fecha a janela nova, mesmo se algum item falhar ou se a execução for cancelada."""
    sap.fechar()


def por_lote(sap, materiais):
    """Uma consulta só na ME2M com todos os part numbers (seleção múltipla). Precisa
    da coluna Material na lista para saber de quem é cada pedido; sem ela, o app
    consulta um part number por vez com por_item()."""
    sap.texto("wnd[0]/tbar[0]/okcd", "/nme2m")
    sap.tecla("wnd[0]", 0)
    centro_na_selecao = _preencher_centro(sap)
    # O SAP repete no campo Material o último part number usado; vazio, ele não entra
    # como primeira linha da seleção múltipla.
    sap.texto(CAMPO_MATERIAL, "")
    sap.selecao_multipla(SELECAO_MULTIPLA, materiais)
    sap.tecla("wnd[0]", 8)  # Executar (F8)

    grade = sap.grade()
    por_material, textos = {}, {}
    if grade is not None:
        colunas = _localizar_colunas(grade.colunas())
        _completar_com_ocultas(grade, colunas, ("material", "documento", "texto", "centro"))
        _garantir_centro(colunas, centro_na_selecao)
        if "material" not in colunas:
            raise ErroSap("a lista da ME2M não tem a coluna Material, nem oculta")
        for candidato, linha in _candidatos(grade, colunas, textos):
            por_material.setdefault(_chave(linha[colunas["material"]]), []).append(candidato)

    resultado = {}
    for material in materiais:
        candidatos = por_material.get(_chave(material))
        try:
            resultado[material] = (_mais_recente(candidatos) if candidatos
                                   else _sem_pedido(sap, material, textos.get(_chave(material))))
        except (cambio.ErroCambio, ErroSap) as erro:
            resultado[material] = ErroSap(str(erro))
    Preco.ajustar_colunas([valor for valor in resultado.values() if isinstance(valor, (Preco, SemPedido, SemCotacao))])
    return resultado


def por_item(sap, material):
    sap.texto("wnd[0]/tbar[0]/okcd", "/nme2m")
    sap.tecla("wnd[0]", 0)
    centro_na_selecao = _preencher_centro(sap)
    sap.texto(CAMPO_MATERIAL, material)
    sap.tecla("wnd[0]", 8)  # Executar (F8)

    grade = sap.grade()
    if grade is None:
        return _sem_pedido(sap, material)

    colunas = _localizar_colunas(grade.colunas())
    _completar_com_ocultas(grade, colunas, ("documento", "texto", "centro"))
    _garantir_centro(colunas, centro_na_selecao)
    textos = {}
    candidatos = [candidato for candidato, _ in _candidatos(grade, colunas, textos)]
    if not candidatos:
        return _sem_pedido(sap, material, next(iter(textos.values()), None))
    try:
        return _mais_recente(candidatos)
    except cambio.ErroCambio as erro:
        raise ErroSap(str(erro))


SEM_PEDIDO = "Nenhum pedido encontrado"



def _sem_pedido(sap, material, texto=None):
    """Part number sem pedido no centro: o texto breve vem da própria ME2M (linhas de
    outros centros ou sem preço) ou, se ela não mostrou nada, da MM03. Material que
    não existe falha com a mensagem do SAP."""
    if texto is None:
        texto = busca_material.texto_da_mm03(sap, material)
    return SemPedido(material, texto)


def _preencher_centro(sap):
    """Filtra a ME2M pelo centro já na seleção. Devolve False se o campo não existir."""
    try:
        sap.texto(CAMPO_CENTRO, CENTRO)
        return True
    except ErroSap:
        return False


def _garantir_centro(colunas, centro_na_selecao):
    """Sem o filtro na seleção e sem a coluna Cen. na lista, não há como garantir o
    centro: melhor parar do que devolver o preço de outro centro."""
    if not centro_na_selecao and "centro" not in colunas:
        raise ErroSap("não foi possível filtrar pelo centro %s: o campo Centro não apareceu na seleção "
                      "da ME2M e a lista não tem a coluna Cen." % CENTRO)


def _candidatos(grade, colunas, textos=None):
    """Pedidos do centro com data e preço, como (candidato, linha). Linhas de
    subtotal, itens sem preço (grátis) e pedidos de outros centros ficam de fora,
    mas o texto breve de todas vai para textos ({material: texto})."""
    for ordem, linha in enumerate(grade.valores(list(colunas.values()))):
        if textos is not None and "texto" in colunas and linha[colunas["texto"]].strip():
            material = _chave(linha[colunas["material"]]) if "material" in colunas else ""
            textos.setdefault(material, linha[colunas["texto"]])
        if "centro" in colunas and linha[colunas["centro"]].strip() != CENTRO:
            continue
        data = data_iso(linha[colunas["data"]])
        preco = numero(linha[colunas["preco"]])
        por = numero(linha[colunas["por"]]) or 1
        if not data or not preco or preco <= 0:
            continue
        documento = linha.get(colunas.get("documento"), "")
        moeda, texto = linha.get(colunas.get("moeda"), ""), linha.get(colunas.get("texto"), "")
        yield (data, documento, ordem, preco, por, moeda, texto), linha


def _mais_recente(candidatos):
    data, documento, _, preco, por, moeda, texto = max(candidatos)
    resultado = Preco(preco, por, moeda, documento, data, texto)
    # Tudo sai em reais. Sem a cotação, o pedido aparece mesmo assim, sem o preço em reais.
    if resultado.moeda and resultado.moeda.upper() != cambio.REAL:
        try:
            resultado.converter(cambio.cotacao(resultado.moeda, simular=_sap.SIMULAR))
        except cambio.ErroCambio as erro:
            return SemCotacao(resultado, erro)
    return resultado


def _chave(material):
    """O SAP mostra materiais numéricos sem os zeros à esquerda."""
    material = material.strip().upper()
    return material.lstrip("0") or material if material.isdigit() else material


def concluir(linhas, resultados):
    """Copia part number, texto breve, preço unitário em reais, preço original e moeda
    original, uma linha por part number e na ordem da lista. O preço original vem
    depois do preço em reais para não mudar as colunas de quem já colava. Sem pedido, a linha leva part number e texto breve,
    sem preço; part numbers que falharam levam só o part number e linhas vazias da lista
    continuam vazias."""
    from src import area_de_transferencia

    valores = []
    for pn in linhas:
        resultado = resultados.get(pn) if pn else None
        if isinstance(resultado, SemPedido):
            valores.append("%s\t%s" % (pn, resultado.texto))
        elif isinstance(resultado, SemCotacao):  # sem o preço em reais, com o original
            valores.append("\t".join((pn, resultado.texto, "", resultado.original_texto(com_moeda=False),
                                      resultado.moeda_original)))
        elif resultado:
            valores.append("\t".join((pn, resultado.texto, resultado.unitario_texto(),
                                      resultado.original_texto(com_moeda=False), resultado.moeda_original)))
        else:
            valores.append(pn)
    if area_de_transferencia.copiar("\n".join(valores)):
        return [COPIADO]
    # Sem área de transferência: mostra na tela, para copiar à mão.
    return ["Não foi possível copiar automaticamente. Preços na ordem da lista:"] + [
        valor.replace("\t", "  ") or "-" for valor in valores]


# Colunas da planilha: achadas pelo cabeçalho da linha 1; sem cabeçalho, B a F.
# (coluna padrão, nomes aceitos no cabeçalho, título escrito quando ele está vazio)
COLUNAS_DA_PLANILHA = {
    "descricao": ("B", ("descricao", "texto breve", "texto"), "Descrição"),
    "preco": ("C", ("preco", "preco unitario", "preco liquido"), "Preço"),
    "moeda": ("D", ("moeda",), "Moeda"),
    "original": ("E", ("preco original",), "Preço original"),
    "moeda_original": ("F", ("moeda original",), "Moeda original"),
}


def preencher_planilha(caminho, linhas, cabecalho, resultados):
    """Grava descrição (texto breve), preço unitário, moeda, preço original e moeda
    original ao lado de cada part number da planilha. Linhas sem pedido recebem só a descrição."""
    from src import planilha

    titulos = {_sem_acento(titulo): coluna for coluna, titulo in cabecalho.items()}
    colunas = {}
    for chave, (padrao, nomes, _) in COLUNAS_DA_PLANILHA.items():
        colunas[chave] = next((titulos[nome] for nome in nomes if nome in titulos), padrao)

    valores, estilos = {}, {}
    # Linha 1 é cabeçalho (não é um part number): completa os títulos que faltam, com a
    # formatação da A1, sem trocar um título já escrito.
    if cabecalho and all(linha != 1 for linha, _ in linhas):
        faltando = {colunas[chave]: titulo for chave, (_, _, titulo) in COLUNAS_DA_PLANILHA.items()
                    if not cabecalho.get(colunas[chave])}
        if faltando:
            valores[1], estilos[1] = faltando, "A"

    for linha, pn in linhas:
        resultado = resultados.get(pn)
        if isinstance(resultado, SemPedido):
            if resultado.texto:
                valores[linha] = {colunas["descricao"]: resultado.texto}
        elif isinstance(resultado, SemCotacao):
            valores[linha] = {colunas["descricao"]: resultado.texto,
                              colunas["original"]: resultado.original,
                              colunas["moeda_original"]: resultado.moeda_original}
        elif resultado:
            valores[linha] = {colunas["descricao"]: resultado.texto,
                              colunas["preco"]: resultado.unitario_arredondado,
                              colunas["moeda"]: resultado.moeda,
                              colunas["original"]: resultado.original,
                              colunas["moeda_original"]: resultado.moeda_original}
    preenchidas = len([linha for linha in valores if linha != 1 or 1 not in estilos])
    if not preenchidas:
        return ["Nenhum preço encontrado; a planilha não foi alterada."]
    planilha.preencher(caminho, valores, estilos)
    com_preco = len([pn for _, pn in linhas if isinstance(resultados.get(pn), Preco)])
    if com_preco < len(linhas):
        return ["Linhas sem pedido no centro %s ou sem cotação ficaram sem preço na planilha." % CENTRO]
    return []


def _sem_acento(texto):
    texto = unicodedata.normalize("NFKD", texto.strip().lower())
    return "".join(letra for letra in texto if not unicodedata.combining(letra))


class SemCotacao:
    """Pedido em outra moeda sem a cotação do dia (sem internet, Banco Central fora do
    ar). Conta como falha, mas segue com o texto breve e o preço original."""
    falhou = True

    def __init__(self, preco, erro):
        self.preco, self.erro = preco, erro
        self.texto, self.data, self.moeda_original = preco.texto, preco.data, preco.moeda
        self.original = preco.original

    def original_texto(self, com_moeda=True):
        return self.preco.original_texto(com_moeda)

    def trechos(self):
        return [(self.texto + "  ", FRACO), ("sem cotação do %s (%s)" % (self.moeda_original, self.erro), RUIM)]

    def __str__(self):
        return "  ".join(texto for texto, _ in self.trechos())


class SemPedido:
    """Part number sem pedido com preço no centro. Conta como falha, mas mostra o texto
    breve na tela e vai para o Ctrl+V; o aviso fica no lugar do preço e da data."""
    falhou = True

    def __init__(self, material, texto=""):
        self.material = material
        self.texto = " ".join(texto.split())
        self.largura_do_texto = Preco.LARGURA_DO_TEXTO

    def trechos(self):
        texto = self.texto
        if len(texto) > self.largura_do_texto:
            texto = texto[:self.largura_do_texto - 1] + "…"
        return [(texto.ljust(self.largura_do_texto) + "  ", FRACO), (SEM_PEDIDO, RUIM)]

    def __str__(self):
        return "  ".join(texto for texto, _ in self.trechos())


class Preco:
    def __init__(self, preco, por, moeda, documento, data, texto=""):
        self.preco, self.por, self.moeda, self.documento, self.data = preco, por, moeda, documento, data
        self.texto = " ".join(texto.split())  # sem tabs ou quebras, para não desalinhar a colagem
        self.largura_do_texto, self.largura_do_preco = self.LARGURA_DO_TEXTO, self.LARGURA_DO_PRECO
        self.cotacao = None  # cambio.Cotacao, quando o pedido foi em outra moeda
        self.fator = 1  # taxa da empresa para a moeda do pedido (FATORES)

    def converter(self, cotacao):
        """Passa o preço para reais, já com a taxa da empresa da moeda do pedido."""
        self.fator = FATORES.get(cotacao.moeda.upper(), 1)
        self.cotacao, self.moeda = cotacao, cambio.REAL

    @classmethod
    def ajustar_colunas(cls, precos):
        """Na consulta única todos os resultados chegam juntos: as colunas ficam com a
        largura do maior texto e do maior preço, em vez do máximo possível."""
        if not precos:
            return
        texto = min(cls.LARGURA_DO_TEXTO, max(len(preco.texto) for preco in precos))
        valor = max([len(preco.unitario_texto()) for preco in precos if isinstance(preco, Preco)] or [0])
        for preco in precos:
            preco.largura_do_texto, preco.largura_do_preco = texto, valor

    @property
    def original(self):
        """O preço como está no SAP, só dividido pela unidade de preço, na moeda do
        pedido e sem arredondar: 5500,18 EUR por 100 vira 55,0018."""
        return round(self.preco / self.por, 6)

    @property
    def moeda_original(self):
        return self.cotacao.moeda if self.cotacao else self.moeda

    def original_texto(self, com_moeda=True):
        """"55,0018 EUR" na tela; sem a moeda, o número para o Ctrl+V."""
        texto = decimal(self.original, minimo=2, maximo=6)
        return "%s %s" % (texto, self.moeda_original) if com_moeda else texto

    @property
    def unitario(self):
        return self.preco / self.por * (self.cotacao.valor if self.cotacao else 1) * self.fator

    @property
    def unitario_arredondado(self):
        """Preço unitário com 2 casas, arredondado como dinheiro (0,125 vira 0,13, não
        como o float do Python). Preço que arredondaria para 0,00 sai como 0,01: a
        peça tem preço e não pode parecer de graça. É o mesmo valor na tela, no
        Ctrl+V e na planilha."""
        valor = float(Decimal(repr(self.unitario)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        return valor if valor > 0 else 0.01

    def unitario_texto(self):
        """Sempre 2 casas (207,66 · 37,60): com 3 casas, uma planilha em inglês leria
        a vírgula como milhar (360,716 viraria 360716)."""
        return decimal(self.unitario_arredondado, minimo=2, maximo=2)

    # Larguras máximas das colunas na tela (o texto breve do SAP tem até 40 caracteres).
    # Consultando um part number por vez, cada linha sai antes das outras e usa estas.
    LARGURA_DO_TEXTO = 40
    LARGURA_DO_PRECO = 10

    def __str__(self):
        """Uma linha em colunas de largura fixa: texto breve, preço unitário e moeda,
        data e pedido."""
        texto = self.texto
        if len(texto) > self.largura_do_texto:
            texto = texto[:self.largura_do_texto - 1] + "…"
        colunas = [texto.ljust(self.largura_do_texto),
                   self.unitario_texto().rjust(self.largura_do_preco) + " " + self.moeda.ljust(3),
                   ".".join(reversed(self.data.split("-")))]
        if self.documento:
            colunas.append("pedido " + self.documento)
        return "  ".join(colunas)


def _completar_com_ocultas(grade, colunas, chaves):
    """Material, número do pedido e texto breve podem estar ocultos no layout
    (aparecendo só nas linhas de agrupamento); tenta lê-los pelo nome técnico."""
    for chave in chaves:
        if chave not in colunas:
            nome = COLUNAS[chave][0][0]
            if grade.coluna_oculta(nome):
                colunas[chave] = nome


def _localizar_colunas(disponiveis):
    nomes = {nome.upper(): nome for nome, _ in disponiveis}
    titulos = {titulo.strip().lower(): nome for nome, titulo in disponiveis if titulo}
    achadas = {}
    for chave, (tecnicos, rotulos) in COLUNAS.items():
        for candidato in tecnicos:
            if candidato in nomes:
                achadas[chave] = nomes[candidato]
                break
        else:
            for rotulo in rotulos:
                if rotulo in titulos:
                    achadas[chave] = titulos[rotulo]
                    break
    faltando = [chave for chave in OBRIGATORIAS if chave not in achadas]
    if faltando:
        nomes_legiveis = {"data": "Data doc.", "preco": "Preço líq.", "por": "Unidade preço"}
        raise ErroSap("a ME2M não mostrou a(s) coluna(s) %s; colunas na tela: %s" % (
            ", ".join(nomes_legiveis[chave] for chave in faltando),
            ", ".join(titulo or nome for nome, titulo in disponiveis)))
    return achadas


def tabela(itens, resultados, erros):
    """Uma linha por part number: descrição, preço unitário em reais e data do pedido."""
    linhas, contagem = [], {"ok": 0, "sem": 0, "cotacao": 0, "erro": 0}
    sem_cotacao = {}  # moeda: quantos ficaram sem preço
    for pn in itens:
        resultado = resultados.get(pn)
        if isinstance(resultado, Preco):
            contagem["ok"] += 1
            linhas.append((True, [(pn, "forte"), (resultado.texto, "normal"), (resultado.original_texto(), "fraco"),
                                  ("R$ " + resultado.unitario_texto(), "forte"),
                                  (".".join(reversed(resultado.data.split("-"))), "fraco")]))
        elif isinstance(resultado, SemCotacao):
            contagem["cotacao"] += 1
            sem_cotacao[resultado.moeda_original] = sem_cotacao.get(resultado.moeda_original, 0) + 1
            linhas.append((False, [(pn, "forte"), (resultado.texto, "normal"), (resultado.original_texto(), "fraco"),
                                   ("sem cotação", "ruim"), (".".join(reversed(resultado.data.split("-"))), "fraco")]))
        elif isinstance(resultado, SemPedido):
            contagem["sem"] += 1
            linhas.append((False, [(pn, "forte"), (resultado.texto, "normal"), ("", "fraco"), ("sem pedido", "ruim"), ("-", "fraco")]))
        else:
            contagem["erro"] += 1
            linhas.append((False, [(pn, "forte"), (str(erros.get(pn, "sem resultado")), "ruim"), ("", "fraco"), ("", "fraco"), ("", "fraco")]))
    resumo = [("%d %s" % (contagem["ok"], "encontrado" if contagem["ok"] == 1 else "encontrados"), True)]
    if contagem["sem"]:
        resumo.append(("%d sem pedido" % contagem["sem"], False))
    if contagem["cotacao"]:
        resumo.append(("%d sem cotação" % contagem["cotacao"], False))
    if contagem["erro"]:
        resumo.append(("%d com erro" % contagem["erro"], False))
    colunas = (("PART NUMBER", "<"), ("DESCRIÇÃO", "<"), ("PREÇO ORIGINAL", ">"), ("PREÇO UN.", ">"), ("ÚLT. PEDIDO", "<"))
    problemas = [_erros.sem_cotacao(moeda, quantidade) for moeda, quantidade in sorted(sem_cotacao.items())]
    return Tabela(colunas, linhas, resumo, avisos=_avisos_de_conversao(resultados.values()), problemas=problemas)


def _avisos_de_conversao(resultados):
    """Uma linha por moeda convertida, para quem ler a tabela saber de onde veio o preço:
    "Valor EUR: 6,2345   ·   Taxa importação: 1,3"."""
    cotacoes = {}
    for resultado in resultados:
        if isinstance(resultado, Preco) and resultado.cotacao:
            cotacoes[resultado.cotacao.moeda] = (resultado.cotacao, resultado.fator)
    avisos = []
    for moeda, (cotacao, fator) in sorted(cotacoes.items()):
        aviso = "Valor %s: %s" % (moeda, decimal(cotacao.valor, minimo=4, maximo=4))
        if fator != 1:
            aviso += "   ·   Taxa importação: %s" % decimal(fator, minimo=1, maximo=4)
        avisos.append(aviso)
    return avisos
