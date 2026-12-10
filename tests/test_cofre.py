import sys
import unittest

from src import cofre


class TestCofre(unittest.TestCase):
    """No Windows (como no GitHub Actions), usa o Gerenciador de Credenciais de verdade;
    fora dele, a memória do app."""

    USUARIO = "TESTE-AUTOMATICO-HT"

    def tearDown(self):
        cofre.esquecer(self.USUARIO)

    def test_guardar_ler_esquecer(self):
        cofre.esquecer(self.USUARIO)
        self.assertEqual(cofre.ler(self.USUARIO), "")
        cofre.guardar(self.USUARIO, "Senh@ com acentuação ç ü 123")
        self.assertEqual(cofre.ler(self.USUARIO.lower()), "Senh@ com acentuação ç ü 123")
        cofre.guardar(self.USUARIO, "trocada")
        self.assertEqual(cofre.ler(self.USUARIO), "trocada")
        self.assertTrue(cofre.esquecer(self.USUARIO))
        self.assertFalse(cofre.esquecer(self.USUARIO))
        self.assertEqual(cofre.ler(self.USUARIO), "")

    def test_senha_vazia(self):
        with self.assertRaises(cofre.ErroCofre):
            cofre.guardar(self.USUARIO, "")

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_usa_o_windows_de_verdade(self):
        cofre.guardar(self.USUARIO, "x")
        self.assertNotIn(cofre._alvo(self.USUARIO), cofre._na_memoria)
