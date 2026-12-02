"""Cotação de moedas em reais, pela PTAX do Banco Central (API pública, sem chave).

Usa a cotação de venda do fechamento mais recente; num fim de semana ou feriado,
vale a do último dia útil. Cada moeda é consultada uma vez por execução do app.
"""
import datetime
import json
import urllib.error
import urllib.parse
import urllib.request

URL = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
       "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
DIAS_PARA_TRAS = 10  # cobre feriados emendados com fim de semana
REAL = "BRL"
COTACAO_SIMULADA = 6.2


class ErroCambio(Exception):
    pass


class Cotacao:
    def __init__(self, moeda, valor, data):
        self.moeda, self.valor, self.data = moeda, valor, data  # data como "2026-11-27"


_guardadas = {}


def cotacao(moeda, simular=False):
    """Cotação de 1 unidade da moeda em reais."""
    moeda = moeda.strip().upper()
    if moeda not in _guardadas:
        if simular:
            _guardadas[moeda] = Cotacao(moeda, COTACAO_SIMULADA, datetime.date.today().isoformat())
        else:
            _guardadas[moeda] = _consultar(moeda)
    return _guardadas[moeda]


def _consultar(moeda):
    hoje = datetime.date.today()
    inicio = hoje - datetime.timedelta(days=DIAS_PARA_TRAS)
    parametros = {
        "@moeda": "'%s'" % moeda,
        "@dataInicial": "'%s'" % inicio.strftime("%m-%d-%Y"),
        "@dataFinalCotacao": "'%s'" % hoje.strftime("%m-%d-%Y"),
        "$format": "json",
    }
    url = URL + "?" + urllib.parse.urlencode(parametros, safe="@'$")
    pedido = urllib.request.Request(url, headers={"User-Agent": "horsch-terminal"})
    try:
        with urllib.request.urlopen(pedido, timeout=20) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as erro:
        raise ErroCambio("não foi possível buscar a cotação do %s no Banco Central (%s)" % (moeda, erro))
    return escolher(moeda, dados.get("value") or [])


def escolher(moeda, registros):
    """A cotação de venda do fechamento mais recente (ou o boletim mais recente,
    se o fechamento do dia ainda não saiu)."""
    validos = [r for r in registros if r.get("cotacaoVenda") and r.get("dataHoraCotacao")]
    if not validos:
        raise ErroCambio("o Banco Central não tem cotação do %s nos últimos %d dias" % (moeda, DIAS_PARA_TRAS))
    fechamentos = [r for r in validos if "fechamento" in str(r.get("tipoBoletim", "")).lower()]
    escolhido = max(fechamentos or validos, key=lambda r: r["dataHoraCotacao"])
    return Cotacao(moeda, float(escolhido["cotacaoVenda"]), escolhido["dataHoraCotacao"][:10])
