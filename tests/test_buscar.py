import os
import tempfile
import unittest
from unittest import mock

from src import busca_material, planilha, simulacao
from src.sap import ErroSap
from tests import carregar_macro

buscar = carregar_macro("buscar_f4")


class TestBuscar(unittest.TestCase):
    def consultar(self, buscas):
        sessao = simulacao.SessaoSimulada()
        return {busca: buscar.por_item(sessao, busca) for busca in buscas}

    def test_sem_asterisco_procura_em_qualquer_parte(self):
        resultado = buscar.por_item(simulacao.SessaoSimulada(), "dt(2) 1000")
        self.assertEqual(resultado.padrao, "*dt(2)*1000*")
        self.assertEqual([material for material, _ in resultado.materiais], ["60126038", "00347352"])

    def test_espacos_viram_asteriscos(self):
        self.assertEqual(busca_material.padrao_de("dnh 1000"), "*dnh*1000*")
        self.assertEqual(busca_material.padrao_de("  cabo   ext  dt(2) "), "*cabo*ext*dt(2)*")
        self.assertEqual(busca_material.padrao_de("*dnh 1000*"), "*dnh 1000*")  # com asterisco, como foi digitado
        resultado = buscar.por_item(simulacao.SessaoSimulada(), "cabo 2000")  # palavras separadas no texto
        self.assertIn("60126040", [material for material, _ in resultado.materiais])

    def test_nome_sem_resultado_falha(self):
        with self.assertRaises(ErroSap):
            buscar.por_item(simulacao.SessaoSimulada(), "nada aqui")

    def test_lista_final_sem_repetidos_e_sem_aviso(self):
        buscas = ["*dt(2) 1000*", "*cabo ext*"]
        resultados = self.consultar(buscas)
        copiado = []
        with mock.patch("src.area_de_transferencia.copiar", side_effect=lambda texto: copiado.append(texto) or True):
            saida = buscar.concluir(buscas, resultados)
        linhas = copiado[0].split("\n")
        materiais = [linha.split("\t")[0] for linha in linhas]
        self.assertEqual(len(materiais), len(set(materiais)))
        self.assertEqual(linhas[0], "60126038\tCABO EXT. DT(2) 1000")  # ordem da lista
        self.assertEqual(saida, ["Copiado para o Ctrl+V"])
        self.assertFalse(any("repetid" in str(linha) for linha in saida))

    def test_lista_cortada_no_maximo_do_sap(self):
        with mock.patch.object(busca_material, "procurar", return_value=(5000, [("1", "x")])):
            resultado = buscar.por_item(simulacao.SessaoSimulada(), "*")
        self.assertIn("lista cortada", str(resultado))

    def test_planilha_de_resultado(self):
        buscas = ["*dt(2) 1000*", "*cabo ext*"]
        resultados = self.consultar(buscas)
        pasta = tempfile.mkdtemp()
        entrada = os.path.join(pasta, "nomes.xlsx")
        planilha.criar(entrada, ("Nome",), [(busca,) for busca in buscas])
        with mock.patch("src.area_de_transferencia.copiar", return_value=True):
            saida = buscar.preencher_planilha(entrada, [(2, buscas[0]), (3, buscas[1])], {"A": "Nome"}, resultados)
        self.assertEqual(saida[-1], "Planilha salva: nomes - busca.xlsx")
        linhas = planilha.ler(os.path.join(pasta, "nomes - busca.xlsx"))
        self.assertEqual(linhas[1], {"A": "Busca", "B": "Part number", "C": "Descrição"})
        self.assertEqual(linhas[2], {"A": "*dt(2) 1000*, *cabo ext*", "B": "60126038", "C": "CABO EXT. DT(2) 1000"})
        self.assertEqual(len(linhas) - 1, len({linha["B"] for linha in linhas.values()}) - 1)
