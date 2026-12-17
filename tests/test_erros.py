import os
import re
import tempfile
import unittest
from unittest import mock

from src import cambio, erros, planilha, sap
from tests.test_app import ComApp, TecladoFalso


def sem_cores(texto):
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", texto)


class TestExplicar(unittest.TestCase):
    def test_erros_conhecidos(self):
        casos = {
            sap.NAO_ENCONTRADO: "SAP não encontrado",
            "SAP GUI Scripting indisponível: verifique se o scripting está habilitado": "O SAP não deixa o app controlar a tela",
            "não foi possível gravar na planilha: feche o arquivo no Excel e tente de novo": "A planilha está aberta no Excel",
            "sem acesso ao GitHub (timed out); a rede da empresa pode estar bloqueando": "Sem acesso ao GitHub",
        }
        for mensagem, titulo in casos.items():
            self.assertEqual(erros.explicar(Exception(mensagem)).titulo, titulo)

    def test_erro_desconhecido_mostra_a_mensagem_e_o_log(self):
        problema = erros.explicar(Exception("a ME2M não mostrou a coluna Data doc."), "Não foi possível rodar o /precos")
        self.assertEqual(problema.titulo, "Não foi possível rodar o /precos")
        self.assertEqual(problema.causa, ["A ME2M não mostrou a coluna Data doc."])
        self.assertIn(erros.MANDAR_LOG, problema.passos)

    def test_bloco_com_a_mesma_largura_e_trechos_em_branco(self):
        problema = erros.explicar(Exception(sap.NAO_ENCONTRADO))
        linhas = erros.desenhar(problema, 120)
        larguras = {len("".join(t if isinstance(t, str) else t[0] for t in linha)) for linha in linhas}
        self.assertEqual(larguras, {2 + erros.LARGURA})  # um bloco retangular
        passo = next(linha for linha in linhas if any("/login" == t[0] for t in linha if isinstance(t, tuple)))
        self.assertTrue(any(t[0] == "/login" and t[1].startswith("1;38;2;255;255;255") for t in passo[1:]))

    def test_texto_longo_quebra_na_largura(self):
        linhas = erros.desenhar(erros.Problema("Título", "palavra " * 30), 60)
        self.assertTrue(all(len("".join(t if isinstance(t, str) else t[0] for t in linha)) <= 58 for linha in linhas))


class TestErrosNoApp(ComApp):
    def rodar(self, texto):
        for letra in texto:
            self.app.tecla_no_comando(letra)
        self.app.tecla_no_comando("enter")
        self.app.executar_se_nao_for_colagem(TecladoFalso())
        if self.app.ativa:
            self.app.tecla_na_lista("enter", 1.0)
        return sem_cores(self.saida.getvalue())

    def test_sap_fechado(self):
        with mock.patch.object(sap, "conectar", side_effect=sap.ErroSap(sap.NAO_ENCONTRADO)):
            saida = self.rodar("/precos 60126038")
        self.assertIn("✕  SAP não encontrado", saida)
        self.assertIn("→ Abra o SAP e faça login, ou digite /login", saida)
        self.assertNotIn("×", saida)

    def test_sem_cotacao_vira_um_aviso_so(self):
        with mock.patch.object(cambio, "cotacao", side_effect=cambio.ErroCambio("timed out")):
            saida = self.rodar("/precos 60126038 60152681")
        self.assertEqual(saida.count("Sem a cotação do EUR"), 1)
        self.assertIn("2 part numbers em EUR", saida)
        self.assertRegex(saida, r"▌  60126038 +Chicote PWR Rel\S* +55,0018 EUR +sem cotação")
        self.assertIn("2 sem cotação", saida)
        self.assertNotIn("timed out", saida)  # o detalhe vai para o log
        linhas = self.copiado.call_args[0][0].split("\n")
        self.assertEqual(linhas[0], "60126038\tChicote PWR Relé 038\t\t55,0018\tEUR")  # sem o preço em reais

    def test_planilha_aberta_copia_para_o_ctrl_v(self):
        pasta = tempfile.mkdtemp()
        caminho = os.path.join(pasta, "precos.xlsx")
        planilha.criar(caminho, ("PN",), [("60126038",)])
        erro = planilha.ErroPlanilha("não foi possível gravar na planilha: feche o arquivo no Excel e tente de novo")
        with mock.patch.object(planilha, "preencher", side_effect=erro):
            saida = self.rodar("/precos " + caminho)
        self.assertIn("A planilha está aberta no Excel", saida)
        self.assertIn("precos.xlsx está aberta", saida)
        self.assertIn("Copiado para o Ctrl+V", saida)  # o resultado não se perde
        self.assertTrue(self.copiado.called)

    def test_seta_para_cima_repete_a_lista_colada(self):
        self.rodar("/precos")
        self.app.tecla_na_lista("6", 1.0)
        for tecla in list("0126038") + ["enter"] + ["enter"] + list("60152681") + ["enter"]:
            self.app.tecla_na_lista(tecla, 0.01)  # colagem: com uma linha vazia no meio
        self.app.tecla_na_lista("enter", 1.0)
        self.assertEqual(self.app.historico[-1], "/precos 60126038 60152681")
        self.copiado.reset_mock()
        self.app.tecla_no_comando("cima")
        self.assertEqual(self.app.texto, "/precos 60126038 60152681")
        self.app.tecla_no_comando("enter")
        self.app.executar_se_nao_for_colagem(TecladoFalso())
        self.assertEqual(self.copiado.call_args[0][0].split("\n")[1], "")  # a linha vazia continua lá

    def test_coluna_colada_junto_do_comando_vai_inteira_para_o_historico(self):
        for letra in "/precos 60126038":  # "/precos " + Ctrl+V de uma coluna do Excel
            self.app.tecla_no_comando(letra)
        self.app.tecla_no_comando("enter")
        resto = [t for pn in ("60152681", "60149998") for t in list(pn) + ["enter"]]
        self.app.executar_se_nao_for_colagem(TecladoFalso(resto))
        self.app.tecla_na_lista("enter", 1.0)
        self.assertEqual(self.app.historico[-1], "/precos 60126038 60152681 60149998")
        self.assertNotIn("/precos 60126038", self.app.historico)  # o pedaço da primeira linha sai

    def test_buscas_com_espaco_voltam_separadas(self):
        self.rodar("/buscar")
        for tecla in list("dt(2) 1000") + ["enter"] + list("dt(3)") + ["enter"]:
            self.app.tecla_na_lista(tecla, 0.01)
        self.app.tecla_na_lista("enter", 1.0)
        self.assertEqual(self.app.historico[-1], "/buscar dt(2) 1000 | dt(3)")
        self.app.listas_do_historico.clear()  # como se o app tivesse sido aberto de novo
        self.app.executar_comando("/buscar dt(2) 1000 | dt(3)")
        self.assertEqual(self.app.itens, ["dt(2) 1000", "dt(3)"])
