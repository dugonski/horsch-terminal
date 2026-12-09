import unittest

from src.formatos import data_iso, decimal, numero


class TestNumero(unittest.TestCase):
    def test_formatos_do_sap(self):
        self.assertEqual(numero("1.002,62"), 1002.62)
        self.assertEqual(numero("1,002.62"), 1002.62)
        self.assertEqual(numero("5500,18"), 5500.18)
        self.assertEqual(numero("12-"), -12)
        self.assertIsNone(numero(""))
        self.assertIsNone(numero("abc"))

    def test_tres_digitos_depois_do_separador(self):
        self.assertEqual(numero("1,002"), 1002)  # preço: milhar
        self.assertEqual(numero("4,000", ","), 4.0)  # quantidade do SAP em português: quatro
        self.assertEqual(numero("1.234,500", ","), 1234.5)


class TestDataEDecimal(unittest.TestCase):
    def test_data(self):
        self.assertEqual(data_iso("16.11.2026"), "2026-11-16")
        self.assertEqual(data_iso("11/16/2026"), "2026-11-16")
        self.assertEqual(data_iso("2026.11.16"), "2026-11-16")
        self.assertIsNone(data_iso("16.11"))

    def test_decimal(self):
        self.assertEqual(decimal(55.0018, maximo=4), "55,0018")
        self.assertEqual(decimal(48.1), "48,10")
        self.assertEqual(decimal(4, minimo=0, maximo=3), "4")
