import os
import shutil
import tempfile
import unittest

from src import sap, simulacao
from src.app import carregar_macros
from tests import RAIZ, carregar_macro

pdfs = carregar_macro("pdfs_mm03")


class SessaoGravando(simulacao.SessaoSimulada):
    def __init__(self, com_selecao_de_visoes=True):
        super().__init__()
        self.passos, self.selecao = [], com_selecao_de_visoes

    def texto(self, id_, valor):
        self.passos.append(("texto", id_, valor))
        super().texto(id_, valor)

    def tecla(self, janela, tecla):
        self.passos.append(("tecla", janela, tecla))
        if janela == "wnd[1]":
            self.selecao = False

    def existe(self, id_):
        return self.selecao if id_ == "wnd[1]" else super().existe(id_)

    def botao(self, id_, botao):
        self.passos.append(("botao", id_, botao))


class TestPdfs(unittest.TestCase):
    def test_vai_direto_na_mm03(self):
        sessao = SessaoGravando()
        pdfs.por_item(sessao, "60149998")
        self.assertEqual(sessao.passos, [
            ("texto", "wnd[0]/tbar[0]/okcd", "/nmm03"), ("tecla", "wnd[0]", 0),
            ("texto", "wnd[0]/usr/ctxtRMMG1-MATNR", "60149998"), ("tecla", "wnd[0]", 0),
            ("tecla", "wnd[1]", 0),  # confirma a seleção de visões
            ("botao", "wnd[0]/titl/shellcont[1]/shell", "ZZZ_VIEW"),
        ])

    def test_sem_selecao_de_visoes(self):
        sessao = SessaoGravando(com_selecao_de_visoes=False)
        pdfs.por_item(sessao, "60149998")
        self.assertNotIn(("tecla", "wnd[1]", 0), sessao.passos)
        self.assertEqual(sessao.passos[-1][2], "ZZZ_VIEW")

    def test_material_que_nao_existe(self):
        sessao = SessaoGravando()
        with self.assertRaises(sap.ErroSap):
            pdfs.por_item(sessao, "x-erro")
        self.assertNotIn("botao", [passo[0] for passo in sessao.passos])

    def test_macro_antiga_da_md04_e_ignorada(self):
        """Quem atualizou ainda tem o pdfs_md04.py na pasta: não pode virar um /pdfs duplicado."""
        pasta = tempfile.mkdtemp()
        for nome in ("pdfs_mm03.py", "precos_me2m.py"):
            shutil.copy(os.path.join(RAIZ, "macros", nome), pasta)
        with open(os.path.join(pasta, "pdfs_md04.py"), "w", encoding="utf-8") as antiga:
            antiga.write('COMANDO = "pdfs"\nTITULO = "PDFs MD04"\nDESCRICAO = ""\nROTULO = ""\n')
        comandos = [(macro.COMANDO, macro.TITULO) for macro in carregar_macros(pasta)]
        self.assertEqual(comandos.count(("pdfs", "PDFs MM03")), 1)
        self.assertNotIn(("pdfs", "PDFs MD04"), comandos)
