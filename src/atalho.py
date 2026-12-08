"""Atalhos do Horsch Terminal, com o ícone da HORSCH, na Área de Trabalho e no Menu Iniciar.

Os atalhos são criados pelo PowerShell (objeto WScript.Shell do próprio Windows) e
apontam para o horsch-terminal.cmd desta pasta. Os caminhos vão por variáveis de
ambiente, nunca montados dentro do comando, para nomes com espaço ou acento.
"""
import base64
import os
import subprocess
import sys

NOME = "Horsch Terminal"
ICONE = os.path.join("assets", "horsch-terminal.ico")

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
foreach ($pasta in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
    if (-not $pasta) { continue }
    $caminho = Join-Path $pasta ($env:HT_NOME + '.lnk')
    $atalho = $shell.CreateShortcut($caminho)
    $atalho.TargetPath = $env:HT_ALVO
    $atalho.WorkingDirectory = $env:HT_PASTA
    $atalho.IconLocation = $env:HT_ICONE + ',0'
    $atalho.Description = 'Macros do SAP no terminal'
    $atalho.Save()
    Write-Output $caminho
}
"""


class ErroAtalho(Exception):
    pass


def criar(raiz):
    """Cria (ou atualiza) os atalhos. Devolve os caminhos dos .lnk criados."""
    if sys.platform != "win32":
        raise ErroAtalho("os atalhos só podem ser criados no Windows")
    alvo = os.path.join(raiz, "horsch-terminal.cmd")
    if not os.path.isfile(alvo):
        raise ErroAtalho("arquivo não encontrado: %s" % alvo)
    icone = garantir_icone(raiz)
    ambiente = dict(os.environ, HT_NOME=NOME, HT_ALVO=alvo, HT_PASTA=raiz, HT_ICONE=icone)
    try:
        resultado = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _SCRIPT],
            env=ambiente, capture_output=True, text=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise ErroAtalho("não foi possível rodar o PowerShell (%s)" % erro)
    if resultado.returncode != 0:
        detalhe = (resultado.stderr or resultado.stdout).strip().splitlines()
        raise ErroAtalho("o PowerShell não conseguiu criar o atalho (%s)" % (detalhe[0] if detalhe else "sem detalhes"))
    return [linha.strip() for linha in resultado.stdout.splitlines() if linha.strip()]


def caminho_do_icone(raiz):
    """O ícone da janela: recria o arquivo se faltar e, se nem isso der, segue sem ícone."""
    try:
        return garantir_icone(raiz)
    except ErroAtalho:
        return None


def garantir_icone(raiz):
    """Caminho do ícone, recriando o arquivo se ele não existir (uma versão antiga do
    /atualizar só copiava src e macros, e o assets/ não chegava)."""
    icone = os.path.join(raiz, ICONE)
    if not os.path.isfile(icone):
        try:
            os.makedirs(os.path.dirname(icone), exist_ok=True)
            with open(icone, "wb") as arquivo:
                arquivo.write(base64.b64decode(ICONE_EMBUTIDO))
        except OSError as erro:
            raise ErroAtalho("não foi possível gravar o ícone em %s (%s)" % (icone, erro))
    return icone


# O mesmo conteúdo de assets/horsch-terminal.ico.
ICONE_EMBUTIDO = (
    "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"
    "QJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgA"
    "QJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQJgAQNh5egF79/P3O/r85/U++vxV9u9/"
    "mQAgTAAgTAAgTAAgTAAgTAAgTAAgzHcAi7ynXmP/ZpkAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwA"
    "IEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIMy9AB84t36N/ftuJgAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAIEwAI"
    "EwAIEwAIEwAIEwAIcx7Al5v+n559MwFAmABAmABAmABAmABAmABAmABAWP47AO/Zt825/2tMABAmABAmABAmABAmABAmABAm"
    "ABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABAmABC2+3sBps/93/q59fZv30wAECYAECYA"
    "ECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAECYAELb5ewGcW7/G/rWZ"
    "ACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACDs+Ljc"
    "XtOLAGaYACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBM"
    "ACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBM"
    "ACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACBMACDsDVgiKQnq4iv0AAAAAElFTkSuQmCC"
)
