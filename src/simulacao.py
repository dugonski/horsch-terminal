"""Sessão e listas de mentira do SAP, usadas com --simular (e nos testes).

Imitam só o que as macros usam: ME2M (preços), LS24 (busca F4 e estoque) e LX02.
Itens contendo "erro" falham, para testar as mensagens.
"""
import fnmatch
import time

from .sap import ErroSap


class GradeSimulada:
    """Grade de mentira da ME2M usada com --simular."""

    COLUNAS = [("MATNR", "Material"), ("TXZ01", "Texto breve"), ("EBELN", "Documento compras"), ("EBELP", "Item"), ("BEDAT", "Data doc."),
               ("WERKS", "Cen."), ("NETPR", "Preço líq."), ("WAERS", "Moeda"), ("PEINH", "Unidade preço")]

    def __init__(self, materiais):
        self._linhas = []
        for material in materiais:
            base = sum(ord(letra) for letra in material) % 90 + 5
            por = 100 if base % 2 else 1
            preco = base * por + 0.18
            self._linhas += [
                {"MATNR": material, "TXZ01": "Outro centro", "EBELN": "4509999999", "EBELP": "10",
                 "BEDAT": "24.11.2026", "WERKS": "8100", "NETPR": "1,00", "WAERS": "EUR", "PEINH": "1"},
                {"MATNR": material, "TXZ01": "Chicote PWR Relé %s" % material[-3:], "EBELN": "4501707798", "EBELP": "20", "BEDAT": "16.11.2026", "WERKS": "8500",
                 "NETPR": ("%.2f" % preco).replace(".", ","), "WAERS": "EUR", "PEINH": str(por)},
                {"MATNR": material, "TXZ01": "Chicote PWR Relé %s" % material[-3:], "EBELN": "4501672232", "EBELP": "110", "BEDAT": "20.08.2026", "WERKS": "8500",
                 "NETPR": ("%.2f" % (preco * 0.8)).replace(".", ","), "WAERS": "EUR", "PEINH": str(por)},
            ]

    def colunas(self):
        return list(self.COLUNAS)

    def coluna_oculta(self, nome, amostra=30):
        return False

    def valores(self, colunas):
        return [{coluna: linha.get(coluna, "") for coluna in colunas} for linha in self._linhas]


class GradeDeColunasSimulada:
    """Lista de colunas da janela de filtro de uma lista ALV."""

    def colunas(self):
        return [("SELTEXT", "Coluna")]

    def valores(self, colunas):
        return [{"SELTEXT": nome} for nome in ("Posição no depósito", "Material", "Texto breve material",
                                                "Estoque disponível", "Unidade de medida básica")]


class GradeLX02Simulada:
    """Lista de estoques da LX02, filtrada ou não pelo texto breve."""

    def __init__(self, posicoes, catalogo, filtro, materiais=()):
        textos = {material: texto for texto, idioma, material in catalogo if idioma == "PT"}
        self._linhas = [{"LGPLA": posicao, "MATNR": material, "MAKTX": textos.get(material, ""), "VERME": quantidade,
                         "MEINS": "PEÇ"} for posicao, material, quantidade in posicoes]
        if filtro:
            self._linhas = [linha for linha in self._linhas if fnmatch.fnmatch(linha["MAKTX"].lower(), filtro.lower())]
        if materiais:  # seleção múltipla de materiais na tela inicial
            chaves = {material.lstrip("0") for material in materiais}
            self._linhas = [linha for linha in self._linhas if linha["MATNR"].lstrip("0") in chaves]

    def colunas(self):
        return [("LGPLA", "PosDepósit"), ("MATNR", "Material"), ("MAKTX", "Texto breve material"),
                ("VERME", "Estq.dispon."), ("MEINS", "UMB")]

    def valores(self, colunas, filtro=None):
        self.lidas = [linha for linha in self._linhas if not filtro or filtro[1](linha.get(filtro[0], ""))]
        return [{coluna: linha.get(coluna, "") for coluna in colunas} for linha in self.lidas]

    def coluna_oculta(self, nome, amostra=30):
        return False


class SessaoSimulada:
    """Sessão de mentira usada com --simular. Itens contendo "erro" falham."""

    # Busca F4 de material (texto breve, idioma, material) e estoques da LS24 de mentira.
    CATALOGO = [
        ("CABO CONEX. DT(2)-OHNE(2)  3500", "PT", "60007059"), ("CABO EXT. DT(2)  500 -2,5", "PT", "00347351"),
        ("CABO EXT. DT(2) 1000", "PT", "60126038"), ("CABO EXT. DT(2) 1000 -2,5", "PT", "00347352"),
        ("CABO EXT. DT(2) 1500", "PT", "60126039"), ("CABO EXT. DT(2) 2000", "PT", "60126040"),
        ("CABO EXT. DT(2) 80 1.0 C/ DIODO", "PT", "60042119"), ("KABEL VERL. DT(2) 500", "DE", "60126037"),
        ("CABO EXT. DT(2) SUPR.DIODO + LED VERM.", "PT", "60077542"), ("CABO EXTENSÃO DT(2) 2500 -2,5", "PT", "00347355"),
        ("CHICOTE PWR RELÉ", "PT", "60152681"), ("CABO EXT. DT(3) 1000", "PT", "60126099"),
        ("CABO EXT. DT(2) 3000 -2,5", "PT", "00347356"), ("CABO EXT. DT(2) 3500 -2,5", "PT", "00347357"),
        ("CABO EXT. DT(2) 5000 -2,5", "PT", "00347360"), ("CABO EXT. DT(2) 8000 -2,5", "PT", "60120760"),
    ]
    # Materiais que existem, mas não têm pedido no centro (a descrição vem da MM03).
    SEM_PEDIDO = {"60149998": "RELÉ 12V 25A NA DT(2) C/ DIODO"}
    ESTOQUES = {"60126038": ["4,000"], "60126040": ["10,000", "2,000"], "00347355": ["1,000"]}
    # Posições da LX02: (posição, material, quantidade disponível)
    LX02 = [("AA04-44-06", "00347360", "7"), ("AB03-12-01", "60126040", "46"), ("AP01-51-04", "00347357", "9"),
            ("AP03-50-02", "60120760", "18"), ("AP05-02-05", "60120760", "10"), ("AP20-21-03", "60126038", "4"),
            ("CQ-LAB", "00347357", "1"), ("PERDA", "60126038", "1"), ("AP99-01-01", "60152681", "3")]

    def __init__(self):
        self._material = ""
        self._lote = []
        self._okcd = ""
        self._tela = ""        # "", "ls24" (tela inicial) ou "estoque" (lista)
        self._popup = None     # None, "restricao" ou "lista"
        self._padrao = ""
        self._material_ls24 = ""
        self._filtro_lx02 = None   # padrão aplicado no filtro da lista da LX02
        self._padrao_lx02 = ""

    def definir(self, id_, propriedade, valor):
        pass

    def titulo(self, janela="wnd[1]"):
        if janela == "wnd[1]" and self._popup == "lista":
            achados = [item for item in self.CATALOGO if fnmatch.fnmatch(item[0].lower(), self._padrao.lower())]
            return "H4P(1)/100 Nº do material %d Entradas" % len(achados)
        return "Restringir área de valores"

    def grade_em(self, id_):
        return GradeDeColunasSimulada()

    def texto(self, id_, valor):
        if id_.endswith("RL01S-MATNR"):
            self._material_ls24 = valor
        elif id_.endswith("MATNR") or id_.endswith("MATNR-LOW"):
            self._material, self._lote = valor, []
        elif "G_SELFLD_TAB-LOW" in id_:
            self._padrao = valor
        elif "DYN001-LOW" in id_:
            self._padrao_lx02 = valor
        elif id_.endswith("okcd"):
            self._material, self._lote, self._okcd = "", [], valor

    def existe(self, id_):
        if id_.startswith("wnd[2]"):
            return self._popup == "valores"
        if id_.startswith("wnd[1]"):
            return self._popup is not None
        if id_.endswith("RL01S-MATNR"):
            return self._tela == "ls24"
        return True

    def focar(self, id_):
        pass

    def ler(self, id_, propriedade="Text"):
        if id_.endswith("MAKT-MAKTX") and self._tela == "mm03":
            return self._texto_do_material()
        raise ErroSap('elemento "%s" não encontrado na tela do SAP (simulado)' % id_)

    def ler_por_nome(self, nome, tipo="GuiTextField", base="wnd[0]/usr"):
        return self.ler(nome)

    def _texto_do_material(self):
        if self._material in self.SEM_PEDIDO:
            return self.SEM_PEDIDO[self._material]
        textos = {material: texto for texto, _, material in self.CATALOGO}
        return textos.get(self._material, "PEÇA SIMULADA %s" % self._material)

    def linhas_da_lista(self, base="wnd[0]/usr"):
        time.sleep(0.05)
        self.leituras_de_lista = getattr(self, "leituras_de_lista", 0) + 1
        if base.startswith("wnd[1]"):
            if self._popup != "lista":
                return []
            achados = [item for item in self.CATALOGO if fnmatch.fnmatch(item[0].lower(), self._padrao.lower())]
            return (["TxtBreveMaterial".ljust(41) + "Idioma  Material", ""]
                    + [texto.ljust(41) + idioma.ljust(8) + material for texto, idioma, material in achados])
        if self._tela != "estoque":
            return []
        cabecalho = ["Nº depósito           850      Horsch do Brasil Prod.",
                     "Material              %-8s %s" % (self._material_ls24, {
                         material: texto for texto, _, material in self.CATALOGO}.get(self._material_ls24, "")),
                     "Centro                8500", "",
                     "Estoques para o material",
                     "Tp. PosDepósit  QE EE BE BS      Estoque total Estoque disponível UMB Data EM",
                     "Dep. Lote       NL IA EA SA      Estoq.a armaz.  Estoq.a retirar Nºcertific"]
        quantidades = self.ESTOQUES.get(self._material_ls24)
        if not quantidades:
            return cabecalho + ["", " Lista não contém dados"]
        linhas = []
        for numero, quantidade in enumerate(quantidades, 1):
            linhas.append(("001 01-0%d-01" % numero).ljust(33) + quantidade.rjust(13) + quantidade.rjust(19) + " PEÇ 12.10.2026")
            linhas.append("8500".ljust(33) + "0,000".rjust(13) + "0,000".rjust(19))
        return cabecalho + linhas

    def selecao_multipla(self, botao, valores):
        self._lote = list(valores)

    def status(self):
        if self._tela == "ls24" and "erro" in self._material_ls24.lower():
            return "E", "Material %s não existe no depósito 850 (simulado)" % self._material_ls24
        if not self._com_pedido():
            return "S", "Nenhum documento de compras selecionado (simulado)"
        return "", ""

    def _com_pedido(self):
        return [material for material in (self._lote or [self._material])
                if "erro" not in material.lower() and material not in self.SEM_PEDIDO]

    def grade(self, base="wnd[0]/usr"):
        if self._tela == "lx02":
            time.sleep(0.4)
            return GradeLX02Simulada(self.LX02, self.CATALOGO, self._filtro_lx02, self._lote)
        time.sleep(0.2 + 0.05 * len(self._lote))
        return GradeSimulada(self._com_pedido()) if self._com_pedido() else None

    def tecla(self, janela, tecla):
        time.sleep(0.05)
        if janela == "wnd[0]" and tecla == 0 and self._okcd:
            self._tela = "ls24" if self._okcd.lower().endswith("ls24") else (
                "lx02_selecao" if self._okcd.lower().endswith("lx02") else (
                    "mm03" if self._okcd.lower().endswith("mm03") else ""))
            self._okcd, self._material_ls24, self._filtro_lx02 = "", "", None
        elif janela == "wnd[0]" and tecla == 0 and self._tela == "ls24" and "erro" not in self._material_ls24.lower():
            self._tela = "estoque"
        elif janela == "wnd[0]" and tecla == 4 and self._tela == "ls24":
            self._popup = "restricao"
        elif janela in ("wnd[1]", "wnd[2]") and tecla == 12:
            self._popup = None

    def clicar(self, id_, ignorar_erro=False):
        if id_ == "wnd[1]/tbar[0]/btn[0]" and self._popup == "restricao":
            time.sleep(0.3)
            achou = any(fnmatch.fnmatch(item[0].lower(), self._padrao.lower()) for item in self.CATALOGO)
            self._popup = "lista" if achou else "restricao"
        elif id_ == "wnd[1]/tbar[0]/btn[12]":
            self._popup = None
        elif id_ == "wnd[0]/tbar[1]/btn[8]" and self._tela == "lx02_selecao":
            self._tela = "lx02"
        elif id_ == "wnd[0]/tbar[1]/btn[38]" and self._tela == "lx02":
            self._popup = "filtro"
        elif id_.endswith("btn600_BUTTON") and self._popup == "filtro":
            self._popup = "valores"
        elif id_ == "wnd[2]/tbar[0]/btn[0]" and self._popup == "valores":
            self._filtro_lx02, self._popup = self._padrao_lx02, None

    def botao(self, id_, botao):
        time.sleep(0.3)

    def maximizar(self, janela):
        pass

    def conferir_status(self):
        if "erro" in self._material.lower():
            raise ErroSap("Material %s não existe (simulado)" % self._material)

    def nova_janela(self, transacao):
        time.sleep(0.4)
        return SessaoSimulada()

    def fechar(self):
        time.sleep(0.2)
