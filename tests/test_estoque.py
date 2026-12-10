import os
import tempfile
import unittest
from unittest import mock

from src import planilha, sap, simulacao
from tests import carregar_macro

estoque = carregar_macro("estoque_ls24")


class SessaoGravando(simulacao.SessaoSimulada):
    def __init__(self):
        super().__init__()
        self.preenchidos = {}

    def texto(self, id_, valor):
        self.preenchidos[id_] = valor
        super().texto(id_, valor)


class TestEstoque(unittest.TestCase):
    def test_lx02_com_centro_e_deposito(self):
        sessao = SessaoGravando()
        busca = estoque.por_item(sessao, "*dt(2)*")
        self.assertEqual(busca.metodo, "LX02")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtS1_LGNUM"], "850")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtWERKS-LOW"], "8500")
        self.assertEqual(sessao.preenchidos[estoque.POSICAO_LX02], "")
        quantidades = {item.material: item.quantidade for item in busca.itens}
        self.assertEqual(quantidades["60126038"], 4)  # a posição PERDA não conta

    def test_ls24_com_centro_e_deposito(self):
        sessao = SessaoGravando()
        busca = estoque.por_item(sessao, "cabo ext. dt(2) 1000")
        self.assertEqual(busca.metodo, "LS24")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtRL01S-LGNUM"], "850")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtRL01S-WERKS"], "8500")
        self.assertEqual([(i.material, i.quantidade) for i in busca.com_estoque], [("60126038", 4.0)])

    def test_sem_o_campo_de_deposito_para_com_erro(self):
        class SemDeposito(simulacao.SessaoSimulada):
            def existe(self, id_):
                return False if "LGNUM" in id_ else super().existe(id_)

        with self.assertRaises(sap.ErroSap) as erro:
            estoque.estoques_lx02(SemDeposito(), "*")
        self.assertIn("depósito 850", str(erro.exception))

    def test_planilha_de_resultado(self):
        pasta = tempfile.mkdtemp()
        entrada = os.path.join(pasta, "buscas.xlsx")
        planilha.criar(entrada, ("Busca",), [("*dt(2)*",)])
        busca = estoque.por_item(simulacao.SessaoSimulada(), "*dt(2)*")
        with mock.patch("src.area_de_transferencia.copiar", return_value=True):
            saida = estoque.preencher_planilha(entrada, [(2, "*dt(2)*")], {"A": "Busca"}, {"*dt(2)*": busca})
        self.assertEqual(saida[-1], "Planilha salva: buscas - estoque.xlsx")
        linhas = planilha.ler(os.path.join(pasta, "buscas - estoque.xlsx"))
        self.assertEqual(linhas[1]["A"], "Busca")
        self.assertEqual(len(linhas) - 1, len(busca.com_estoque))

    def test_cabecalho_da_planilha(self):
        self.assertIn("busca", estoque.CABECALHOS)
        self.assertNotIn("cabo ext", estoque.CABECALHOS)
