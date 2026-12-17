"""O terminal do app: lê comandos, recebe a lista e acompanha a execução."""
import glob
import importlib.util
import os
import platform
import re
import struct
import time

from . import ajuda, atalho, atualizador, cofre, credenciais, erros, historico, logo, planilha, preferencias, registro, sap
from .execucao import Execucao
from .tela import APAGADO, BOM, DESTAQUE, FRACO, FUNDO_DA_SELECAO, RUIM, SELO, TITULO, Teclado, Tela


class Comando:
    def __init__(self, nome, descricao, macro=None, resumo=None, exemplo="", usos=(), saidas=()):
        self.nome, self.descricao, self.macro = nome, descricao, macro
        self.resumo = resumo or descricao  # texto curto do menu e do /ajuda; a página do comando mostra a descrição
        # /ajuda: exemplo na lista de comandos; usos [(exemplo, nota)] e saídas [(nome, texto)] na página dele.
        self.exemplo, self.usos, self.saidas = exemplo, tuple(usos), tuple(saidas)

    @classmethod
    def da_macro(cls, macro):
        return cls(macro.COMANDO, macro.DESCRICAO, macro, getattr(macro, "RESUMO", None),
                   getattr(macro, "EXEMPLO", ""), getattr(macro, "USOS", ()), getattr(macro, "SAIDAS", ()))

    @property
    def grupo(self):
        """Grupo no menu: macros mexem no SAP; o resto é do próprio app."""
        return "SAP" if self.macro else "APP"


GRUPOS = ("SAP", "APP")  # ordem dos grupos no menu


# Macros substituídas por outras. O /atualizar nunca apaga arquivos, então elas podem
# continuar na pasta de quem atualizou: são ignoradas para não duplicar o comando.
MACROS_ANTIGAS = {"pdfs_md04"}  # virou pdfs_mm03


def carregar_macros(pasta):
    """Cada arquivo .py em macros/ é uma macro (veja macros/pdfs_mm03.py)."""
    macros = []
    for caminho in sorted(glob.glob(os.path.join(pasta, "*.py"))):
        nome = os.path.splitext(os.path.basename(caminho))[0]
        if nome.startswith("_") or nome in MACROS_ANTIGAS:
            continue
        especificacao = importlib.util.spec_from_file_location("macros_" + nome, caminho)
        modulo = importlib.util.module_from_spec(especificacao)
        especificacao.loader.exec_module(modulo)
        macros.append(modulo)
    return macros


class App(Execucao):
    def __init__(self, versao, raiz):
        self.versao = versao
        self.bits = struct.calcsize("P") * 8  # só para o /diagnostico
        self.versao_numero, self.raiz = versao, raiz
        self.tela = Tela(icone=atalho.caminho_do_icone(raiz))
        self.comandos = [Comando.da_macro(m) for m in carregar_macros(os.path.join(raiz, "macros"))]
        self.comandos += [
            Comando("login", "Abre o SAP e faz login com as credenciais salvas",
                    resumo="Abre o SAP e faz login", exemplo="/login --senha",
                    usos=(("/login", "usa o sap.ini e a senha guardada no Windows"),
                          ("/login --senha", "guarda a senha no Gerenciador de Credenciais"),
                          ("/login --esquecer", "apaga a senha guardada")),
                    saidas=(("Senha", "nunca aparece na tela, no histórico ou no log"),)),
            Comando("atualizar", "Instala a versão mais nova do GitHub",
                    resumo="Instala a versão mais nova", exemplo="/atualizar --dev",
                    usos=(("/atualizar", "a versão publicada, se for mais nova"),
                          ("/atualizar --dev", "a versão em teste"),
                          ("/atualizar --main", "volta para a versão publicada")),
                    saidas=(("Backup", "os arquivos antigos ficam em .horsch-terminal\\backup"),)),
            Comando("diagnostico", "Testa a conexão com o SAP passo a passo", resumo="Testa a conexão com o SAP"),
            Comando("log", "Abre o registro do app (para mandar quando algo der errado)",
                    resumo="Abre o registro do app"),
            Comando("atalho", "Cria o atalho com o ícone da HORSCH na Área de Trabalho e no Menu Iniciar",
                    resumo="Atalho com o ícone na Área de Trabalho"),
            Comando("customizar", "Muda o estilo da logo", resumo="Estilo da logo", exemplo="/customizar hollow",
                    usos=(("/customizar fill", "retângulo vermelho preenchido, letras brancas"),
                          ("/customizar hollow", "só o contorno das letras em vermelho"))),
            Comando("ajuda", "Mostra os comandos, ou os exemplos de um deles", resumo="Comandos e exemplos",
                    exemplo="/ajuda precos",
                    usos=(("/ajuda", "todos os comandos"), ("/ajuda precos", "como usar e o que sai do /precos"))),
            Comando("limpar", "Limpa a tela"),
            Comando("sair", "Fecha o app", exemplo="Ctrl+C"),
        ]
        self.coluna = max(len(c.nome) for c in self.comandos)

        self.estilo_do_logo = preferencias.ler_estilo_do_logo()
        self.sair = False
        # Depois do /atualizar: o main.py fecha este app e abre a versão nova na mesma janela.
        self.reiniciar = False
        self.texto = ""
        self.cursor = 0
        self.escolhida = 0      # sugestão destacada
        self.historico = historico.ler()
        self.pos_historico = None  # posição ao navegar com as setas; None = digitando
        self.listas_do_historico = {}  # comando do histórico: a lista exata, com linhas vazias
        self.rascunho = ""         # o que estava digitado antes de navegar
        self.ativa = None       # macro recebendo a lista
        self.itens = []
        self.planilha = None    # (caminho, [(linha, part number)], cabeçalho) quando a lista veio de um .xlsx
        self.ultima_tecla = 0.0
        # Comando de macro com a lista junto acabou de receber Enter: só executa se não
        # vier mais nada logo atrás (numa colagem, o resto da lista chega em seguida).
        self.decidir_execucao = False
        # Pedindo uma senha: (título, função que recebe a senha). A caixa mostra só •••.
        self.pedindo_senha = None
        # Versão mais nova achada no GitHub ao abrir (aparece discreta na linha de dica).
        self.nova_versao = None
        self._aviso_desenhado = None

    # ---- laço principal ----

    def executar(self):
        with Teclado() as teclado:
            self.teclado = teclado
            try:
                self.imprimir_faixa()
                atualizador.procurar_em_segundo_plano(self.versao_numero, self.avisar_nova_versao)
                largura, redesenhar = 0, True
                while not self.sair:
                    teclas = teclado.ler()
                    for indice, tecla in enumerate(teclas):
                        if self.decidir_execucao and indice:
                            self.decidir_execucao = False  # veio mais coisa junto: é uma colagem
                        agora = time.monotonic()
                        desde = agora - self.ultima_tecla
                        self.ultima_tecla = agora
                        redesenhar = True
                        if tecla == "ctrl-c":
                            self.sair = True
                        elif self.pedindo_senha:
                            self.tecla_na_senha(tecla)
                        elif self.ativa:
                            self.tecla_na_lista(tecla, desde)
                        else:
                            self.tecla_no_comando(tecla)
                        if self.sair:
                            break
                    if self.sair:
                        break
                    if self.decidir_execucao:
                        self.executar_se_nao_for_colagem(teclado)
                    if self.nova_versao != self._aviso_desenhado:
                        self._aviso_desenhado, redesenhar = self.nova_versao, True
                    if largura != self.tela.largura:
                        if largura:
                            self.tela.redimensionar()
                        largura, redesenhar = self.tela.largura, True
                    if redesenhar:
                        self.desenhar_entrada()
                        redesenhar = False
                    time.sleep(0.02)
            except KeyboardInterrupt:
                pass
            finally:
                self.tela.sair()

    def avisar_nova_versao(self, versao):
        """Chamado pela procura em segundo plano; a tela é redesenhada pelo laço principal."""
        self.nova_versao = versao

    def imprimir_faixa(self):
        # Em janela estreita demais para o desenho, fica só o texto.
        if logo.largura(self.estilo_do_logo) <= self.tela.largura:
            for linha in logo.montar(self.estilo_do_logo):
                self.tela.imprimir(*linha, cortar=True)
            self.tela.imprimir()
        legenda = [("Horsch Terminal", TITULO), ("  v" + self.versao, FRACO)]
        if sap.SIMULAR:
            legenda.append(("  [simulação]", RUIM))
        self.tela.imprimir(*legenda)
        self.tela.imprimir()

    # Quanto esperar depois do Enter para saber se ele fazia parte de uma colagem.
    ESPERA_DA_COLAGEM = 0.15

    def executar_se_nao_for_colagem(self, teclado):
        """"/precos " + Ctrl+V: o Enter da primeira linha chega antes do resto da lista.
        Se mais teclas chegarem logo em seguida, elas entram na lista e a macro espera
        o Enter com a linha vazia, como em "/precos", Enter, Ctrl+V."""
        self.decidir_execucao = False
        # Pedindo uma senha: (título, função que recebe a senha). A caixa mostra só •••.
        self.pedindo_senha = None
        limite = time.monotonic() + self.ESPERA_DA_COLAGEM
        while time.monotonic() < limite:
            teclas = teclado.ler()
            if teclas:
                for tecla in teclas:
                    agora = time.monotonic()
                    desde, self.ultima_tecla = agora - self.ultima_tecla, agora
                    if tecla == "ctrl-c":
                        self.sair = True
                        return
                    if not self.ativa:
                        self.tecla_no_comando(tecla)
                    else:
                        self.tecla_na_lista(tecla, desde)
                return
            time.sleep(0.01)
        if self.ativa and any(self.itens):
            self.executar_macro()

    # ---- teclado ----

    def definir_texto(self, novo):
        self.texto, self.cursor, self.escolhida = novo, len(novo), 0
        self.pos_historico = None

    def editar_texto(self, tecla):
        """Edição básica da linha. Devolve True se o texto mudou."""
        if tecla == "esquerda":
            self.cursor = max(0, self.cursor - 1)
        elif tecla == "direita":
            self.cursor = min(len(self.texto), self.cursor + 1)
        elif tecla == "home":
            self.cursor = 0
        elif tecla == "end":
            self.cursor = len(self.texto)
        elif tecla == "backspace" and self.cursor > 0:
            self.texto = self.texto[: self.cursor - 1] + self.texto[self.cursor:]
            self.cursor -= 1
            return True
        elif tecla == "delete" and self.cursor < len(self.texto):
            self.texto = self.texto[: self.cursor] + self.texto[self.cursor + 1:]
            return True
        elif len(tecla) == 1:
            self.texto = self.texto[: self.cursor] + tecla + self.texto[self.cursor:]
            self.cursor += 1
            return True
        return False

    def comando_digitado(self):
        """O comando cujo nome já foi digitado por inteiro, seguido de espaço e argumentos."""
        if self.ativa or not self.texto.startswith("/") or not re.search(r"\s", self.texto):
            return None
        nome = self.texto[1:].split(None, 1)[0].lower() if self.texto[1:].strip() else ""
        return next((comando for comando in self.comandos if comando.nome == nome), None)

    def sugestoes(self):
        if self.pos_historico is not None:
            return []  # navegando pelo histórico: as setas continuam no histórico
        if self.ativa or not self.texto.startswith("/") or re.search(r"\s", self.texto):
            return []
        prefixo = self.texto[1:].lower()
        # O nome digitado por inteiro vem primeiro: "/log" + Enter roda o /log, não o /login.
        # Depois, na ordem dos grupos do menu (SAP, depois APP), para as setas seguirem a tela.
        return sorted((c for c in self.comandos if c.nome.startswith(prefixo)),
                      key=lambda c: (c.nome != prefixo, GRUPOS.index(c.grupo)))

    def tecla_no_comando(self, tecla):
        sugestoes = self.sugestoes()
        escolha = sugestoes[min(self.escolhida, len(sugestoes) - 1)] if sugestoes else None
        if tecla == "cima":
            if escolha:
                self.escolhida = (self.escolhida - 1) % len(sugestoes)
            else:
                self.historico_anterior()
        elif tecla == "baixo":
            if escolha:
                self.escolhida = (self.escolhida + 1) % len(sugestoes)
            else:
                self.historico_seguinte()
        elif tecla == "tab":
            if escolha:
                self.definir_texto("/%s " % escolha.nome)
        elif tecla == "esc":
            self.definir_texto("")
        elif tecla == "enter":
            linha = "/" + escolha.nome if escolha else self.texto.strip()
            self.definir_texto("")
            if linha:
                historico.adicionar(self.historico, linha)
                self.executar_comando(linha)
        elif self.editar_texto(tecla):
            self.escolhida = 0
            self.pos_historico = None

    def historico_anterior(self):
        if not self.historico:
            return
        if self.pos_historico is None:
            self.rascunho = self.texto
            self.pos_historico = len(self.historico)
        if self.pos_historico > 0:
            self.pos_historico -= 1
        self.mostrar_no_campo(self.historico[self.pos_historico])

    def historico_seguinte(self):
        if self.pos_historico is None:
            return
        self.pos_historico += 1
        if self.pos_historico >= len(self.historico):
            self.pos_historico = None
            self.mostrar_no_campo(self.rascunho)
        else:
            self.mostrar_no_campo(self.historico[self.pos_historico])

    def mostrar_no_campo(self, texto):
        self.texto, self.cursor, self.escolhida = texto, len(texto), 0

    def tecla_na_lista(self, tecla, desde_anterior):
        if tecla == "esc":
            self.voltar_ao_comando()
            self.tela.imprimir(("  Cancelado.", FRACO))
            self.tela.imprimir()
        elif tecla == "enter":
            linha = self.texto.strip()
            self.definir_texto("")
            colando = desde_anterior < 0.15
            if linha and not any(self.itens) and planilha.eh_planilha(linha):
                if self.carregar_planilha(linha):
                    self.executar_macro()
            elif linha:
                self.adicionar_itens(linha, primeira_coluna=self.por_linha())
            # Linha em branco no meio de uma colagem não dispara a macro; nas macros que
            # trabalham por linha ela vira uma linha vazia, para o resultado ficar alinhado.
            elif colando:
                if self.por_linha() and self.itens:
                    self.itens.append("")
            elif any(self.itens):
                self.executar_macro()
        elif tecla == "tab":
            self.editar_texto(" ")  # colunas coladas do Excel/Sheets vêm separadas por tab
        else:
            self.editar_texto(tecla)

    # ---- comandos ----

    def voltar_ao_comando(self):
        self.ativa, self.itens, self.planilha = None, [], None
        self.definir_texto("")

    def executar_comando(self, linha):
        self.tela.imprimir(("> ", DESTAQUE), linha)
        registro.info("> %s", linha)
        partes = linha.split(None, 1)
        if not partes[0].startswith("/"):
            self.tela.imprimir(("  Os comandos começam com /. Digite /ajuda para ver a lista.", FRACO))
            self.tela.imprimir()
            return

        nome = partes[0][1:].lower()
        comando = next((c for c in self.comandos if c.nome == nome), None)
        if comando is None:
            self.tela.imprimir(("  Comando desconhecido: " + partes[0], RUIM), (" · /ajuda mostra a lista", FRACO))
            self.tela.imprimir()
        elif comando.macro:
            self.ativa = comando.macro
            if len(partes) > 1 and planilha.eh_planilha(partes[1]):
                if self.carregar_planilha(partes[1]):
                    self.executar_macro()
                else:
                    self.voltar_ao_comando()
                return
            if linha in self.listas_do_historico:  # ↑ + Enter: a mesma lista de antes
                self.itens = list(self.listas_do_historico[linha])
            elif len(partes) > 1:
                self.adicionar_itens(partes[1])
            # Não executa já: o laço confere antes se não é o começo de uma colagem.
            self.decidir_execucao = bool(self.itens)
        elif nome == "ajuda":
            self.mostrar_ajuda(partes[1] if len(partes) > 1 else "")
        elif nome == "login":
            self.fazer_login(partes[1] if len(partes) > 1 else "")
        elif nome == "atalho":
            self.criar_atalho()
        elif nome == "customizar":
            self.customizar(partes[1].strip().lower() if len(partes) > 1 else "")
        elif nome == "atualizar":
            self.atualizar(partes[1] if len(partes) > 1 else "")
        elif nome == "log":
            self.abrir_log()
        elif nome == "diagnostico":
            self.diagnosticar()
        elif nome == "limpar":
            self.tela.limpar()
            self.imprimir_faixa()
        elif nome == "sair":
            self.sair = True

    def mostrar_ajuda(self, sobre=""):
        """/ajuda: todos os comandos. /ajuda precos: a página do /precos."""
        sobre = sobre.strip().lstrip("/").lower()
        if not sobre:
            linhas = ajuda.geral(self.comandos, GRUPOS, self.versao, self.tela.largura)
        else:
            comando = next((c for c in self.comandos if c.nome == sobre), None)
            if comando is None:
                self.tela.imprimir(("  Comando desconhecido: /" + sobre, RUIM), (" · /ajuda mostra a lista", FRACO))
                self.tela.imprimir()
                return
            linhas = ajuda.pagina(comando, self.tela.largura)
        for linha in linhas:
            self.tela.imprimir(*linha, cortar=True)
        self.tela.imprimir()

    def abrir_log(self):
        if not os.path.isfile(registro.ARQUIVO):
            self.tela.imprimir(("  Ainda não há registro: %s" % registro.ARQUIVO, FRACO))
        else:
            try:
                os.startfile(registro.ARQUIVO)  # abre no Bloco de Notas
                self.tela.imprimir(("  √ ", BOM), "Registro aberto", ("  " + registro.ARQUIVO, FRACO))
            except (AttributeError, OSError):  # fora do Windows, ou sem programa para .txt
                self.tela.imprimir(("  Registro: ", FRACO), registro.ARQUIVO)
        self.tela.imprimir()

    def diagnosticar(self):
        self.tela.imprimir(("  App v%s (%d bits) · Python %s · %s" % (self.versao, self.bits, platform.python_version(), platform.platform()), FRACO))
        self.mostrar_andamento("Testando a conexão com o SAP...", cancelavel=False)
        for passo, resultado, ok in sap.diagnosticar():
            registro.info("diagnóstico · %s · %s · %s", passo, "ok" if ok else "FALHOU", resultado)
            self.tela.imprimir(("  √ " if ok else "  × ", BOM if ok else RUIM), passo, ("  " + resultado, FRACO))
        self.tela.imprimir()

    def customizar(self, estilo):
        """/customizar fill ou /customizar hollow"""
        if estilo not in logo.ESTILOS:
            self.tela.imprimir(("  Estilo atual da logo: ", FRACO), self.estilo_do_logo)
            self.tela.imprimir(("  /customizar fill  ", DESTAQUE), "  retângulo vermelho preenchido, letras brancas")
            self.tela.imprimir(("  /customizar hollow", DESTAQUE), "  só o contorno das letras em vermelho")
            self.tela.imprimir()
            return
        self.estilo_do_logo = estilo
        gravou = preferencias.salvar_estilo_do_logo(estilo)
        self.tela.limpar()
        self.imprimir_faixa()
        if not gravou:
            self.tela.imprimir(("  Não foi possível salvar a preferência; ela vale só até fechar o app.", FRACO))
            self.tela.imprimir()

    def atualizar(self, argumentos=""):
        """/atualizar: instala a versão da main se for mais nova.
        /atualizar --dev: instala a versão em teste da branch dev, seja qual for o número.
        /atualizar --main: volta para a versão da main, mesmo que ela seja mais antiga."""
        opcoes = argumentos.lower().split()
        ramo = "dev" if "--dev" in opcoes else atualizador.RAMO
        forcar = "--dev" in opcoes or "--main" in opcoes
        nome = "da branch %s" % ramo if forcar else "mais nova"
        self.mostrar_andamento("Procurando a versão %s no GitHub..." % nome, cancelavel=False)
        try:
            publicada = atualizador.versao_publicada(ramo)
            if not forcar and not atualizador.mais_nova(publicada, self.versao_numero):
                self.tela.imprimir(("  √ ", BOM), "Você já está na versão mais nova", ("  v" + self.versao_numero, FRACO))
                self.tela.imprimir()
                return
            self.mostrar_andamento("Baixando a v%s (%s)..." % (publicada, ramo), cancelavel=False)
            trocados, lancador_mudou = atualizador.instalar(self.raiz, self.versao_numero, ramo)
        except atualizador.ErroAtualizacao as erro:
            registro.erro("/atualizar", erro)
            self.mostrar_problema(erros.explicar(erro, "Não foi possível atualizar"))
            return
        if not trocados:
            self.tela.imprimir(("  √ ", BOM), "Você já está com a versão %s" % nome, ("  v" + self.versao_numero, FRACO))
            self.tela.imprimir()
            return
        self.nova_versao = None  # já baixada: o aviso sai da linha de dica
        registro.info("atualizado da v%s para a v%s (%s, %d arquivos)", self.versao_numero, publicada, ramo, len(trocados))
        self.tela.imprimir(("  √ ", BOM), "Atualizado da v%s para a v%s" % (self.versao_numero, publicada),
                           ("  branch %s · %d arquivos" % (ramo, len(trocados)), FRACO))
        if lancador_mudou:
            self.tela.imprimir(("  O atalho horsch-terminal.cmd também mudou e não pode ser trocado com o app aberto:", FRACO))
            self.tela.imprimir(("  baixe o zip completo do GitHub para atualizá-lo.", FRACO))
        self.tela.imprimir(("  Reiniciando na versão nova...", TITULO))
        self.tela.imprimir()
        self.reiniciar = self.sair = True

    def criar_atalho(self):
        self.mostrar_andamento("Criando os atalhos...", cancelavel=False)
        try:
            criados = atalho.criar(self.raiz)
        except atalho.ErroAtalho as erro:
            registro.erro("/atalho", erro)
            self.tela.imprimir(("  × %s" % erro, RUIM))
            self.tela.imprimir()
            return
        for caminho in criados:
            self.tela.imprimir(("  √ ", BOM), caminho)
        self.tela.imprimir(("  Abra pelo atalho para ver o ícone na barra de tarefas. Dá para fixar clicando com o botão direito.", FRACO))
        self.tela.imprimir()

    # ---- login e senha ----

    def fazer_login(self, argumentos=""):
        """/login: entra no SAP com a senha guardada no Windows (ou pede a senha na hora).
        /login --senha: guarda a senha no Gerenciador de Credenciais do Windows.
        /login --esquecer: apaga a senha guardada."""
        opcoes = argumentos.lower().split()
        try:
            dados = credenciais.ler()
        except credenciais.ErroCredenciais as erro:
            registro.erro("/login: sap.ini", erro)
            problema, _, como_resolver = str(erro).partition("\n")
            self.tela.imprimir(("  × " + problema, RUIM))
            for linha in como_resolver.splitlines():
                self.tela.imprimir(("  " + linha, FRACO))
            self.tela.imprimir()
            return
        usuario = dados["usuario"]

        if "--esquecer" in opcoes:
            try:
                apagada = cofre.esquecer(usuario)
            except cofre.ErroCofre as erro:
                registro.erro("/login --esquecer", erro)
                self.tela.imprimir(("  × %s" % erro, RUIM))
            else:
                if apagada:
                    self.tela.imprimir(("  √ ", BOM), "Senha de %s apagada do Gerenciador de Credenciais do Windows" % usuario)
                else:
                    self.tela.imprimir(("  Não havia senha guardada para %s." % usuario, FRACO))
            self.tela.imprimir()
            return

        if "--senha" in opcoes:
            self.pedir_senha("Senha do SAP de %s, para guardar no Windows" % usuario,
                             lambda senha: self.guardar_senha(dados, senha))
            return

        try:
            guardada = cofre.ler(usuario)
        except cofre.ErroCofre as erro:
            registro.erro("/login: ler a senha guardada", erro)
            self.tela.imprimir(("  × %s" % erro, RUIM))
            guardada = ""
        if guardada:
            self.entrar(dados, guardada, "guardada")
        elif dados["senha"]:
            self.entrar(dados, dados["senha"], "arquivo")
        else:
            self.pedir_senha("Senha do SAP de %s (só para este login; /login --senha guarda)" % usuario,
                             lambda senha: self.entrar(dados, senha, "digitada"))

    def guardar_senha(self, dados, senha):
        try:
            cofre.guardar(dados["usuario"], senha)
        except cofre.ErroCofre as erro:
            registro.erro("/login --senha", erro)
            self.tela.imprimir(("  × %s" % erro, RUIM))
            self.tela.imprimir()
            return
        self.tela.imprimir(("  √ ", BOM), "Senha de %s guardada no Gerenciador de Credenciais do Windows" % dados["usuario"])
        self.tela.imprimir(("  Só a sua conta do Windows, neste computador, consegue ler. /login entra · /login --esquecer apaga", FRACO))
        if dados["senha"]:
            self.tela.imprimir(("  Apague a linha \"senha\" do sap.ini: ela não é mais usada e fica em texto puro.", TITULO))
            self.tela.imprimir(("  " + credenciais.ARQUIVO, FRACO))
        self.tela.imprimir()

    def entrar(self, dados, senha, origem):
        """origem: "guardada" (Windows), "arquivo" (sap.ini) ou "digitada" (só desta vez)."""
        def avisar(texto):
            self.mostrar_andamento(texto, cancelavel=False)

        avisar("Conectando ao SAP...")
        try:
            resultado = sap.fazer_login(dict(dados, senha=senha), avisar)
            registro.info("login ok (senha %s)", origem)
            self.tela.imprimir(("  √ ", BOM), resultado)
        except Exception as erro:
            registro.erro("/login", erro)
            problema = erros.explicar(erro, "Não foi possível entrar no SAP")
            if origem == "guardada" and erros.MANDAR_LOG in problema.passos:
                problema.passos.insert(0, "Se a senha do SAP mudou, guarde a nova com `/login --senha`")
            self.mostrar_problema(problema)
            return
        if origem == "arquivo":
            self.tela.imprimir(("  A senha está em texto puro no sap.ini. Guarde no Windows com /login --senha", FRACO),
                               (" e apague a linha do arquivo.", FRACO))
        self.tela.imprimir()

    def pedir_senha(self, titulo, depois):
        self.definir_texto("")
        self.pedindo_senha = (titulo, depois)

    def tecla_na_senha(self, tecla):
        if tecla == "esc":
            self.pedindo_senha = None
            self.definir_texto("")
            self.tela.imprimir(("  Cancelado.", FRACO))
            self.tela.imprimir()
        elif tecla == "enter":
            senha, (_, depois) = self.texto, self.pedindo_senha
            self.pedindo_senha = None
            self.definir_texto("")
            if senha:
                depois(senha)
            else:
                self.tela.imprimir(("  Senha vazia; cancelado.", FRACO))
                self.tela.imprimir()
        elif tecla != "tab":
            self.editar_texto(tecla)

    # ---- tela ----

    def desenhar_entrada(self):
        if self.pedindo_senha:
            return self.desenhar_senha()
        linhas = []
        na_lista = self.ativa is not None
        if na_lista:
            quantidade = len({item for item in self.itens if item})
            linhas.append([("  " + self.ativa.TITULO, TITULO), (" · %d %s na lista" % (quantidade, self.ativa.ROTULO), FRACO)])

        # caixa de entrada: mostra o trecho do texto em volta do cursor
        borda = DESTAQUE if na_lista else FRACO
        interno = self.tela.largura - 4
        espaco = interno - 2
        inicio = max(0, self.cursor - espaco + 1)
        visivel = self.texto[inicio: inicio + espaco]
        linha_da_entrada = len(linhas) + 1
        linhas.append([("┌" + "─" * (interno + 2) + "┐", borda)])
        linhas.append([("│ ", borda), ("+ " if na_lista else "> ", DESTAQUE), visivel.ljust(espaco), (" │", borda)])
        linhas.append([("└" + "─" * (interno + 2) + "┘", borda)])

        sugestoes = self.sugestoes()
        if na_lista:
            dica = "  Cole ou digite os %s (ou o caminho de um .xlsx) e tecle Enter · Esc cancela" % self.ativa.ROTULO
            if self.itens:
                dica = "  Enter com a linha vazia executa · Esc cancela"
            linhas.append([(dica, FRACO)])
        elif not sugestoes:
            atual = self.comando_digitado()
            if atual:  # já com argumentos: continua mostrando para que serve o comando
                linhas.append([("  /" + atual.nome.ljust(self.coluna), DESTAQUE), "  " + atual.descricao])
            else:
                dica = [("  / para comandos · Ctrl+C para sair", FRACO)]
                if self.nova_versao:
                    dica = self.dica_com_selo(dica)
                linhas.append(dica)
        if sugestoes:
            linhas += self.menu_de_comandos(sugestoes)

        self.tela.desenhar(linhas, (linha_da_entrada, 4 + self.cursor - inicio))

    def menu_de_comandos(self, sugestoes):
        """Comandos agrupados (SAP, APP), com uma barra no escolhido e os atalhos embaixo."""
        linhas, grupo = [], None
        escolhida = min(self.escolhida, len(sugestoes) - 1)
        for indice, comando in enumerate(sugestoes):
            if comando.grupo != grupo:
                grupo = comando.grupo
                linhas.append([("  " + grupo, APAGADO)])
            nome = ("/" + comando.nome).ljust(self.coluna + 1)
            if indice == escolhida:
                linha = [("  ▌ ", DESTAQUE + ";" + FUNDO_DA_SELECAO), (nome, BOM + ";" + FUNDO_DA_SELECAO),
                         ("   " + comando.resumo, FUNDO_DA_SELECAO)]
                usado = sum(len(texto) for texto, _ in linha)
                linha.append((" " * max(0, self.tela.largura - usado), FUNDO_DA_SELECAO))  # barra até a borda
            else:
                linha = [("    " + nome, None), ("   " + comando.resumo, FRACO)]
            linhas.append(linha)
        linhas.append([])
        linhas.append([("  ↑↓ escolhe · Tab completa · Enter executa · Esc fecha", APAGADO)])
        return linhas

    def dica_com_selo(self, dica):
        """Versão nova: selo vermelho alinhado à direita da dica, com o /atualizar ao
        lado. Em janela estreita, o selo vem logo depois da dica."""
        selo = [(" ↑ v%s " % self.nova_versao, SELO), ("  /atualizar", FRACO)]
        usado = sum(len(texto) for texto, _ in dica + selo)
        folga = self.tela.largura - usado - 2  # 2 colunas de margem, como a caixa
        return dica + [" " * max(3, folga)] + selo

    def desenhar_senha(self):
        """Caixa da senha: só bolinhas, nada do texto digitado vai para a tela."""
        interno = self.tela.largura - 4
        espaco = interno - 2
        inicio = max(0, self.cursor - espaco + 1)
        visivel = ("•" * len(self.texto))[inicio: inicio + espaco]
        linhas = [[("  " + self.pedindo_senha[0], TITULO)],
                  [("┌" + "─" * (interno + 2) + "┐", DESTAQUE)],
                  [("│ ", DESTAQUE), ("* ", DESTAQUE), visivel.ljust(espaco), (" │", DESTAQUE)],
                  [("└" + "─" * (interno + 2) + "┘", DESTAQUE)],
                  [("  Enter confirma · Esc cancela · a senha não aparece na tela nem no histórico", FRACO)]]
        self.tela.desenhar(linhas, (2, 4 + self.cursor - inicio))
