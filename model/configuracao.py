# CONFIGURAÇÃO SALVA DO PAINEL — config_agente.json (na raiz do agente)
# Guarda servidor e LLM. A chave da API fica em texto puro: não compartilhe este arquivo.

import copy
import os
import re
from pathlib import Path

from model import arquivo
from model.ia import modelo_local
from model.ia.cerebro import PADROES
from model.ia.modelos import PADRAO as PADRAO_MODELOS
from model.pc.sensores import LHM_PADRAO, PADRAO as ITENS_MONITOR

CAMINHO = Path(__file__).resolve().parents[1] / "config_agente.json"
# quem faz cada tarefa (controller/router.py)
PADRAO_ROUTER = {"forte": {"url": "", "chave": "", "modelo": ""}, "claude": "perguntar", "limiteClaude": 90,
                 "agentes": [], "aceitarTarefas": True, "equipe": "auto"}

PADRAO_MONITOR = {"ativo": False, "itens": list(ITENS_MONITOR), "tamanho": "medio", "canto": "superior-esquerdo", "intervalo": "1",
                  "lhm": LHM_PADRAO}
PADRAO_RELOGIO = {"ativo": True, "estilo": "mergulho", "tamanho": "M", "segundos": True, "marcar": True, "posicao": "esquerda",
                  "personalidades": {}}       # {estilo do relógio: id em personalidades.py}; o que faltar é o padrão de controller/relogio.py

PADRAO_WHATSAPP = {"avisos": True, "voz": True, "esconderAoFechar": True, "iniciarJunto": False, "proteger": True,
                   "importantes": [], "soImportantes": False}


def _porta(texto, padrao=9060):
    """A SERVIDOR_PORTA do .env. Vazia ou errada, vale a de sempre: isto roda ao abrir, e um erro aqui não deixaria o agente abrir."""
    texto = str(texto or "").strip()
    return int(texto) if re.fullmatch(r"[0-9]{1,5}", texto) and 0 < int(texto) < 65536 else padrao


portaRuim = (os.getenv("SERVIDOR_PORTA") or "").strip()       # o painel avisa se ela está escrita e não vale
if portaRuim and _porta(portaRuim, 0):
    portaRuim = ""

PADRAO = {
    "servidor": {
        "host": os.getenv("SERVIDOR_HOST") or "127.0.0.1",
        "porta": _porta(os.getenv("SERVIDOR_PORTA")),
        "nome": os.getenv("AGENTE_NOME") or "Jarvis",
        "apiKey": os.getenv("SERVIDOR_API_KEY", ""),
        "grupo": "mencao",
    },
    # versão dos papéis: 1 = o Qwen neste PC conversa, a Groq pesquisa e o Claude decide e cria
    "papeis": 1,
    "llm": {
        "modo": "nuvem",  # "nuvem" ou "local"
        "nuvem": dict(PADROES["nuvem"]),
        "local": dict(PADROES["local"]),
    },
    # quem faz cada coisa (ver modelos.py)
    "modelos": dict(PADRAO_MODELOS),
    # skills desligadas no painel
    "skillsDesligadas": [],
    # ilha: janela no topo do monitor. usuario = o SEU nome no servidor (diferente do nome do agente)
    "ilha": {"ativa": True, "usuario": "", "conectarServidor": False,
             "appsDentro": True,        # os apps (menos o Escritório) abrem por cima do painel da ilha; False = cada um na sua janela, e o navegador no Edge
             "appsLargos": []},         # os que a pessoa alargou lá dentro
    # voz: nome vazio = o nome do agente; microfone vazio = o padrão do Windows
    "voz": {"ligada": False, "nome": "", "microfone": "", "apelidos": None, "apelidosDe": None,      # os aprendidos: do nome, e da palavra de cada personalidade
            "lerEscritas": False,       # responder em áudio também o que foi escrito
            "fala": "faber",            # a voz de saída (voz/fala.py VOZES): a Faber local; as do Edge precisam de internet
            # ritmo da Faber: velocidade (1.12 = 12% mais rápida), pausaFrases em segundos,
            # entonacao e variacaoRitmo = noise_scale e noise_scale_w do vits (mais alto = menos monótono)
            "velocidade": 1.12, "pausaFrases": 0.15, "entonacao": 0.667, "variacaoRitmo": 0.8,
            # a vez de cada um (voz/turnos.py). Os tempos são em segundos de silêncio, contados do fim da fala
            "esperaPeloTexto": True,    # false = espera sempre 1,1 s, como antes
            "esperaFrase": 0.5,         # a frase terminou ("que horas são?")
            "esperaNoMeio": 2.2,        # parou no meio ("me lembra de ligar para..."). O detector gasta 0,2 s para notar que você voltou
            "esperaAcao": 1.1,          # mexe no PC, envia algo ou responde sim ou não. Vale também na dúvida
            "juntarContinuacao": True, "janelaContinuacao": 3.0,      # "...e o Chrome também", até tantos segundos depois, é o mesmo pedido
            "entenderCorrecao": True, "janelaCorrecao": 20.0,         # "não, eu quis dizer domingo" refaz o pedido
            "ignorarUhum": True,        # "uhum", "sei" e "entendi" não cortam a fala dele
            # sempre ouvindo: comandos curtos sem o nome, "foi comigo?" na dúvida, e o app da frente junto da mensagem (voz/olhos.py)
            "semNome": True, "perguntarSeEraComigo": True, "verJanela": True,
            "guardarOndeParou": True,   # "continua" retoma da frase em que você o cortou
            "falarPorFrase": True,      # fala a primeira frase enquanto o modelo ainda escreve as outras
            "limiteDaVoz": 0.45},       # nota mínima para ser a voz da pessoa (voz/identidade.py PARECIDA)
    # memoria: as conversas viram lembrança? fimMinutos = minutos sem mensagem até uma conversa acabar (memoria_curta.py FIM)
    "memoria": {"aprender": True, "fimMinutos": 30},
    # repouso: minutos sem uso até o modelo local sair da memória
    "repouso": {"minutos": 10},
    # jogos: pausar o modelo local com um programa pesado na placa de vídeo. ignorar: nomes que não contam ("blender")
    "jogos": {"pausar": True, "ignorar": []},
    # claude: pasta em que o Claude da ilha trabalha (vazio = a pasta do projeto)
    "claude": {"pasta": ""},
    # router: quem faz cada tarefa (ver router.py). forte sem url = o serviço da nuvem, com este modelo
    "router": copy.deepcopy(PADRAO_ROUTER),
    # gemini: a API grátis do Google, por papel (ver gemini.py). Vazio = variável de ambiente ou o padrão
    "gemini": {"chave": "", "router": "", "orquestrador": "", "complexo": ""},
    # monitor do PC na tela (controller/monitor.py): ligado?, o que aparece e onde. lhm: o LibreHardwareMonitor, só neste PC
    "monitor": copy.deepcopy(PADRAO_MONITOR),
    # relógio-ilha embaixo na tela (controller/relogio.py). marcar: o próximo compromisso no mostrador. posicao: esquerda, centro ou
    # direita, também do painel da ilha aberta
    "relogio": dict(PADRAO_RELOGIO),
    # escritório (controller/escritorio.py): desligado, nenhuma equipe começa e a sala não abre
    "escritorio": {"ativo": True},
    # mídia (controller/midia.py): imagem, vídeo e 3D pelo Claude Code, numa sessão só para isso
    "midia": {"ativo": True,
              "limiteTokens": 20000,        # ao passar disto a criação para e a ilha pergunta: acabar logo ou continuar até 2x, 3x...
              "limites": {"imagem": 0, "video": 0, "3d": 0},      # um limite próprio por tipo; 0 = o de cima
              "limiteAcabar": 8000,         # o teto do "Acabar logo", contado a partir do que já foi gasto
              "modelo": "sonnet", "esforco": "low",        # do Claude, só nestas criações. Vazio = o padrão da conta
              "pasta": "",                  # onde guardar (vazio = a pasta "Jarvis" em Imagens e em Vídeos)
              "plugins": [],                # pastas de outros plugins de mídia do Claude Code, além do de skills/midia/plugin
              "ffmpeg": "",                 # caminho do ffmpeg, só para a narração (vazio = o do PATH; sem ele, vídeo sem som)
              "duracaoMaxima": 30,          # segundos de um vídeo
              # quem faz uma imagem: "svg" (ilustração, pelo Claude) ou "externa", para foto realista (ver midia_externa.py). Nada vem ligado
              "imagem": {"ferramenta": "svg", "externa": {"nome": "", "comando": [], "mcp": [], "ferramentaMcp": "", "chave": "", "variavel": "",
                                                          "custo": ""}}},
    # whatsapp (controller/caixa_whatsapp.py). avisos: contar quem escreveu; voz: em voz alta. esconderAoFechar: o X só esconde a janela, para
    # os avisos continuarem. iniciarJunto: abre escondida com o Jarvis. proteger: a janela não sai em capturas de tela. importantes: nomes
    # avisados primeiro ("Ana" vale para "Ana Souza"). soImportantes: não avisar dos outros
    "whatsapp": dict(PADRAO_WHATSAPP),
}


def _mesclar(base, novo):
    for chave, valor in novo.items():
        if isinstance(base.get(chave), dict):
            if isinstance(valor, dict):        # outra coisa no lugar de um grupo (null, texto) não apaga o padrão
                base[chave] = _mesclar(base[chave], valor) if base[chave] else valor       # {} no padrão: as chaves são livres
        elif chave in base:
            base[chave] = valor
    return base


naoLidos = set()             # arquivos que existem e não abriram: o que está na memória é o padrão, e não pode ir por cima deles


def carregar(caminho=CAMINHO):
    config = copy.deepcopy(PADRAO)
    naoLidos.discard(Path(caminho))
    try:
        salvo = arquivo.ler(caminho, None)
    except OSError:
        naoLidos.add(Path(caminho))
        salvo = None
    if salvo is None:
        return config
    _mesclar(config, salvo)
    servidor = salvo.get("servidor")
    if not (isinstance(servidor, dict) and "nome" in servidor or os.getenv("AGENTE_NOME")):
        config["servidor"]["nome"] = "agente"          # quem já usava sem este campo salvo continua com o nome (e a palavra que acorda) de antes
    local = config["llm"]["local"]
    if (local.get("modelo"), local.get("modeloVisao")) == ("llama3.2", "qwen2.5vl"):     # o padrão antigo, nunca usado
        config["llm"]["local"] = dict(PADROES["local"])
    config["llm"]["local"]["url"] = modelo_local.endereco(config["llm"]["local"]["url"])
    if not salvo.get("papeis"):          # arquivo de antes dos papéis: quem conversa passa a ser o modelo local
        config["llm"]["modo"] = "local"
    return config


def salvar(config, caminho=CAMINHO):
    if Path(caminho) in naoLidos:
        raise OSError("a configuração salva estava travada quando o agente abriu. Feche e abra o agente para não perdê-la")
    arquivo.gravar(caminho, config, indent=2)
