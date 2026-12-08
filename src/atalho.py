"""Atalhos do Horsch Terminal, com o ícone da HORSCH, na Área de Trabalho e no Menu Iniciar.

Os atalhos são criados pelo PowerShell (objeto WScript.Shell do próprio Windows) e
apontam para o horsch-terminal.cmd desta pasta. Os caminhos vão por variáveis de
ambiente, nunca montados dentro do comando, para nomes com espaço ou acento.
"""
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
    icone = os.path.join(raiz, ICONE)
    for arquivo in (alvo, icone):
        if not os.path.isfile(arquivo):
            raise ErroAtalho("arquivo não encontrado: %s" % arquivo)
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
