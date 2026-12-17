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
        self.assertAlmostEqual(resultado["60126038"].unitario, 5500.18 / 100 * cambio.COTACAO_SIMULADA * 1.3, places=4)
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
        self.assertEqual(saida, ["Copiado para o Ctrl+V"])
        pn, descricao, preco, original, moeda = copiado[0].split("\n")[0].split("\t")
        self.assertEqual((pn, descricao), ("60126038", "Chicote PWR Relé 038"))
        self.assertEqual(preco, resultado["60126038"].unitario_texto())
        self.assertEqual((original, moeda), ("55,0018", "EUR"))  # exato do SAP, depois do preço em reais
        self.assertEqual(copiado[0].split("\n")[1:], ["", "sem-pedido"])

    def test_euro_com_a_taxa_da_empresa(self):
        preco = precos.Preco(10.0, 1, "EUR", "4500000001", "2026-12-01")
        preco.converter(cambio.Cotacao("EUR", 6.20, "2026-11-27"))
        self.assertEqual(preco.unitario_texto(), "80,60")  # 10,00 × 6,20 × 1,3
        dolar = precos.Preco(10.0, 1, "USD", "4500000002", "2026-12-01")
        dolar.converter(cambio.Cotacao("USD", 5.40, "2026-11-27"))
        self.assertEqual(dolar.unitario_texto(), "54,00")  # sem taxa para o dólar
        real = precos.Preco(10.0, 1, "BRL", "4500000003", "2026-12-01")
        self.assertEqual(real.unitario_texto(), "10,00")
        tabela = precos.tabela(["a", "b", "c"], {"a": preco, "b": dolar, "c": real}, {})
        self.assertEqual(tabela.avisos, ["Valor EUR: 6,2000   ·   Taxa importação: 1,3", "Valor USD: 5,4000"])
        self.assertEqual([linha[1][2][0] for linha in tabela.linhas], ["10,00 EUR", "10,00 USD", "10,00 BRL"])

    def test_preco_original_exato_depois_da_unidade(self):
        preco = precos.Preco(5500.18, 100, "EUR", "4500000001", "2026-12-01")
        preco.converter(cambio.Cotacao("EUR", 6.20, "2026-11-27"))
        self.assertEqual(preco.original_texto(), "55,0018 EUR")  # sem arredondar, na moeda do pedido

    def test_sem_cotacao_o_item_falha(self):
        with mock.patch.object(cambio, "cotacao", side_effect=cambio.ErroCambio("sem rede")):
            resultado = precos.por_lote(simulacao.SessaoSimulada(), ["60126038"])
        self.assertIn("sem rede", str(resultado["60126038"]))

    def test_sem_pedido_traz_a_descricao_da_mm03(self):
        resultado = precos.por_lote(simulacao.SessaoSimulada(), ["60126038", "60149998", "x-erro"])
        self.assertIsInstance(resultado["60149998"], precos.SemPedido)
        self.assertEqual(resultado["60149998"].texto, "RELÉ 12V 25A NA DT(2) C/ DIODO")
        self.assertIn("Nenhum pedido encontrado", str(resultado["60149998"]))
        self.assertIn("não existe", str(resultado["x-erro"]))  # material que não existe continua falhando

    def test_sem_pedido_um_por_vez(self):
        resultado = precos.por_item(simulacao.SessaoSimulada(), "60149998")
        self.assertTrue(resultado.falhou)
        self.assertEqual(resultado.texto, "RELÉ 12V 25A NA DT(2) C/ DIODO")

    def test_planilha_recebe_descricao_sem_preco(self):
        import os, tempfile
        from src import planilha
        resultado = precos.por_lote(simulacao.SessaoSimulada(), ["60126038", "60149998"])
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "p.xlsx")
            planilha.criar(caminho, ["PN"], [["60126038"], ["60149998"]])
            saida = precos.preencher_planilha(caminho, [(2, "60126038"), (3, "60149998")], {"A": "PN"}, resultado)
            self.assertIn("ficaram sem preço", saida[0])
            linhas = planilha.ler(caminho)
        self.assertEqual(linhas[3], {"A": "60149998", "B": "RELÉ 12V 25A NA DT(2) C/ DIODO"})  # sem preço
        self.assertEqual(linhas[2]["D"], "BRL")
        self.assertEqual((linhas[2]["E"], linhas[2]["F"]), ("55.0018", "EUR"))  # preço original e moeda
        self.assertEqual(linhas[1]["E"], "Preço original")

    def test_preco_sempre_com_duas_casas_e_nunca_zero(self):
        casos = {(1278875, 10000): "127,89", (376, 10): "37,60", (20766, 100): "207,66",
                 (360716, 1000): "360,72", (5, 1): "5,00", (9999, 10000): "1,00",
                 # abaixo de R$ 1,00: as mesmas 2 casas
                 (1234, 10000): "0,12", (125, 1000): "0,13", (5, 100): "0,05",
                 # arredondaria para 0,00: sai 0,01
                 (1, 1000): "0,01", (4, 1000): "0,01", (1, 100000): "0,01"}
        for (preco, por), esperado in casos.items():
            resultado = precos.Preco(preco, por, "BRL", "", "2026-12-01")
            self.assertEqual(resultado.unitario_texto(), esperado, (preco, por))
            self.assertEqual(resultado.unitario_arredondado, float(esperado.replace(",", ".")))
