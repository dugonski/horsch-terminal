import os
import tempfile
import unittest
import zipfile

from src import planilha


class TestPlanilha(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.caminho = os.path.join(self.pasta, "teste.xlsx")

    def test_criar_e_ler(self):
        planilha.criar(self.caminho, ("Busca", "Material", "Qtd"),
                       [("*dt(2)*", "00347357", 10), ("cabo & <ext>", "60126038", 4.5)], aba="Estoque")
        linhas = planilha.ler(self.caminho)
        self.assertEqual(linhas[1], {"A": "Busca", "B": "Material", "C": "Qtd"})
        self.assertEqual(linhas[2], {"A": "*dt(2)*", "B": "00347357", "C": "10"})
        self.assertEqual(linhas[3]["A"], "cabo & <ext>")
        self.assertEqual(linhas[3]["C"], "4.5")
        with zipfile.ZipFile(self.caminho) as pacote:
            self.assertIn('name="Estoque"', pacote.read("xl/workbook.xml").decode())

    def test_preencher_mantem_o_resto(self):
        planilha.criar(self.caminho, ("PartNumber", "Descrição"), [("60126038",), ("60126040",)])
        planilha.preencher(self.caminho, {2: {"B": "Cabo", "C": 12.5}, 3: {"C": 7}})
        linhas = planilha.ler(self.caminho)
        self.assertEqual(linhas[1]["B"], "Descrição")
        self.assertEqual(linhas[2], {"A": "60126038", "B": "Cabo", "C": "12.5"})
        self.assertEqual(linhas[3], {"A": "60126040", "C": "7"})

    def test_eh_planilha(self):
        self.assertEqual(planilha.eh_planilha('"C:\\pasta\\lista.xlsx"'), "C:\\pasta\\lista.xlsx")
        self.assertIsNone(planilha.eh_planilha("60126038"))

    def test_arquivo_inexistente(self):
        with self.assertRaises(planilha.ErroPlanilha):
            planilha.ler(os.path.join(self.pasta, "nao-existe.xlsx"))
