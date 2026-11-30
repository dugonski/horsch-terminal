"""Leitura e escrita de números e datas no formato do SAP."""
import re


def numero(texto, separador_decimal=None):
    """Número no formato do SAP (1.002,62 ou 1,002.62; sinal pode vir no fim).

    Com um só tipo de separador, "1,002" é ambíguo. Sem separador_decimal, três
    dígitos depois dele contam como milhar (certo para preços, que têm 2 casas).
    Com separador_decimal="," (SAP em português), "4,000" é quatro."""
    texto = (texto or "").strip().replace(" ", "")
    negativo = texto.endswith("-") or texto.startswith("-")
    texto = texto.strip("-")
    if not texto or not re.fullmatch(r"[\d.,]+", texto):
        return None
    if "," in texto and "." in texto:
        decimal_ = "," if texto.rfind(",") > texto.rfind(".") else "."
    elif "," in texto or "." in texto:
        separador = "," if "," in texto else "."
        depois = texto.rsplit(separador, 1)[1]
        if separador_decimal:
            decimal_ = separador if separador == separador_decimal and texto.count(separador) == 1 else None
            inteiro, fracao = texto.rsplit(decimal_, 1) if decimal_ else (texto, "0")
            inteiro = re.sub(r"[.,]", "", inteiro) or "0"
            valor = float(inteiro + "." + (fracao or "0"))
            return -valor if negativo else valor
        # 1.002 ou 1,002 (três dígitos no fim, ou o separador repetido) é milhar
        decimal_ = None if (len(depois) == 3 or texto.count(separador) > 1) else separador
    else:
        decimal_ = None
    inteiro, fracao = texto.rsplit(decimal_, 1) if decimal_ else (texto, "0")
    inteiro = re.sub(r"[.,]", "", inteiro) or "0"
    valor = float(inteiro + "." + (fracao or "0"))
    return -valor if negativo else valor


def data_iso(texto):
    """Data no formato do SAP (16.11.2026, 11/16/2026, 2026.11.16...) como 2026-11-16."""
    partes = re.findall(r"\d+", texto or "")
    if len(partes) != 3:
        return None
    if len(partes[0]) == 4:
        ano, mes, dia = partes
    elif "." in texto:
        dia, mes, ano = partes
    else:  # 11/16/2026 ou 11-16-2026
        mes, dia, ano = partes
    try:
        return "%04d-%02d-%02d" % (int(ano), int(mes), int(dia))
    except ValueError:
        return None


def decimal(valor, minimo=2, maximo=2):
    """Número com vírgula decimal, sem separador de milhar (o Sheets e o Excel em
    português leem assim), com no mínimo e no máximo tantas casas."""
    texto = "%.*f" % (maximo, valor)
    if "." in texto:
        inteiro, fracao = texto.split(".")
        fracao = fracao.rstrip("0").ljust(minimo, "0")
        texto = inteiro + ("," + fracao if fracao else "")
    return texto
