# ACESSO À INTERNET DAS SKILLS — só serviços abertos, sem chave de API (ex.: Open-Meteo).
# Sem rede, as skills usam os dados offline. Nos testes, troque buscarJson por uma função falsa.

import json
import urllib.error
import urllib.parse
import urllib.request

TEMPO_LIMITE = 8
USER_AGENT = "AgenteIA/1.0 (cliente educacional)"


class SemRede(Exception):
    """Não foi possível falar com o serviço (sem internet, bloqueado ou fora do ar)."""


def buscarJson(url, parametros=None, tempoLimite=TEMPO_LIMITE):
    if parametros:
        url += "?" + urllib.parse.urlencode(parametros)
    pedido = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=tempoLimite) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as erro:
        raise SemRede(str(erro)) from erro
