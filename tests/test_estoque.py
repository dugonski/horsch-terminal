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


class TestEstoquePorPn(unittest.TestCase):
    def test_reconhece_part_number(self):
        self.assertTrue(estoque.eh_pn("60126038"))
        self.assertTrue(estoque.eh_pn("00347357"))
        self.assertFalse(estoque.eh_pn("*dt(2)*"))
        self.assertFalse(estoque.eh_pn("cabo ext 1000"))
        self.assertEqual(estoque.dividir("60126038 60126040, 00347357"), ["60126038", "60126040", "00347357"])
        self.assertEqual(estoque.dividir("cabo ext 1000"), ["cabo ext 1000"])

    def test_consulta_unica_na_lx02(self):
        sessao = SessaoGravando()
        resultado = estoque.por_lote(sessao, ["60126038", "*dt(2)*", "347357", "60000000"])
        self.assertEqual(set(resultado), {"60126038", "347357", "60000000"})  # a busca por texto fica de fora
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtS1_LGNUM"], "850")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtWERKS-LOW"], "8500")
        self.assertEqual(sessao._lote, ["60126038", "347357", "60000000"])
        self.assertEqual(resultado["60126038"].item.quantidade, 4)  # sem a posição PERDA
        self.assertEqual(resultado["347357"].item.quantidade, 10)  # zeros à esquerda não importam
        self.assertIsNone(resultado["60000000"].item)
        self.assertIn("sem estoque", str(resultado["60000000"]))
        self.assertIn("CABO EXT. DT(2) 1000", str(resultado["60126038"]))

    def test_sem_lote_nao_consulta(self):
        self.assertEqual(estoque.por_lote(SessaoGravando(), ["*dt(2)*"]), {})

    def test_um_por_um_na_ls24(self):
        resultado = estoque.por_item(SessaoGravando(), "60126040")
        self.assertEqual((resultado.metodo, resultado.item.quantidade), ("LS24", 12))

    def test_ctrl_v_e_planilha_incluem_pn_sem_estoque(self):
        resultado = estoque.por_lote(SessaoGravando(), ["60126038", "60000000"])
        copiado = []
        with mock.patch("src.area_de_transferencia.copiar", side_effect=lambda texto: copiado.append(texto) or True):
            saida = estoque.concluir(["60126038", "60000000"], resultado)
        self.assertEqual(copiado[0].split("\n"), ["60126038\tCABO EXT. DT(2) 1000\t4", "60000000\t\t0"])
        self.assertEqual(saida, ["Copiado para o Ctrl+V"])
        pasta = tempfile.mkdtemp()
        entrada = os.path.join(pasta, "pns.xlsx")
        planilha.criar(entrada, ("PN",), [("60126038",), ("60000000",)])
        with mock.patch("src.area_de_transferencia.copiar", return_value=True):
            estoque.preencher_planilha(entrada, [(2, "60126038"), (3, "60000000")], {"A": "PN"}, resultado)
        linhas = planilha.ler(os.path.join(pasta, "pns - estoque.xlsx"))
        self.assertEqual(linhas[3], {"A": "60000000", "B": "60000000", "D": "0"})  # sem estoque: 0


class TestListaDeNomes(unittest.TestCase):
    """Vários nomes: um de cada vez, juntos numa lista final sem repetidos."""

    def consultar(self, buscas):
        sessao = simulacao.SessaoSimulada()
        return {busca: estoque.por_item(sessao, busca) for busca in buscas}

    def test_lista_final_sem_repetidos(self):
        buscas = ["*dt(2) 1000*", "*cabo ext*"]  # 60126038 aparece nas duas
        resultados = self.consultar(buscas)
        copiado = []
        with mock.patch("src.area_de_transferencia.copiar", side_effect=lambda texto: copiado.append(texto) or True):
            saida = estoque.concluir(buscas, resultados)
        materiais = [linha.split("\t")[0] for linha in copiado[0].split("\n")]
        self.assertEqual(len(materiais), len(set(materiais)))
        self.assertEqual(materiais[0], "60126038")  # na ordem da lista: o primeiro nome vem antes
        self.assertEqual(len(materiais), 5)
        self.assertEqual(saida, ["Copiado para o Ctrl+V"])  # sem aviso de repetidos

    def test_material_do_pn_nao_repete_na_lista_dos_nomes(self):
        pn = estoque.por_lote(simulacao.SessaoSimulada(), ["60126038"])
        resultados = dict(pn, **self.consultar(["*dt(2) 1000*"]))
        copiado = []
        with mock.patch("src.area_de_transferencia.copiar", side_effect=lambda texto: copiado.append(texto) or True):
            estoque.concluir(["60126038", "*dt(2) 1000*"], resultados)
        self.assertEqual(copiado[0].split("\n"), ["60126038\tCABO EXT. DT(2) 1000\t4"])

    def test_planilha_uma_linha_por_material(self):
        buscas = ["*dt(2) 1000*", "*cabo ext*"]
        resultados = self.consultar(buscas)
        pasta = tempfile.mkdtemp()
        entrada = os.path.join(pasta, "nomes.xlsx")
        planilha.criar(entrada, ("Busca",), [(busca,) for busca in buscas])
        with mock.patch("src.area_de_transferencia.copiar", return_value=True):
            estoque.preencher_planilha(entrada, [(2, buscas[0]), (3, buscas[1])], {"A": "Busca"}, resultados)
        linhas = planilha.ler(os.path.join(pasta, "nomes - estoque.xlsx"))
        materiais = [linha["B"] for numero, linha in sorted(linhas.items()) if numero > 1]
        self.assertEqual(len(materiais), len(set(materiais)))
        self.assertEqual(linhas[2]["A"], "*dt(2) 1000*, *cabo ext*")  # os dois nomes acharam


class TestCampoMaterialLX02(unittest.TestCase):
    def sessao_com(self, campo_que_existe):
        class Sessao(SessaoGravando):
            def existe(self, id_):
                if "MATNR-LOW" in id_:
                    return id_.endswith("/ctxt" + campo_que_existe)
                return super().existe(id_)

            def selecao_multipla(self, botao, valores):
                self.botao_usado = botao
                super().selecao_multipla(botao, valores)
        return Sessao()

    def test_usa_o_campo_que_existe_na_tela(self):
        for campo, botao in (("MATNR-LOW", "btn%_MATNR_%"), ("S1_MATNR-LOW", "btn%_S1_MATNR_%")):
            sessao = self.sessao_com(campo)
            estoque.estoques_por_pn_lx02(sessao, ["60126038"])
            self.assertIn(botao, sessao.botao_usado)
            self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxt" + campo], "")

    def test_sem_campo_de_material_cai_para_a_ls24(self):
        with self.assertRaises(sap.ErroSap) as erro:
            estoque.estoques_por_pn_lx02(self.sessao_com("NENHUM"), ["60126038"])
        self.assertIn("MATNR-LOW", str(erro.exception))
