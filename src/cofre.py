"""Senha do SAP no Gerenciador de Credenciais do Windows.

O Windows guarda a senha criptografada com a sua conta (a mesma proteção das senhas
salvas de rede): só você, logado neste computador, consegue ler. Ela aparece em
Painel de Controle > Gerenciador de Credenciais > Credenciais do Windows, como
"horsch-terminal/sap/SEU_USUARIO", e pode ser apagada por lá também.

Fora do Windows (só nos testes e no --simular), a senha fica na memória do app.
"""
import ctypes
import sys
from ctypes import POINTER, byref, c_uint32, c_void_p, c_wchar_p

PREFIXO = "horsch-terminal/sap/"
_GENERICA = 1                 # CRED_TYPE_GENERIC
_SO_ESTE_COMPUTADOR = 2       # CRED_PERSIST_LOCAL_MACHINE: não vai para outros computadores
_NAO_ENCONTRADA = 1168        # ERROR_NOT_FOUND
_TAMANHO_MAXIMO = 2560        # bytes aceitos pelo Windows numa credencial genérica

_na_memoria = {}


class ErroCofre(Exception):
    pass


class _FileTime(ctypes.Structure):
    _fields_ = [("baixo", c_uint32), ("alto", c_uint32)]


class _Credencial(ctypes.Structure):
    """CREDENTIALW"""
    _fields_ = [("Flags", c_uint32), ("Type", c_uint32), ("TargetName", c_wchar_p), ("Comment", c_wchar_p),
                ("LastWritten", _FileTime), ("CredentialBlobSize", c_uint32),
                ("CredentialBlob", POINTER(ctypes.c_ubyte)), ("Persist", c_uint32),
                ("AttributeCount", c_uint32), ("Attributes", c_void_p), ("TargetAlias", c_wchar_p),
                ("UserName", c_wchar_p)]


def _no_windows():
    return sys.platform == "win32"


def _api():
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi32.CredWriteW.argtypes = [POINTER(_Credencial), c_uint32]
    advapi32.CredWriteW.restype = ctypes.c_int
    advapi32.CredReadW.argtypes = [c_wchar_p, c_uint32, c_uint32, POINTER(POINTER(_Credencial))]
    advapi32.CredReadW.restype = ctypes.c_int
    advapi32.CredDeleteW.argtypes = [c_wchar_p, c_uint32, c_uint32]
    advapi32.CredDeleteW.restype = ctypes.c_int
    advapi32.CredFree.argtypes = [c_void_p]
    advapi32.CredFree.restype = None
    return advapi32


def _alvo(usuario):
    return PREFIXO + usuario.strip().upper()


def _erro(acao):
    codigo = ctypes.get_last_error()
    return ErroCofre("não foi possível %s a senha no Gerenciador de Credenciais do Windows (%s)" % (
        acao, ctypes.FormatError(codigo).strip() or "erro %d" % codigo))


def guardar(usuario, senha):
    if not senha:
        raise ErroCofre("a senha está vazia")
    if not _no_windows():
        _na_memoria[_alvo(usuario)] = senha
        return
    dados = senha.encode("utf-16-le")
    if len(dados) > _TAMANHO_MAXIMO:
        raise ErroCofre("a senha é longa demais para o Gerenciador de Credenciais")
    buffer = (ctypes.c_ubyte * len(dados)).from_buffer_copy(dados)
    credencial = _Credencial()
    credencial.Type = _GENERICA
    credencial.TargetName = _alvo(usuario)
    credencial.Comment = "Senha do SAP usada pelo /login do Horsch Terminal"
    credencial.CredentialBlobSize = len(dados)
    credencial.CredentialBlob = ctypes.cast(buffer, POINTER(ctypes.c_ubyte))
    credencial.Persist = _SO_ESTE_COMPUTADOR
    credencial.UserName = usuario.strip()
    try:
        if not _api().CredWriteW(byref(credencial), 0):
            raise _erro("guardar")
    finally:
        ctypes.memset(buffer, 0, len(dados))  # não deixa a senha sobrando na memória


def ler(usuario):
    """A senha guardada, ou "" se não houver."""
    if not _no_windows():
        return _na_memoria.get(_alvo(usuario), "")
    api = _api()
    ponteiro = POINTER(_Credencial)()
    if not api.CredReadW(_alvo(usuario), _GENERICA, 0, byref(ponteiro)):
        if ctypes.get_last_error() == _NAO_ENCONTRADA:
            return ""
        raise _erro("ler")
    try:
        credencial = ponteiro.contents
        dados = ctypes.string_at(credencial.CredentialBlob, credencial.CredentialBlobSize)
        return dados.decode("utf-16-le")
    finally:
        api.CredFree(ponteiro)


def esquecer(usuario):
    """Apaga a senha guardada. Devolve False se não havia nenhuma."""
    if not _no_windows():
        return _na_memoria.pop(_alvo(usuario), None) is not None
    if _api().CredDeleteW(_alvo(usuario), _GENERICA, 0):
        return True
    if ctypes.get_last_error() == _NAO_ENCONTRADA:
        return False
    raise _erro("apagar")
