# OLHOS — o que o agente "vê" da tela sem gastar nada: qual app e qual janela estão na frente.
#
# Não tira foto da tela, não lê o que está escrito nela e não chama modelo nenhum. É só o nome do programa e o título da
# janela da frente, que o Windows já sabe. Serve para duas coisas:
#   1. dormindo: numa chamada (Discord, Teams, Zoom, Meet...) a pessoa fala com outras pessoas. Aí o agente não roda
#      comando sem ouvir o nome e não pergunta "precisa de mim?" (voz/controlador.py);
#   2. acordado: vai junto da mensagem, para o modelo saber em que a pessoa está ("fecha isso", "pausa o vídeo").
#      O título só vai para o modelo deste PC, sem senhas (model/segredos.py). Para um modelo da nuvem vai só o nome do app.
# Ver a tela de verdade (a imagem) continua sendo a skill visao, só quando a pessoa pede.

import os
import re
import sys

# apps de chamada: com um deles na frente, a pessoa provavelmente fala com alguém
CHAMADA_APPS = re.compile(r"^(?:discord|teams|ms-teams|zoom|skype|slack|whatsapp|telegram|signal|webex|ciscowebex\w*|gotomeeting)$", re.I)
# chamada no navegador, pelo título da aba
CHAMADA_TITULO = re.compile(r"\bmeet\b|google meet|\bchamada\b|\bligacao\b|\bligação\b|\breuniao\b|\breunião\b|\bcall\b|\bhuddle\b"
                            r"|whereby|jitsi|zoom meeting|microsoft teams", re.I)
MAX_TITULO = 120


def janelaDaFrente():
    """{"app": nome do executável sem .exe, "titulo": título da janela, "pid": processo}. Vazio fora do Windows ou se falhar."""
    vazio = {"app": "", "titulo": "", "pid": 0}
    if sys.platform != "win32":
        return vazio
    try:
        import ctypes
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        janela = u.GetForegroundWindow()
        if not janela:
            return vazio
        buf = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(janela, buf, 512)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(janela, ctypes.byref(pid))
        app = ""
        processo = k.OpenProcess(0x1000, False, pid.value)         # PROCESS_QUERY_LIMITED_INFORMATION
        if processo:
            try:
                caminho, tamanho = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
                if k.QueryFullProcessImageNameW(processo, 0, caminho, ctypes.byref(tamanho)):
                    app = os.path.splitext(os.path.basename(caminho.value))[0]
            finally:
                k.CloseHandle(processo)
        return {"app": app, "titulo": buf.value, "pid": pid.value}
    except (AttributeError, OSError):
        return vazio


def emChamada(janela):
    """A janela da frente parece uma chamada de voz ou vídeo?"""
    return bool(CHAMADA_APPS.match(janela.get("app") or "") or CHAMADA_TITULO.search(janela.get("titulo") or ""))


def contexto(nuvem, janela=None, proprios=()):
    """Uma linha para a mensagem do modelo. nuvem=True: só o nome do app. proprios: processos do próprio agente (ficam de fora)."""
    janela = janela if janela is not None else janelaDaFrente()
    app = janela.get("app") or ""
    if not app or janela.get("pid") in proprios:
        return ""
    if nuvem:
        return f"\n# Na tela\nO app na frente agora é: {app}."
    from model.segredos import limpar
    titulo = limpar(" ".join((janela.get("titulo") or "").split()))[:MAX_TITULO]
    return f"\n# Na tela\nO app na frente agora é {app}" + (f", na janela “{titulo}”." if titulo else ".")
