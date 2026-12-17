import unittest

from src import tabela
from src.tela import FAIXA, RUIM, SELO_FALHA, SELO_OK, VERDE


def texto(linha):
    return "".join(trecho if isinstance(trecho, str) else trecho[0] for trecho in linha)


class TestTabela(unittest.TestCase):
    def exemplo(self):
        return tabela.Tabela(
            [("PART NUMBER", "<"), ("PREÇO UN.", ">"), ("DESCRIÇÃO", "<")],
            [(True, [("60126038", "forte"), ("R$ 341,01", "forte"), ("Chicote", "normal")]),
             (False, [("60149998", "forte"), ("sem pedido", "ruim"), ("x" * 60, "normal")])])

    def test_cabecalho_alinhado_com_as_linhas(self):
        cabecalho, primeira, segunda = (texto(linha) for linha in tabela.desenhar(self.exemplo(), 120))
        self.assertEqual(cabecalho.index("PREÇO UN."), primeira.index("R$ 341,01"))  # título mais largo que o valor
        self.assertEqual(cabecalho.index("DESCRIÇÃO"), primeira.index("Chicote"))
        self.assertEqual(primeira.index("R$ 341,01") + len("R$ 341,01"), segunda.index("sem pedido") + len("sem pedido"))

    def test_faixa_barras_e_corte(self):
        cabecalho, primeira, segunda = tabela.desenhar(self.exemplo(), 120)
        self.assertEqual(cabecalho[0][1], FAIXA)
        self.assertEqual(primeira[1], ("▌  ", VERDE))
        self.assertEqual(segunda[1], ("▌  ", RUIM))
        self.assertTrue(texto(segunda).endswith("x" * 39 + "…"))
        self.assertFalse(texto(primeira).endswith(" "))  # sem espaços no fim

    def test_tela_estreita_encolhe_a_descricao(self):
        tabela_larga = self.exemplo()
        cabecalho, primeira, segunda = (texto(linha) for linha in tabela.desenhar(tabela_larga, 60))
        self.assertLessEqual(len(cabecalho), 60)
        self.assertIn("DESCRIÇÃO", cabecalho)  # a última coluna continua na tela
        self.assertTrue(segunda.endswith("…"))
        self.assertLessEqual(len(segunda), 60)

    def test_selos_quebram_na_largura_da_tela(self):
        selos = [("*cabo ext %d*" % numero, "4", numero % 2 == 0) for numero in range(6)]
        linhas = tabela.desenhar(tabela.Tabela([("A", "<")], selos=selos), 50)
        self.assertTrue(texto(linhas[0]).startswith("  Buscas   *cabo ext 0*  4 "))
        self.assertGreater(len(linhas), 2)  # quebrou e deixou uma linha em branco antes da tabela
        self.assertTrue(all(len(texto(linha).rstrip()) <= 50 for linha in linhas))
        cores = [trecho[1] for linha in linhas for trecho in linha if isinstance(trecho, tuple) and trecho[1] in (SELO_OK, SELO_FALHA)]
        self.assertEqual(cores[:2], [SELO_OK, SELO_FALHA])

    def test_linha_de_resumo(self):
        linha = tabela.linha_de_resumo([("5 encontrados", True), ("1 sem pedido", False)], 4.12, copiado=True)
        self.assertEqual(texto(linha), "  ▌ 5 encontrados   ▌ 1 sem pedido   ·   4,1 s   ·   Copiado para o Ctrl+V")
        self.assertEqual(texto(tabela.linha_de_resumo([], 0.5)), "  0,5 s")
