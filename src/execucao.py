"""Lista de itens e execução das macros: a parte do app que fala com o SAP.

A App herda daqui; o app.py cuida do teclado, dos comandos e da tela.
"""
import os
import re
import time

from . import erros as explicacoes, historico, planilha, registro, sap, tabela
from .tela import BOM, DESTAQUE, FRACO, RUIM, TITULO


class Execucao:
    def por_linha(self):
        """Macros com LINHAS = True recebem uma linha da lista por item, na ordem,
        com repetidos e linhas vazias, e só a primeira coluna de cada linha."""
        return bool(getattr(self.ativa, "LINHAS", False))

    def mostrar_problema(self, problema, linha_em_branco=True):
        for linha in explicacoes.desenhar(problema, self.tela.largura):
            self.tela.imprimir(*linha, cortar=True)
        if linha_em_branco:
            self.tela.imprimir()

    def carregar_planilha(self, texto):
        """Lê os itens da coluna A da primeira aba de um .xlsx. A linha 1 é tratada
        como cabeçalho quando não tem números (ex.: "PartNumber") ou, nas macros com
        CABECALHOS, quando é um desses títulos (ex.: "Busca")."""
        caminho = planilha.eh_planilha(texto)
        try:
            linhas = planilha.ler(caminho)
            # Macros com PLANILHA_NOVA gravam o resultado em outro arquivo: a de entrada
            # pode continuar aberta no Excel.
            if hasattr(self.ativa, "preencher_planilha") and not getattr(self.ativa, "PLANILHA_NOVA", False):
                planilha.verificar_gravacao(caminho)
        except planilha.ErroPlanilha as erro:
            registro.erro("/%s: ao ler a planilha" % self.ativa.COMANDO, erro)
            self.mostrar_problema(explicacoes.explicar(erro, "Não foi possível ler a planilha", caminho))
            return False
        itens = []
        for numero in sorted(linhas):
            valor = linhas[numero].get("A", "")
            if numero == 1 and valor and self.eh_cabecalho(valor):
                continue
            if valor:
                itens.append((numero, valor))
        if not itens:
            self.mostrar_problema(explicacoes.Problema(
                "A planilha não tem nada para consultar",
                "A coluna A da primeira aba de %s está vazia." % os.path.basename(caminho),
                ["Coloque os itens na coluna A, um por linha, e rode de novo com `↑` + `Enter`"]))
            return False
        self.planilha = (caminho, itens, linhas.get(1, {}))
        self.itens = [pn for _, pn in itens]
        return True

    def eh_cabecalho(self, valor):
        titulos = getattr(self.ativa, "CABECALHOS", None)
        if titulos is not None:
            return valor.strip().lower() in titulos
        return not re.search(r"\d", valor)

    def adicionar_itens(self, texto, primeira_coluna=False):
        """Separa por espaço, vírgula, ponto e vírgula ou quebra de linha. Com
        primeira_coluna, cada linha vira um item (só o primeiro valor dela, já que a
        vírgula pode ser decimal numa coluna de preço ao lado)."""
        if getattr(self.ativa, "TEXTO_LIVRE", False):
            # Cada linha é um item inteiro, com espaços (ex.: uma busca como "*cabo ext*").
            # A macro pode dividir a linha com dividir() (ex.: vários part numbers numa linha).
            # " | " também separa: é como o histórico guarda uma lista de buscas numa linha.
            dividir = getattr(self.ativa, "dividir", lambda linha: [linha])
            for linha in re.split(r"[\r\n|]+", texto):
                for item in dividir(linha.strip()) if linha.strip() else []:
                    if item not in self.itens:
                        self.itens.append(item)
            return
        if primeira_coluna:
            for linha in texto.splitlines():
                valores = re.split(r"[\s;]+", linha.strip())
                self.itens.append(valores[0] if valores else "")
            return
        for item in re.split(r"[\s,;]+", texto):
            if item and (self.por_linha() or item not in self.itens):
                self.itens.append(item)

    def mostrar_andamento(self, texto, cancelavel=True):
        linha = [("  » ", DESTAQUE), texto]
        if cancelavel:
            linha.append(("   Esc para cancelar", FRACO))
        self.tela.desenhar([linha])

    def pediu_cancelamento(self):
        """Esc cancela entre um item e outro; Ctrl+C fecha o app."""
        teclas = self.teclado.ler()
        if "ctrl-c" in teclas:
            self.sair = True
        return "esc" in teclas or "ctrl-c" in teclas

    def lembrar_execucao(self, macro, linhas):
        """Guarda no histórico o comando com a lista inteira (ou a planilha), para ↑ +
        Enter rodar de novo a mesma consulta, mesmo quando a lista foi colada depois."""
        if not hasattr(self, "historico"):
            return
        nome = "/" + macro.COMANDO
        if self.planilha:
            entrada = "%s %s" % (nome, self.planilha[0])
        else:
            separador = " | " if getattr(macro, "TEXTO_LIVRE", False) else " "
            entrada = "%s %s" % (nome, separador.join(item for item in linhas if item))
            # Nas macros por linha, as linhas vazias contam para o Ctrl+V sair alinhado:
            # a lista exata fica guardada enquanto o app estiver aberto.
            self.listas_do_historico[entrada] = list(linhas)
        # O comando sozinho ("/precos", digitado antes de colar a lista) dá lugar a ele.
        if self.historico and self.historico[-1].split(None, 1)[0].lower() == nome:
            self.historico.pop()
        historico.adicionar(self.historico, entrada)

    def executar_macro(self):
        macro, linhas = self.ativa, list(self.itens)
        while linhas and not linhas[-1]:
            linhas.pop()
        self.lembrar_execucao(macro, linhas)
        itens = []  # cada item roda uma vez só, mesmo se aparecer em várias linhas
        for item in linhas:
            if item and item not in itens:
                itens.append(item)
        resultados, erros = {}, {}
        total, feitos, falhas = len(itens), 0, []
        cancelado, erro_geral = False, None
        comeco = time.monotonic()
        # Macros com tabela(): nada sai item a item; no fim, uma tabela com todos.
        com_tabela = hasattr(macro, "tabela")

        da_planilha = self.planilha
        origem = os.path.basename(da_planilha[0]) if da_planilha else ""
        rotulo = getattr(macro, "ROTULO_SINGULAR", macro.ROTULO) if total == 1 else macro.ROTULO
        contexto = ["%d %s" % (total, rotulo)] + [texto for texto in (getattr(macro, "CONTEXTO", ""), origem) if texto]
        self.tela.imprimir(("  " + macro.TITULO, TITULO), ("  ·  " + "  ·  ".join(contexto), FRACO))
        registro.info("macro /%s · %d %s%s", macro.COMANDO, total, rotulo, origem)
        self.mostrar_andamento("Conectando ao SAP...")
        # inicio() pode devolver outra sessão (uma janela nova) para os itens rodarem nela;
        # fim() roda sempre que inicio() deu certo, mesmo com falha ou cancelamento.
        sessao, preparada, aviso_do_fim = None, False, None
        # Macros demoradas podem mostrar o andamento e checar o Esc no meio de um item.
        macro.andamento = lambda texto: self.mostrar_andamento(texto)
        macro.cancelado = self.pediu_cancelamento
        try:
            sessao = sap.conectar()
            if hasattr(macro, "inicio"):
                self.mostrar_andamento("Preparando o SAP...", cancelavel=False)
                sessao = macro.inicio(sessao) or sessao
            preparada = True
        except Exception as erro:
            erro_geral = erro
            registro.erro("/%s: ao conectar ou preparar o SAP" % macro.COMANDO, erro)

        # Os itens ficam numa coluna de largura fixa, para o resultado sair alinhado.
        largura_do_item = max([len(item) for item in itens] or [0])

        def registrar(item, retorno):
            nonlocal feitos
            resultados[item] = retorno
            # Um resultado com falhou = True conta como falha, mas segue para concluir()
            # e preencher_planilha(); trechos() diz como ele aparece na linha.
            if getattr(retorno, "falhou", False):
                falhas.append(item)
                registro.info("/%s: item %s · %s", macro.COMANDO, item, retorno)
                if com_tabela:
                    return
                self.tela.imprimir(("  × ", RUIM), item.ljust(largura_do_item),
                                   *[("  " + texto, cor) if indice == 0 else (texto, cor)
                                     for indice, (texto, cor) in enumerate(retorno.trechos())])
                return
            feitos += 1
            if com_tabela:
                return
            texto = str(retorno) if retorno is not None else getattr(macro, "SUCESSO", "ok")
            self.tela.imprimir(("  √ ", BOM), item.ljust(largura_do_item), ("  " + texto, FRACO))

        def falhar(item, erro):
            falhas.append(item)
            erros[item] = erro if isinstance(erro, Exception) else Exception(erro)
            registro.erro("/%s: item %s" % (macro.COMANDO, item), erro)
            if not com_tabela:
                self.tela.imprimir(("  × ", RUIM), item.ljust(largura_do_item), ("  %s" % erro, RUIM))

        # por_lote() trata os itens de uma vez e devolve {item: resultado ou exceção}; os
        # itens que ele não devolver seguem com por_item(). Se ele falhar, vão todos um a um.
        pendentes = list(itens)
        if preparada and itens and hasattr(macro, "por_lote"):
            self.mostrar_andamento("Consultando %d %s..." % (total, macro.ROTULO), cancelavel=False)
            try:
                lote = macro.por_lote(sessao, list(itens))
            except Exception as erro:
                lote = None
                registro.erro("/%s: consulta única falhou, seguindo um por vez" % macro.COMANDO, erro)
                self.tela.imprimir()
                self.mostrar_problema(explicacoes.Problema(
                    "A consulta única não funcionou: consultando um por vez",
                    ["O resultado é o mesmo, só mais devagar.", "Detalhe: %s" % erro], nivel=explicacoes.AVISO))
            if lote is not None:
                pendentes = []
                for item in itens:
                    if item not in lote:
                        pendentes.append(item)
                        continue
                    retorno = lote.get(item)
                    if isinstance(retorno, Exception):
                        falhar(item, retorno)
                    elif retorno is None:
                        falhar(item, "sem resultado")
                    else:
                        registrar(item, retorno)

        try:
            if preparada:
                for indice, item in enumerate(pendentes, 1):
                    try:
                        if self.pediu_cancelamento():
                            cancelado = True
                            break
                        self.mostrar_andamento("Processando %d/%d · %s" % (indice, len(pendentes), item))
                        registrar(item, macro.por_item(sessao, item))
                    except KeyboardInterrupt:
                        cancelado = True
                        break
                    except Exception as erro:
                        falhar(item, erro)
        finally:
            if preparada and hasattr(macro, "fim"):
                self.mostrar_andamento("Finalizando...", cancelavel=False)
                try:
                    macro.fim(sessao)
                except Exception as erro:
                    aviso_do_fim = str(erro)
                    registro.erro("/%s: ao finalizar" % macro.COMANDO, erro)

        # Problemas que aparecem em bloco depois do resultado.
        problemas = []
        if aviso_do_fim:
            problemas.append(explicacoes.Problema("O SAP não terminou como devia", aviso_do_fim,
                                            [explicacoes.MANDAR_LOG], nivel=explicacoes.AVISO))
        # O que concluir() e preencher_planilha() devolvem: cada linha é um texto (sai em
        # destaque) ou uma lista de trechos (texto, cor).
        extras = []
        planilha_falhou = False
        # Lista vinda de um .xlsx: preencher_planilha() grava os resultados no arquivo.
        if preparada and resultados and da_planilha and hasattr(macro, "preencher_planilha"):
            caminho, linhas_da_planilha, cabecalho = da_planilha
            try:
                extras += macro.preencher_planilha(caminho, linhas_da_planilha, cabecalho, resultados) or []
            except Exception as erro:
                registro.erro("/%s: ao preencher a planilha" % macro.COMANDO, erro)
                planilha_falhou = True
                problema = explicacoes.explicar(erro, "Não foi possível gravar a planilha", caminho)
                problemas.append(problema)
        # concluir() recebe as linhas da lista e o que por_item devolveu para cada item.
        # Se a planilha não pôde ser gravada, o resultado vai ao menos para o Ctrl+V.
        if preparada and resultados and hasattr(macro, "concluir") and (not da_planilha or planilha_falhou
                                                                         or not hasattr(macro, "preencher_planilha")):
            try:
                extras += macro.concluir(linhas, resultados) or []
            except Exception as erro:
                registro.erro("/%s: ao concluir" % macro.COMANDO, erro)
                problemas.append(explicacoes.explicar(erro, "Não foi possível copiar o resultado"))

        resultado_em_tabela, copiado = None, False
        if com_tabela and (resultados or erros):
            # "Copiado para o Ctrl+V" vai para o resumo, no fim da tabela.
            copiado = tabela.COPIADO in extras
            extras = [linha for linha in extras if linha != tabela.COPIADO]
            feitos_na_ordem = [item for item in itens if item in resultados or item in erros]
            try:
                resultado_em_tabela = macro.tabela(feitos_na_ordem, resultados, erros)
            except Exception as erro:
                registro.erro("/%s: ao montar a tabela" % macro.COMANDO, erro)
                problemas.append(explicacoes.explicar(erro, "Não foi possível montar a tabela"))
            if resultado_em_tabela is not None:
                self.tela.imprimir()
                for linha in tabela.desenhar(resultado_em_tabela, self.tela.largura):
                    self.tela.imprimir(*linha, cortar=True)
        for linha in extras:
            if isinstance(linha, str):
                self.tela.imprimir(("  " + linha, TITULO))
            else:
                self.tela.imprimir(*linha)
        registro.info("/%s terminou · %d ok · %d com falha%s", macro.COMANDO, feitos, len(falhas),
                      " · cancelado" if cancelado else (" · erro geral" if erro_geral is not None else ""))
        if erro_geral is not None:
            self.tela.imprimir()
            self.mostrar_problema(explicacoes.explicar(erro_geral, "Não foi possível rodar o /%s" % macro.COMANDO), False)
        elif cancelado:
            self.tela.imprimir(("  Cancelado · %d concluídos de %d" % (feitos, total), FRACO))
        elif resultado_em_tabela is not None:
            self.tela.imprimir()
            self.tela.imprimir(*tabela.linha_de_resumo(resultado_em_tabela.resumo, time.monotonic() - comeco, copiado))
        elif not falhas:
            self.tela.imprimir(("  Concluído · %d de %d" % (feitos, total), BOM))
        else:
            self.tela.imprimir("  Concluído · ", ("%d com sucesso" % feitos, BOM), " · ", ("%d com falha" % len(falhas), RUIM))
        for problema in problemas:
            self.tela.imprimir()
            self.mostrar_problema(problema, False)
        self.tela.imprimir()
        self.voltar_ao_comando()
