import contextlib
import io
import os
import re
import unittest
from unittest import mock

from src import cofre, credenciais, historico
from src.app import App
from tests import RAIZ


class TecladoFalso:
    """Devolve as teclas de uma vez, como numa colagem, e depois nada."""

    def __init__(self, teclas=()):
        self.teclas = list(teclas)

    def ler(self):
        teclas, self.teclas = self.teclas, []
        return teclas


class ComApp(unittest.TestCase):
    """App de verdade, com a tela indo para um texto e a área de transferência falsa."""

    def setUp(self):
        self.saida = io.StringIO()
        self.redirecionar = contextlib.redirect_stdout(self.saida)
        self.redirecionar.__enter__()
        self.copiar = mock.patch("src.area_de_transferencia.copiar", return_value=True)
        self.copiado = self.copiar.start()
        self.app = App("0.0.0-teste", RAIZ)
        self.app.teclado = TecladoFalso()

    def tearDown(self):
        self.copiar.stop()
        self.redirecionar.__exit__(None, None, None)

    def digitar(self, texto):
        for letra in texto:
            self.app.tecla_no_comando(letra)


class TestApp(ComApp):
    # ---- colagem ----

    def test_lista_colada_junto_do_comando(self):
        """"/precos " + Ctrl+V: a lista inteira entra e só roda com o Enter na linha vazia."""
        self.digitar("/precos 60126038")
        self.app.tecla_no_comando("enter")
        self.assertTrue(self.app.decidir_execucao)
        self.app.executar_se_nao_for_colagem(TecladoFalso(list("60126040") + ["enter"]))
        self.assertEqual(self.app.itens, ["60126038", "60126040"])
        self.assertNotIn("encontrados", self.saida.getvalue())
        self.app.tecla_na_lista("enter", 1.0)
        self.assertIn("2 encontrados", self.saida.getvalue())

    def test_comando_digitado_roda_na_hora(self):
        self.digitar("/precos 60126038")
        self.app.tecla_no_comando("enter")
        self.app.executar_se_nao_for_colagem(TecladoFalso())
        self.assertIn("1 encontrado", self.saida.getvalue())

    # ---- comandos ----

    def test_nome_exato_vem_primeiro(self):
        self.app.definir_texto("/log")
        self.assertEqual(self.app.sugestoes()[0].nome, "log")
        self.app.definir_texto("/lo")
        self.assertEqual([c.nome for c in self.app.sugestoes()], ["login", "log"])

    def test_aviso_de_versao_nova(self):
        self.app.nova_versao = "9.9.9-alpha"
        self.app.desenhar_entrada()
        linha = next(linha for linha in self.saida.getvalue().split("\n") if "9.9.9" in linha)
        self.assertIn("\x1b[1;38;2;255;255;255;48;2;195;23;39m ↑ v9.9.9-alpha \x1b[0m", linha)  # o selo
        self.assertIn("/atualizar", linha)
        self.assertIn("/ para comandos", linha)

    # ---- login e senha ----

    def test_senha_guardada_nunca_aparece(self):
        arquivo = os.path.join(os.environ["HOME"], "sap-teste.ini")
        with open(arquivo, "w", encoding="utf-8") as ini:
            ini.write("[sap]\nconexao = PRD\nusuario = TESTE-APP-HT\nidioma = PT\n")
        senha = "S3nh@-que-nao-pode-vazar"
        with mock.patch.object(credenciais, "ARQUIVO", arquivo):
            try:
                self.app.executar_comando("/login --senha")
                self.assertIsNotNone(self.app.pedindo_senha)
                for letra in senha:
                    self.app.tecla_na_senha(letra)
                self.app.desenhar_entrada()
                self.app.tecla_na_senha("enter")
                self.assertEqual(cofre.ler("TESTE-APP-HT"), senha)
                self.app.executar_comando("/login")
                self.assertIn("Logado como TESTE-APP-HT", self.saida.getvalue())
            finally:
                cofre.esquecer("TESTE-APP-HT")
        self.assertNotIn(senha, self.saida.getvalue())
        self.assertIn("•" * len(senha), self.saida.getvalue())
        self.assertNotIn(senha, "\n".join(historico.ler()))


class TestEstoqueNoApp(ComApp):
    def test_pns_e_texto_na_mesma_lista(self):
        self.digitar("/estoque 60126038 60126040")
        self.app.tecla_no_comando("enter")
        self.app.executar_se_nao_for_colagem(TecladoFalso(list("*dt(2)*") + ["enter"]))
        self.assertEqual(self.app.itens, ["60126038", "60126040", "*dt(2)*"])
        self.app.tecla_na_lista("enter", 1.0)
        saida = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())  # sem as cores
        self.assertIn("Buscas   *dt(2)*  5 com estoque ", saida)  # o selo da busca por texto
        self.assertRegex(saida, r"▌  60126038 +CABO EXT\. DT\(2\) 1000 +4 PEÇ +60126038, \*dt\(2\)\*")
        self.assertIn("5 com estoque   ·", saida)
        self.assertNotIn("consultando um por vez", saida)


class TestPrecosNoApp(ComApp):
    def test_sem_pedido_mostra_descricao_e_vai_para_o_ctrl_v(self):
        self.digitar("/precos 60126038 60149998 00347357")
        self.app.tecla_no_comando("enter")
        self.app.executar_se_nao_for_colagem(TecladoFalso())
        self.app.tecla_na_lista("enter", 1.0)
        saida = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())  # sem as cores
        self.assertRegex(saida, r"PART NUMBER +DESCRIÇÃO +PREÇO ORIGINAL +PREÇO UN\. +ÚLT\. PEDIDO")  # tela de 80: a descrição encolhe
        self.assertRegex(saida, r"▌  60126038 +Chicote PWR Rel… +55,0018 EUR +R\$ 443,31 +16\.11\.2026")
        self.assertRegex(saida, r"▌  60149998 +RELÉ 12V 25A NA… +sem pedido +-")
        self.assertIn("▌ 2 encontrados   ▌ 1 sem pedido", saida)
        self.assertIn("Copiado para o Ctrl+V", saida)
        self.assertNotIn("Falharam", saida)
        linhas = self.copiado.call_args[0][0].split("\n")
        self.assertEqual(linhas[1], "60149998\tRELÉ 12V 25A NA DT(2) C/ DIODO")
        self.assertEqual(linhas[0].split("\t")[2:], ["443,31", "55,0018", "EUR"])  # reais, original e moeda


class TestMenuDeComandos(ComApp):
    def menu(self):
        self.saida.truncate(0)
        self.app.desenhar_entrada()
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())

    def test_grupos_sap_e_app_na_ordem_das_setas(self):
        self.digitar("/")
        tela = self.menu()
        self.assertLess(tela.index("SAP"), tela.index("/pdfs"))
        self.assertLess(tela.index("/precos"), tela.index("APP"))
        self.assertLess(tela.index("APP"), tela.index("/login"))
        nomes = [c.nome for c in self.app.sugestoes()]
        self.assertEqual(nomes.index("precos") < nomes.index("login"), True)  # setas seguem a tela
        self.assertIn("↑↓ escolhe · Tab completa · Enter executa · Esc fecha", tela)

    def test_menu_mostra_o_resumo_e_a_ajuda_a_descricao_completa(self):
        self.digitar("/pre")
        self.assertIn("Preço do último pedido de compra (ME2M)", self.menu())
        self.app.executar_comando("/ajuda precos")
        self.assertIn("Preço em reais do pedido de compra mais recente", self.saida.getvalue())

    def test_ajuda_lista_todos_os_comandos_por_grupo(self):
        with mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((121, 24))):
            self.app.executar_comando("/ajuda")
        saida = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())
        self.assertRegex(saida, r"SAP +O QUE FAZ +EXEMPLO")
        self.assertRegex(saida, r"/precos +Preço do último pedido de compra \(ME2M\) +/precos 60126038")
        self.assertLess(saida.index("/pdfs "), saida.index("  APP"))  # macros no SAP, antes do APP
        self.assertRegex(saida, r"/sair +Fecha o app +Ctrl\+C")
        for comando in self.app.comandos:
            self.assertIn("/" + comando.nome + " ", saida)
        self.assertIn("TECLAS", saida)

    def test_ajuda_tela_estreita_tira_os_exemplos(self):
        with mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((81, 24))):
            self.app.executar_comando("/ajuda")
        saida = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())
        self.assertNotIn("EXEMPLO", saida)
        self.assertTrue(all(len(linha) <= 80 for linha in saida.split("\n")))

    def test_ajuda_de_um_comando(self):
        self.app.executar_comando("/ajuda /estoque")
        saida = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", self.saida.getvalue())
        self.assertIn("COMO USAR", saida)
        self.assertRegex(saida, r"/estoque cabo ext +texto breve: vira \*cabo\*ext\*")
        self.assertRegex(saida, r"Ctrl\+V +part number · descrição · quantidade")
        self.saida.truncate(0)
        self.app.executar_comando("/ajuda nada")
        self.assertIn("Comando desconhecido: /nada", self.saida.getvalue())

    def test_escolhido_tem_a_barra(self):
        self.digitar("/l")
        self.app.tecla_no_comando("baixo")
        self.saida.truncate(0)
        self.app.desenhar_entrada()
        escolhida = self.app.sugestoes()[1].nome
        linha = next(l for l in self.saida.getvalue().split("\n") if "/" + escolhida + " " in l)
        self.assertIn("48;2;58;20;26", linha)  # fundo da seleção
        self.assertIn("▌", linha)

    def test_nome_exato_continua_primeiro(self):
        self.digitar("/log")
        self.assertEqual(self.app.sugestoes()[0].nome, "log")


class TestReiniciarDepoisDeAtualizar(ComApp):
    def test_versao_nova_baixada_reinicia(self):
        from src import atualizador
        with mock.patch.object(atualizador, "versao_publicada", return_value="9.0.0"), \
                mock.patch.object(atualizador, "instalar", return_value=(["main.py"], False)):
            self.app.atualizar()
        self.assertTrue(self.app.reiniciar and self.app.sair)
        self.assertIn("Reiniciando na versão nova", self.saida.getvalue())

    def test_ja_na_versao_mais_nova_continua_aberto(self):
        from src import atualizador
        with mock.patch.object(atualizador, "versao_publicada", return_value="0.0.0-teste"):
            self.app.atualizar()
        self.assertFalse(self.app.reiniciar or self.app.sair)

    def test_main_abre_a_versao_nova_com_os_mesmos_argumentos(self):
        import main
        with mock.patch("sys.argv", ["main.py", "--simular"]), \
                mock.patch("subprocess.call", return_value=0) as chamada, \
                mock.patch("signal.signal"):
            with self.assertRaises(SystemExit) as saida:
                main.reiniciar()
        self.assertEqual(saida.exception.code, 0)
        argumentos = chamada.call_args[0][0]
        self.assertTrue(argumentos[1].endswith("main.py"))
        self.assertEqual(argumentos[2:], ["--simular"])
