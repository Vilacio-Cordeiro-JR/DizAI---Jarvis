"""COFRE — guarda senhas e tokens presos a este usuário do Windows (DPAPI). O que está no arquivo não abre em outro PC nem em
outra conta, então a cópia do OneDrive não entrega nada."""
import base64
import ctypes
import sys
from ctypes import wintypes

SEM_JANELA = 0x1


class _Dados(ctypes.Structure):
    _fields_ = [("tamanho", wintypes.DWORD), ("inicio", ctypes.POINTER(ctypes.c_char))]


def _chamar(nome, dados):
    if sys.platform != "win32":
        raise OSError("as senhas só podem ser guardadas no Windows")
    guardado = ctypes.create_string_buffer(dados, len(dados))
    entrada, saida = _Dados(len(dados), ctypes.cast(guardado, ctypes.POINTER(ctypes.c_char))), _Dados()
    if not getattr(ctypes.windll.crypt32, nome)(ctypes.byref(entrada), None, None, None, None, SEM_JANELA, ctypes.byref(saida)):
        raise OSError("o Windows não abriu a senha guardada (ela foi salva em outro PC ou usuário?)")
    try:
        return ctypes.string_at(saida.inicio, saida.tamanho)
    finally:
        ctypes.windll.kernel32.LocalFree(saida.inicio)


def fechar(texto):
    return base64.b64encode(_chamar("CryptProtectData", texto.encode())).decode()


def abrir(fechado):
    return _chamar("CryptUnprotectData", base64.b64decode(fechado)).decode()
