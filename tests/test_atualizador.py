import unittest

from src import atualizador


class TestVersoes(unittest.TestCase):
    def test_ordem(self):
        ordem = ["0.10.3-alpha", "0.10.3-beta", "0.10.3", "0.10.4-alpha", "0.11.0-alpha.1", "0.11.0-alpha.2", "1.0.0"]
        self.assertEqual(sorted(reversed(ordem), key=atualizador._ordem), ordem)

    def test_mais_nova(self):
        self.assertTrue(atualizador.mais_nova("0.11.5-alpha", "0.11.4-alpha"))
        self.assertFalse(atualizador.mais_nova("0.11.4-alpha", "0.11.4-alpha"))
        self.assertFalse(atualizador.mais_nova("0.10.0", "0.11.0-alpha"))

    def test_versao_do_codigo(self):
        self.assertEqual(atualizador.versao_do_codigo('x = 1\nVERSAO = "0.12.0-alpha"\n'), "0.12.0-alpha")
        self.assertIsNone(atualizador.versao_do_codigo("nada aqui"))

    def test_arquivos_trocados_pelo_atualizar(self):
        self.assertTrue(atualizador._atualizavel("main.py"))
        self.assertTrue(atualizador._atualizavel("src/app.py"))
        self.assertTrue(atualizador._atualizavel("macros/precos_me2m.py"))
        self.assertTrue(atualizador._atualizavel("assets/horsch-terminal.ico"))
        self.assertFalse(atualizador._atualizavel("tests/test_app.py"))
        self.assertFalse(atualizador._atualizavel(".github/workflows/build.yml"))


class TestProcuraEmSegundoPlano(unittest.TestCase):
    def setUp(self):
        self.original = atualizador.versao_publicada

    def tearDown(self):
        atualizador.versao_publicada = self.original

    def _procurar(self, publicada, local):
        import threading

        achada, fim = [], threading.Event()

        def falsa(ramo, espera=30):
            fim.set()
            if publicada is None:
                raise atualizador.ErroAtualizacao("sem rede")
            return publicada

        atualizador.versao_publicada = falsa
        atualizador.procurar_em_segundo_plano(local, achada.append)
        fim.wait(5)
        threading.Event().wait(0.1)  # dá tempo de a thread chamar avisar()
        return achada

    def test_avisa_so_quando_ha_versao_mais_nova(self):
        self.assertEqual(self._procurar("0.12.0-alpha", "0.11.5-alpha"), ["0.12.0-alpha"])
        self.assertEqual(self._procurar("0.11.5-alpha", "0.11.5-alpha"), [])
        self.assertEqual(self._procurar(None, "0.11.5-alpha"), [])  # sem rede: quieto
