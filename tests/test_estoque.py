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
        with mock.patch.object(estoque, "LIMITE_DE_PNS_NA_LS24", 2):
            resultado = estoque.por_lote(sessao, ["60126038", "*dt(2)*", "347357", "60000000"])
        self.assertEqual(set(resultado), {"60126038", "347357", "60000000"})  # a busca por texto fica de fora
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtS1_LGNUM"], "850")
        self.assertEqual(sessao.preenchidos["wnd[0]/usr/ctxtWERKS-LOW"], "8500")
        self.assertEqual(sessao._lote, [])  # a LX02 não tem campo de material: nada de seleção múltipla
        self.assertFalse(any("MATNR" in campo for campo in sessao.preenchidos))
        self.assertEqual(resultado["60126038"].item.quantidade, 4)  # sem a posição PERDA
        self.assertEqual(resultado["347357"].item.quantidade, 10)  # zeros à esquerda não importam
        self.assertIsNone(resultado["60000000"].item)
        self.assertIn("sem estoque", str(resultado["60000000"]))
        self.assertIn("CABO EXT. DT(2) 1000", str(resultado["60126038"]))

    def test_sem_lote_nao_consulta(self):
        self.assertEqual(estoque.por_lote(SessaoGravando(), ["*dt(2)*"]), {})

    def test_ate_10_part_numbers_vao_para_a_ls24(self):
        pns = ["6012603%d" % numero for numero in range(10)]
        self.assertEqual(estoque.por_lote(SessaoGravando(), pns), {})  # seguem um por um
        self.assertEqual(len(estoque.por_lote(SessaoGravando(), pns + ["60000000"])), 11)  # mais de 10: LX02

    def test_descricao_do_cabecalho_da_ls24(self):
        linhas = ["Nº depósito           850      Horsch do Brasil Prod.",
                  "Material              60149998 Chicote DT04 IN-Relé quatro DT06 OUT", "Centro                8500"]
        self.assertEqual(estoque.texto_do_cabecalho(linhas, "60149998"), "Chicote DT04 IN-Relé quatro DT06 OUT")
        self.assertEqual(estoque.texto_do_cabecalho(linhas, "60126038"), "")  # outro material
        resultado = estoque.por_item(SessaoGravando(), "60000000")  # sem estoque, mas com descrição
        self.assertEqual(resultado.quantidade_texto, "0")

    def test_um_por_um_na_ls24(self):
        resultado = estoque.por_item(SessaoGravando(), "60126040")
        self.assertEqual((resultado.metodo, resultado.item.quantidade), ("LS24", 12))

    def test_ctrl_v_e_planilha_incluem_pn_sem_estoque(self):
        resultado = {pn: estoque.por_item(SessaoGravando(), pn) for pn in ("60126038", "60000000")}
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


class TestLX02SemCampoDeMaterial(unittest.TestCase):
    """A tela da LX02 não tem campo de material: vem o depósito inteiro e o app filtra."""

    def test_le_por_completo_so_as_linhas_dos_part_numbers(self):
        sessao, grades = SessaoGravando(), []
        grade = sessao.grade
        sessao.grade = lambda: grades.append(grade()) or grades[-1]
        estoques = estoque.estoques_por_pn_lx02(sessao, ["60126038", "347357"])
        self.assertEqual(set(estoques), {"60126038", "347357"})  # o depósito tem outros materiais
        self.assertGreater(len(grades[-1]._linhas), len(grades[-1].lidas))
        lidas = {linha["MATNR"].lstrip("0") for linha in grades[-1].lidas}
        self.assertEqual(lidas, {"60126038", "347357"})
