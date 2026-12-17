"""Abre no navegador o PDF (desenho) de cada part number pela MM03."""

COMANDO = "pdfs"
TITULO = "PDFs MM03"
DESCRICAO = "Abre no navegador o PDF de cada part number (MM03)"
RESUMO = "PDF de cada part number (MM03)"  # texto curto do menu de comandos
# /ajuda: o exemplo da lista de comandos, os jeitos de usar e o que sai.
EXEMPLO = "/pdfs 60126038"
USOS = (("/pdfs 60126038 60152681", "numa janela nova do SAP, fechada no fim"),
        ("/pdfs C:\\lista.xlsx", "part numbers da coluna A"))
SAIDAS = (("Navegador", "um PDF por part number"),)
ROTULO = "part numbers"
ROTULO_SINGULAR = "part number"
SUCESSO = "PDF aberto"

CAMPO_MATERIAL = "wnd[0]/usr/ctxtRMMG1-MATNR"
BARRA_DO_TITULO = "wnd[0]/titl/shellcont[1]/shell"


def inicio(sap):
    """Roda uma vez, antes do primeiro item. Abre a MM03 numa janela nova do SAP,
    para não mexer na janela em que você está trabalhando. Todos os itens rodam
    nessa janela nova."""
    return sap.nova_janela("mm03")


def fim(sap):
    """Roda uma vez no fim, mesmo se algum item falhar ou se a execução for
    cancelada: fecha a janela nova."""
    sap.fechar()


def por_item(sap, material):
    """Roda para cada item da lista. Se der erro, o item é marcado como falha
    e o app segue para o próximo."""
    sap.texto("wnd[0]/tbar[0]/okcd", "/nmm03")
    sap.tecla("wnd[0]", 0)

    sap.texto(CAMPO_MATERIAL, material)
    sap.tecla("wnd[0]", 0)
    sap.conferir_status()  # material que não existe

    # Seleção de visões: confirma as que já vêm marcadas (só aparece se não houver visões padrão).
    if sap.existe("wnd[1]"):
        sap.tecla("wnd[1]", 0)
        sap.conferir_status()

    sap.botao(BARRA_DO_TITULO, "ZZZ_VIEW")
    # O próximo item recomeça com /nmm03, que sai desta tela de exibição.


def tabela(itens, resultados, erros):
    """Uma linha por part number: PDF aberto ou o erro do SAP."""
    from src.tabela import Tabela

    linhas = []
    for item in itens:
        if item in erros:
            linhas.append((False, [(item, "forte"), (str(erros[item]), "ruim")]))
        else:
            linhas.append((True, [(item, "forte"), ("PDF aberto no navegador", "fraco")]))
    abertos = len(itens) - len(erros)
    resumo = [("%d %s" % (abertos, "aberto" if abertos == 1 else "abertos"), True)] if abertos or not erros else []
    if erros:
        resumo.append(("%d com falha" % len(erros), False))
    return Tabela((("PART NUMBER", "<"), ("RESULTADO", "<")), linhas, resumo)
