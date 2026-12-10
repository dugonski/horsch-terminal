import io
import json
import unittest
import urllib.request

from src import cambio


class TestCambio(unittest.TestCase):
    def setUp(self):
        cambio._guardadas.clear()
        self.urlopen = urllib.request.urlopen

    def tearDown(self):
        urllib.request.urlopen = self.urlopen
        cambio._guardadas.clear()

    def test_escolhe_o_fechamento_mais_recente(self):
        registros = [
            {"cotacaoVenda": 6.11, "dataHoraCotacao": "2026-11-27 10:09:00.0", "tipoBoletim": "Abertura"},
            {"cotacaoVenda": 6.2345, "dataHoraCotacao": "2026-11-27 13:06:28.1", "tipoBoletim": "Fechamento PTAX"},
            {"cotacaoVenda": 6.30, "dataHoraCotacao": "2026-12-02 11:00:00.0", "tipoBoletim": "Intermediário"},
            {"cotacaoVenda": 6.20, "dataHoraCotacao": "2026-11-26 13:06:00.0", "tipoBoletim": "Fechamento PTAX"},
        ]
        cotacao = cambio.escolher("EUR", registros)
        self.assertEqual((cotacao.valor, cotacao.data), (6.2345, "2026-11-27"))

    def test_consulta_uma_vez_por_moeda(self):
        chamadas = []

        class Resposta(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

        def falso(pedido, timeout=0):
            chamadas.append(pedido.full_url)
            dados = {"value": [{"cotacaoVenda": 6.0553, "dataHoraCotacao": "2026-12-01 13:00:00", "tipoBoletim": "Fechamento"}]}
            return Resposta(json.dumps(dados).encode())

        urllib.request.urlopen = falso
        self.assertEqual(cambio.cotacao("EUR").valor, 6.0553)
        cambio.cotacao("eur")
        self.assertEqual(len(chamadas), 1)
        self.assertIn("@moeda='EUR'", chamadas[0])

    def test_sem_cotacao(self):
        with self.assertRaises(cambio.ErroCambio):
            cambio.escolher("EUR", [])
