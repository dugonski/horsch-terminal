"""Tela e teclado do terminal.

O histórico rola normalmente; a área viva no fim (caixa de entrada, sugestões,
progresso) é redesenhada. Uma linha é uma lista de trechos (texto, cor).
"""
import os
import shutil
import sys

# Paleta da HORSCH: vermelho, branco e cinza.
VERMELHO_HORSCH = "195;23;39"      # o vermelho da logo, usado como fundo
DESTAQUE = "38;2;232;52;68"        # o mesmo vermelho, mais claro para ler sobre fundo escuro
FRACO = "38;2;140;140;140"         # cinza
BOM = "1;38;2;255;255;255"         # branco forte
RUIM = DESTAQUE
TITULO = "1;38;2;255;255;255"
NORMAL = "38;2;204;204;204"        # texto comum das tabelas
VERDE = "38;2;87;196;120"           # barra e contagem do que deu certo
FAIXA = "1;38;2;140;140;140;48;2;34;34;34"  # cabeçalho das tabelas: cinza sobre faixa escura
SELO_OK = "38;2;220;220;220;48;2;24;52;34"    # selo de busca que achou algo
SELO_FALHA = "38;2;255;210;214;48;2;70;18;24"  # selo de busca sem resultado
APAGADO = "38;2;95;95;95"         # cinza escuro: títulos de grupo e atalhos do menu
FUNDO_DA_SELECAO = "48;2;58;20;26"  # vermelho bem escuro: item escolhido no menu
SELO = "1;38;2;255;255;255;48;2;" + VERMELHO_HORSCH  # branco forte sobre o vermelho da logo


def _montar(partes, limite=0):
    """Texto com cores. Com limite, corta para a linha nunca quebrar sozinha."""
    saida, usado = [], 0
    for parte in partes:
        texto, cor = (parte, None) if isinstance(parte, str) else parte
        if limite and usado + len(texto) > limite:
            texto = texto[: limite - usado]
        if not texto:
            continue
        saida.append("\x1b[%sm%s\x1b[0m" % (cor, texto) if cor else texto)
        usado += len(texto)
    return "".join(saida)


class Tela:
    MAXIMO_DE_LINHAS = 2000  # quanto do histórico é guardado para refazer a tela

    def __init__(self, icone=None):
        self._linha_do_cursor = 0  # posição do cursor dentro da área viva
        self._historico = []       # o que já foi impresso, para refazer a tela ao redimensionar
        if os.name == "nt":
            self._ligar_cores_no_windows()
            if icone:
                self._trocar_icone_da_janela(icone)
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def _ligar_cores_no_windows():
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        saida = kernel32.GetStdHandle(-11)
        modo = ctypes.c_ulong()
        if kernel32.GetConsoleMode(saida, ctypes.byref(modo)):
            kernel32.SetConsoleMode(saida, modo.value | 0x0004)  # sequências de cor e cursor
        kernel32.SetConsoleTitleW("Horsch Terminal")

    @staticmethod
    def _trocar_icone_da_janela(icone):
        """Ícone da HORSCH na barra de tarefas e no canto da janela do console. No
        Windows Terminal não tem efeito (lá o ícone vem do atalho ou do perfil)."""
        import ctypes

        try:
            kernel32, user32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
            kernel32.GetConsoleWindow.restype = ctypes.c_void_p
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
            janela = kernel32.GetConsoleWindow()
            if not janela:
                return
            for tipo, tamanho in ((0, 16), (1, 32)):  # ICON_SMALL, ICON_BIG
                imagem = user32.LoadImageW(None, icone, 1, tamanho, tamanho, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
                if imagem:
                    user32.SendMessageW(janela, 0x80, tipo, imagem)  # WM_SETICON
        except (OSError, AttributeError):
            pass  # sem ícone, o app funciona igual

    @property
    def largura(self):
        # Uma coluna a menos para o console nunca quebrar a linha sozinho.
        return max(24, shutil.get_terminal_size((80, 24)).columns) - 1

    def _voltar_ao_topo(self):
        subir = "\x1b[%dA" % self._linha_do_cursor if self._linha_do_cursor else ""
        self._linha_do_cursor = 0
        return subir + "\r"

    def imprimir(self, *partes, cortar=False):
        """Escreve uma linha no histórico, acima da área viva. Com cortar=True a linha
        é cortada na largura da janela em vez de continuar na linha de baixo (desenhos)."""
        self._historico.append((partes, cortar))
        del self._historico[:-self.MAXIMO_DE_LINHAS]
        limite = self.largura if cortar else 0
        sys.stdout.write("\x1b[?25l" + self._voltar_ao_topo() + "\x1b[J" + _montar(partes, limite) + "\n")
        sys.stdout.flush()

    def redimensionar(self):
        """Refaz a tela inteira depois que a janela mudou de largura. O terminal
        rearranja sozinho as linhas já escritas, então a posição da área viva deixa
        de ser confiável; o jeito seguro é limpar e escrever o histórico de novo."""
        limite = self.largura
        saida = ["\x1b[?25l\x1b[2J\x1b[3J\x1b[H"]
        for partes, cortar in self._historico:
            saida.append(_montar(partes, limite if cortar else 0) + "\n")
        self._linha_do_cursor = 0
        sys.stdout.write("".join(saida))
        sys.stdout.flush()

    def desenhar(self, linhas, cursor=None):
        """Redesenha a área viva. cursor = (linha, coluna); sem ele, o cursor fica escondido."""
        limite = self.largura
        saida = ["\x1b[?25l", self._voltar_ao_topo()]
        for indice, linha in enumerate(linhas):
            if indice:
                saida.append("\n")
            saida.append("\x1b[2K" + _montar(linha, limite))
        saida.append("\x1b[J")
        posicao = max(0, len(linhas) - 1)
        if cursor:
            linha, coluna = cursor
            if posicao > linha:
                saida.append("\x1b[%dA" % (posicao - linha))
            saida.append("\x1b[%dG\x1b[?25h" % (min(coluna, limite) + 1))
            posicao = linha
        else:
            saida.append("\r")
        self._linha_do_cursor = posicao
        sys.stdout.write("".join(saida))
        sys.stdout.flush()

    def limpar(self):
        sys.stdout.write("\x1b[2J\x1b[3J\x1b[H")
        self._linha_do_cursor = 0
        self._historico = []

    def sair(self):
        """Apaga a área viva e devolve o cursor, para o app sair limpo."""
        sys.stdout.write(self._voltar_ao_topo() + "\x1b[J\x1b[?25h\x1b[0m")
        sys.stdout.flush()


class Teclado:
    """Lê as teclas pendentes sem travar. Cada tecla é um nome ("enter", "esc",
    "cima"...) ou o próprio caractere digitado."""

    _ESPECIAIS_WINDOWS = {"H": "cima", "P": "baixo", "K": "esquerda", "M": "direita",
                          "G": "home", "O": "end", "S": "delete"}
    _CONTROLES = {"\r": "enter", "\n": "enter", "\x1b": "esc", "\t": "tab",
                  "\x08": "backspace", "\x7f": "backspace", "\x03": "ctrl-c"}
    _SEQUENCIAS = {"[A": "cima", "[B": "baixo", "[C": "direita", "[D": "esquerda",
                   "[H": "home", "[F": "end", "[1~": "home", "[4~": "end", "[3~": "delete",
                   "OH": "home", "OF": "end"}

    def __init__(self):
        self._anterior = ""  # para tratar \r\n (colado do Excel/Sheets) como uma quebra só

    def _quebra_repetida(self, letra):
        repetida = letra == "\n" and self._anterior == "\r"
        self._anterior = letra
        return repetida

    def __enter__(self):
        if os.name != "nt":
            import termios
            import tty

            self._arquivo = sys.stdin.fileno()
            self._modo_anterior = termios.tcgetattr(self._arquivo)
            tty.setcbreak(self._arquivo)
            # Sem converter \r em \n, um \r\n colado chega como está e conta como uma quebra só.
            modo = termios.tcgetattr(self._arquivo)
            modo[0] &= ~termios.ICRNL
            termios.tcsetattr(self._arquivo, termios.TCSANOW, modo)
        return self

    def __exit__(self, *_):
        if os.name != "nt":
            import termios

            termios.tcsetattr(self._arquivo, termios.TCSADRAIN, self._modo_anterior)

    def ler(self):
        return self._ler_windows() if os.name == "nt" else self._ler_unix()

    def _ler_windows(self):
        import msvcrt

        teclas = []
        while msvcrt.kbhit():
            letra = msvcrt.getwch()
            if self._quebra_repetida(letra):
                continue
            if letra in ("\x00", "\xe0"):  # tecla especial: vem em dois passos
                tecla = self._ESPECIAIS_WINDOWS.get(msvcrt.getwch())
                if tecla:
                    teclas.append(tecla)
            elif letra in self._CONTROLES:
                teclas.append(self._CONTROLES[letra])
            elif letra.isprintable():
                teclas.append(letra)
        return teclas

    def _ler_unix(self):
        import select

        teclas = []
        if not select.select([self._arquivo], [], [], 0)[0]:
            return teclas
        texto = os.read(self._arquivo, 4096).decode("utf-8", "ignore")
        indice = 0
        while indice < len(texto):
            letra = texto[indice]
            indice += 1
            if self._quebra_repetida(letra):
                continue
            if letra == "\x1b":
                for sequencia, tecla in self._SEQUENCIAS.items():
                    if texto.startswith(sequencia, indice):
                        teclas.append(tecla)
                        indice += len(sequencia)
                        break
                else:
                    teclas.append("esc")
            elif letra in self._CONTROLES:
                teclas.append(self._CONTROLES[letra])
            elif letra.isprintable():
                teclas.append(letra)
        return teclas
