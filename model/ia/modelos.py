# PAPÉIS DOS MODELOS — qual modelo faz cada coisa. Escolhe-se no painel, e fica em config_agente.json, "modelos".
#
# Uma escolha é um destes textos:
#   "local"            o modelo deste PC (Ollama)
#   "nuvem"            o modelo principal da nuvem; "nuvem:<modelo>" = outro modelo do mesmo serviço
#   "claude"           o Claude Code deste PC
#   "mesmo"            o mesmo da conversa (só para as skills)
#   "auto"             as regras do router (só para as tarefas)
#
# Quem aplica: conversa e skills em cerebro.py, consultas em pesquisa.py, tarefas e decisões em router.py, e a visão
# em contexto_agente.visao. Se uma escolha não puder ser usada agora, cada um volta para o modelo da conversa.

import json
import re
import urllib.request

import contexto_agente

PADRAO = {"conversa": "local", "skills": "mesmo", "consultas": "nuvem", "tarefas": "auto", "decisoes": "auto", "visao": "local"}
PAPEIS = [
    {"id": "conversa", "nome": "Conversa", "descricao": "Quem fala com você quando o agente abre.",
     "aceita": ["local", "nuvem", "gemini", "claude"]},
    {"id": "skills", "nome": "Chamar as skills", "descricao": "Quem decide qual skill usar em cada pedido.",
     "aceita": ["mesmo", "local", "nuvem"]},
    {"id": "consultas", "nome": "Consultas", "descricao": "Perguntas sobre fatos e pesquisas na internet.",
     "aceita": ["nuvem", "gemini", "claude", "local"]},
    {"id": "tarefas", "nome": "Tarefas longas", "descricao": "Programar, analisar e pesquisar em segundo plano.",
     "aceita": ["auto", "claude", "nuvem", "gemini", "local"]},
    {"id": "decisoes", "nome": "Decisões e conteúdo", "descricao": "Conselhos, comparações, textos e roteiros.",
     "aceita": ["auto", "claude", "nuvem", "gemini", "local"]},
    {"id": "visao", "nome": "Visão", "descricao": "Ver a tela, fotos, vídeos e arquivos.", "aceita": ["local", "nuvem"]},
]
DA_CONVERSA = {"local": "local", "nuvem": "groq", "gemini": "gemini", "claude": "claude"}     # escolha -> quem responde em conversa.py
SEM_CONVERSA = re.compile(r"whisper|guard|orpheus|tts|embed|safeguard|moderation|rerank|dall|image|audio|transcri|allam", re.I)


def escolha(config, papel):
    valor = (config.get("modelos") or {}).get(papel) or PADRAO[papel]
    aceita = next(p["aceita"] for p in PAPEIS if p["id"] == papel)
    return valor if valor.split(":")[0] in aceita else PADRAO[papel]


def daNuvem(valor):
    """O modelo de "nuvem:<modelo>", ou None (o principal)."""
    return valor.split(":", 1)[1] if valor.startswith("nuvem:") else None


def curto(modelo):
    return (modelo or "").split("/")[-1]


# ---------- pôr em uso ----------
def aplicar(config, agente, groq, gemini=None):
    """Chamado ao abrir e a cada mudança no painel."""
    cerebro = agente.cerebro
    conversa, skills, visao = (escolha(config, p) for p in ("conversa", "skills", "visao"))
    agente.modeloPrincipal = DA_CONVERSA[conversa.split(":")[0]]

    def reserva():
        """A nuvem da conversa: o Gemini, se escolhido; senão a Groq; sem chave da Groq, o Gemini."""
        if gemini and (conversa == "gemini" or groq.problema()):
            return gemini.cliente("orquestrador")
        return groq.reserva(daNuvem(conversa))
    cerebro.reserva = reserva
    if skills == "mesmo":
        cerebro.decisor = lambda: None
    elif skills == "local":
        cerebro.decisor = lambda: "local"
    else:
        cerebro.decisor = lambda: groq.reserva(daNuvem(skills))
    if visao.startswith("nuvem"):
        nuvem = config["llm"]["nuvem"]
        pronta = groq.reserva(daNuvem(visao) or nuvem.get("modeloVisao"), trocar=False)
        contexto_agente.definirVisao(*(pronta or (None, None)), "nuvem")
    else:
        contexto_agente.definirVisao(cerebro.clienteDaAPI, cerebro.modeloVisao, cerebro.modo)


# ---------- para o painel ----------
def locais(url):
    with urllib.request.urlopen(url.rstrip("/").removesuffix("/v1") + "/api/tags", timeout=5) as r:
        return sorted(m["name"].removesuffix(":latest") for m in json.loads(r.read()).get("models", []))


def nuvens(groq):
    return sorted(m for m in groq.listar() if not SEM_CONVERSA.search(m))


def opcoes(config, papel, modelosDaNuvem, problemas):
    """As linhas da lista do painel.  problemas: {"local": texto, "nuvem": texto, "claude": texto}."""
    llm = config["llm"]
    temLocal = llm["modo"] == "local"
    principal = llm["nuvem"].get("modeloVisao" if papel["id"] == "visao" else "modelo") or ""
    linhas = []
    for tipo in papel["aceita"]:
        if tipo == "mesmo":
            linhas.append({"id": "mesmo", "nome": "O mesmo da conversa", "resumo": "Mais simples: um modelo só faz tudo.", "problema": ""})
        elif tipo == "auto":
            linhas.append({"id": "auto", "nome": "Automático", "resumo": "Gemini; se falhar ou mandar esperar, Groq; depois o local.", "problema": ""})
        elif tipo == "local":
            resumo = {"consultas": "Responde de memória, sem internet.",
                      "visao": f"{llm['local'].get('modeloVisao') or 'sem modelo'}. As imagens ficam neste PC."}.get(
                          papel["id"], f"{llm['local'].get('modelo')}, neste PC. Não gasta nada.")
            linhas.append({"id": "local", "nome": "Local" if temLocal else "Modelo principal",
                           "detalhe": llm["local"].get("modeloVisao" if papel["id"] == "visao" else "modelo") if temLocal else curto(principal),
                           "resumo": resumo if temLocal else f"{curto(principal)}, na nuvem.", "problema": problemas.get("local", "") if temLocal else ""})
        elif tipo == "claude":
            linhas.append({"id": "claude", "nome": "Claude", "detalhe": "seu plano", "problema": problemas.get("claude", ""),
                           "resumo": "Gasta o seu plano, sem perguntar antes." if papel["id"] in ("tarefas", "decisoes", "consultas") else "Gasta o seu plano."})
        elif tipo == "gemini":
            g = config.get("gemini") or {}
            linhas.append({"id": "gemini", "nome": "Gemini", "detalhe": "nuvem", "problema": problemas.get("gemini", ""),
                           "resumo": {"conversa": "Flash conversa, Flash-Lite escolhe as skills. Sem cota, responde o local.",
                                      "consultas": "Responde de memória. Gasta a cota grátis do Google."}.get(
                               papel["id"], "Gasta a cota grátis do Google. Sem cota, faz o modelo local.")})
        else:
            aviso = {"conversa": "Não vê a tela nem arquivos.", "skills": "A conversa vai junto, e ele não vê a tela nem navega.",
                     "visao": "As imagens vão para a nuvem."}.get(papel["id"], "Gasta a cota da nuvem.")
            ehGroq = "groq.com" in llm["nuvem"].get("url", "")
            # o serviço não diz quais enxergam: na visão, só o que está no campo "Modelo que enxerga"
            for modelo in dict.fromkeys([principal, *(modelosDaNuvem if papel["id"] != "visao" else [])]):
                if papel["id"] == "consultas":
                    aviso = "Pesquisa na internet." if ehGroq and "gpt-oss" in modelo else "Responde de memória, sem internet."
                if modelo:
                    linhas.append({"id": "nuvem" if modelo == principal else f"nuvem:{modelo}", "nome": curto(modelo), "detalhe": "nuvem",
                                   "resumo": f"Nuvem. {aviso}", "problema": problemas.get("nuvem", "")})
    atual = escolha(config, papel["id"])
    if atual not in {o["id"] for o in linhas}:          # o modelo salvo saiu da lista do serviço, ou ela ainda não chegou
        linhas.append({"id": atual, "nome": curto(daNuvem(atual)), "resumo": "Nuvem.", "problema": problemas.get("nuvem", "")})
    return linhas


def resumo(config, modelosDaNuvem, problemas):
    return [{**{k: p[k] for k in ("id", "nome", "descricao")}, "atual": escolha(config, p["id"]),
             "opcoes": opcoes(config, p, modelosDaNuvem, problemas)} for p in PAPEIS]
