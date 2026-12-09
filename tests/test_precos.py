import unittest
from unittest import mock

from src import cambio, simulacao
from tests import carregar_macro

precos = carregar_macro("precos_me2m")


class TestPrecos(unittest.TestCase):
    def setUp(self):
        cambio._guardadas.clear()  # simulado: EUR a 6,20

    def test_consulta_unica_converte_para_reais(self):
        sessao = simulacao.SessaoSimulada()
        resultado = precos.por_lote(sessao, ["60126038", "60126040", "x-erro"])
        self.assertEqual(resultado["60126038"].moeda, "BRL")
        self.assertAlmostEqual(resultado["60126038"].unitario, 5500.18 / 100 * cambio.COTACAO_SIMULADA, places=4)
        self.assertIsInstance(resultado["x-erro"], Exception)
        linha = str(resultado["60126038"])
        self.assertIn("BRL", linha)
        self.assertNotIn("EUR", linha)  # sem o valor original no fim da linha

    def test_campo_material_e_limpo_antes_da_selecao_multipla(self):
        sessao = simulacao.SessaoSimulada()
        ordem = []
        texto, selecao = sessao.texto, sessao.selecao_multipla
        sessao.texto = lambda id_, valor: (ordem.append((id_, valor)), texto(id_, valor))[1]
        sessao.selecao_multipla = lambda botao, valores: (ordem.append(("selecao", tuple(valores))), selecao(botao, valores))[1]
        precos.por_lote(sessao, ["60126038", "60126040"])
        indice = ordem.index(("selecao", ("60126038", "60126040")))
        self.assertIn((precos.CAMPO_MATERIAL, ""), ordem[:indice])

    def test_ctrl_v_em_pn_descricao_preco(self):
        sessao = simulacao.SessaoSimulada()
        resultado = precos.por_lote(sessao, ["60126038"])
        copiado = []
        with mock.patch("src.area_de_transferencia.copiar", side_effect=lambda texto: copiado.append(texto) or True):
            saida = precos.concluir(["60126038", "", "sem-pedido"], {"60126038": resultado["60126038"]})
        self.assertEqual(saida, ["Conteúdo copiado para o Ctrl+V"])
        pn, descricao, preco = copiado[0].split("\n")[0].split("\t")
        self.assertEqual((pn, descricao), ("60126038", "Chicote PWR Relé 038"))
        self.assertEqual(preco, resultado["60126038"].unitario_texto())
        self.assertEqual(copiado[0].split("\n")[1:], ["", "sem-pedido"])

    def test_sem_cotacao_o_item_falha(self):
        with mock.patch.object(cambio, "cotacao", side_effect=cambio.ErroCambio("sem rede")):
            resultado = precos.por_lote(simulacao.SessaoSimulada(), ["60126038"])
        self.assertIn("sem rede", str(resultado["60126038"]))
