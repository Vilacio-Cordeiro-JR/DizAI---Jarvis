# COMANDOS INSTANTÂNEOS — frases curtas de controle do PC que viram uma ação na hora, sem chamar o modelo.
# Ideia do freefall (github.com/walidboulanouar/freefall, MIT), com a gramática refeita em português.
#
#   rola pra baixo | desce a página | sobe | rola pra cima 2 vezes      -> rolar
#   de novo | outra vez | mais | mais um pouco (até 15 s depois de rolar) -> a mesma rolagem (mais um pouco: metade)
#   mais alto | mais baixo | de novo (até 60 s depois de mexer no volume) -> o volume de novo
#   Esses "de novo", "mais" e "continua" só valem logo depois do comando: se a conversa passou pelo modelo, vão para ele (esquecer).
#   próxima aba | aba anterior                                         -> ctrl+tab | ctrl+shift+tab
#   volta | avança | recarrega | nova aba | procura na página           -> só no navegador
#   aumenta o zoom | diminui o zoom | desfaz                            -> ctrl+= | ctrl+- | ctrl+z
#   aperta enter | aperta ctrl c | pressiona alt+tab                    -> a tecla ou o atalho
#   clica | clique duplo | clique com o botão direito                   -> onde o mouse está
#   aumenta o volume | abaixa o som | muta | tira do mudo                -> as teclas de som
#   pausa | toca a música | próxima música | música anterior            -> as teclas de mídia
#   bloqueia a tela | que horas são                                      -> bloquearTela | a hora
#   abre | mostra | fecha o calendário (ou a agenda)                    -> verAgenda | fecharCalendario (no relógio)
#   abre o zap | abre meu WhatsApp                                      -> abrirWhatsapp (o da ilha)
#   abre o bloco de notas                                               -> abrirApp (só um app instalado; senão, o modelo)
#   volume em 30 | coloca o som em cinquenta por cento | volume no máximo -> zera e sobe até lá (cada toque: 2%)
#   toca Legião Urbana | põe a playlist Metalzão | toca rock no Spotify  -> tocarNoSpotify (com a skill spotify ligada)
#   aumenta o volume em 10 | abaixa o som em vinte                      -> tanto a mais ou a menos
#   liga | dispara | registra | para | zera | fecha o cronômetro        -> cronometro (skill cronometro)
#   dispara | registra | para | zera (com o cronômetro ligado)           -> o cronômetro
#
# Tudo passa pelas mesmas ferramentas das skills, com as mesmas permissões, confirmações e o mesmo registro.
# O que não bate exatamente com uma dessas frases ("abre o word e escreve uma carta") vai para o modelo, como antes.

import re
import time

import contexto_agente
from model.ia.cerebro import obterHoraAtual
from model.texto import semAcento
from voz.nome import nomes

REPETIR = 15.0          # segundos em que "de novo" ainda repete a última rolagem
PASSOS = 3              # uma rolagem: 3 cliques da roda
NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
           "oito": 8, "nove": 9, "dez": 10}
NAVEGADORES = re.compile(r"chrome|edge|firefox|brave|opera|vivaldi|navegador", re.I)
TECLAS = {"enter", "tab", "esc", "escape", "espaco", "space", "backspace", "apagar", "delete", "del", "home", "end",
          "pageup", "pagedown", "pgup", "pgdn", "cima", "baixo", "esquerda", "direita", "up", "down", "left", "right",
          "ctrl", "control", "controle", "alt", "shift", "win", "windows", "insert", "printscreen", "capslock"} \
    | {f"f{n}" for n in range(1, 13)}
# {nomes}: jarvis e a palavra que acorda o agente agora (voz/nome.py)
SOBRAS = r"^(?:(?:por favor|ei|ai|agora|entao|ok|e|{nomes})\s+)+|(?:\s+(?:por favor|ai|pra mim|agora|{nomes}))+$"

_ultima = {"em": -1e9, "quantidade": 0}
_midia = {"em": -1e9}        # a última vez que "pausa" ou "toca" funcionou
_volume = {"em": -1e9, "tecla": ""}     # a última vez que o volume mudou, e para que lado
SEGUIR_VOLUME = 60.0    # segundos em que "mais alto" e "de novo" ainda são sobre o volume
CONTINUAR = 1800.0      # segundos em que um "continua" sozinho ainda é sobre a música, e não sobre a conversa
_cronometro = {"em": -1e9}   # a última vez que o cronômetro mudou
PASSOS_VOLUME = 5       # cada toque na tecla muda 2%


def limpo(texto):
    t = re.sub(r"^\(voz\)\s*", "", semAcento(texto))
    t = re.sub(r"[.!?,;:]+", " ", t)
    t = " ".join(t.split())
    return re.sub(SOBRAS.replace("{nomes}", nomes()), "", t).strip()


def _vezes(palavra):
    if not palavra:
        return 1
    n = int(palavra) if palavra.isdigit() else NUMEROS.get(palavra)
    return n if n and 1 <= n <= 10 else None


ROLAR = re.compile(r"(?P<verbo>rola|rolar|role|desce|descer|desca|sobe|subir|suba)(?: a (?:pagina|tela))?"
                   r"(?: (?:pra|para) (?P<lado>baixo|cima))?(?: (?P<n>\w+) vez(?:es)?)?")
MAIS = re.compile(r"de novo|outra vez|mais|mais um pouco|mais um pouquinho|continua|rola mais|desce mais|sobe mais")
VOLUME_ACIMA = re.compile(r"mais alto|(?:aumenta|sobe) mais|mais forte|aumenta(?: mais)? um pouco|aumenta")
VOLUME_ABAIXO = re.compile(r"mais baixo|mais baixinho|(?:abaixa|baixa|diminui|desce) mais|menos|(?:abaixa|baixa|diminui)(?: mais)? um pouco|abaixa|baixa|diminui")
VOLUME_IGUAL = re.compile(r"de novo|outra vez|mais|mais um pouco|mais um pouquinho|repete")
ABRIR_ZAP = re.compile(r"(?:abre|abrir|abra|mostra)(?: ai)?(?: (?:o|a|meu))? (?:whats ?app|whats|zap(?: ?zap)?|wpp)(?: na ilha)?")       # o da ilha
ABRIR = re.compile(r"(?:abre|abrir|abra)(?: (?:o|a|os|as))? (?P<app>[\w ]{2,30})")
TAREFA = re.compile(r"\b(e|pra|para|no|na|nos|nas|com|site|pagina|www|com br)\b|\.")
TECLA = re.compile(r"(?:aperta|aperte|apertar|pressiona|pressione|tecla|tecle)(?: (?:a|o))?(?: tecla)? (?P<teclas>.+)")
_SOM = r"(?:volume|som)(?: (?:do|desse|deste) (?:pc|computador|windows))?"
_MUSICA = r"(?:musica|faixa|video|som|play)"
MIDIA = [(re.compile(padrao), *acao) for padrao, *acao in (
    (rf"(?:aumenta|aumentar|aumente|sobe|subir|suba)(?: (?:um pouco|mais))? o {_SOM}(?: (?:um pouco|um pouquinho|mais))?|mais (?:volume|som)", "volumeup", PASSOS_VOLUME),
    (rf"(?:abaixa|abaixar|abaixe|baixa|baixar|baixe|diminui|diminuir|diminua|desce)(?: (?:um pouco|mais))? o {_SOM}(?: (?:um pouco|um pouquinho|mais))?"
     r"|menos (?:volume|som)", "volumedown", PASSOS_VOLUME),
    (rf"(?:muta|mutar|mute|desmuta|desmutar|silencia)(?: o {_SOM}| o (?:pc|computador))?|(?:coloca|coloque|poe|bota|deixa)(?: o {_SOM}| o (?:pc|computador))? no mudo"
     rf"|(?:tira|tire|tirar)(?: o {_SOM}| o (?:pc|computador))? do mudo", "volumemute", 1),
    (rf"(?:pausa|pausar|pause|despausa|toca|tocar|toque|play|da play|da pause)(?: (?:a |o )?{_MUSICA})?|(?:continua|continuar|continue|retoma|volta a tocar) (?:a |o )?{_MUSICA}", "playpause", 1),
    (r"(?:proxima|pula a|pula essa|pular a|passa a|passa essa) (?:musica|faixa)", "nexttrack", 1),
    (r"(?:musica|faixa) anterior|volta (?:a|uma) (?:musica|faixa)", "prevtrack", 1),
)]
_VERBO_VOLUME = r"(?:coloca|coloque|poe|ponha|bota|deixa|deixe|muda|mude|ajusta|ajuste|define|defina|seta|abaixa|abaixe|baixa|aumenta|aumente|sobe)"
VOLUME_EM = re.compile(rf"(?:{_VERBO_VOLUME} )?(?:o )?{_SOM}(?: (?:em|no|na|pra|para|pro|a|ao|até|ate))? (?P<n>[\w ]+?)(?: ?%| por cento)?")
VOLUME_DE = re.compile(rf"(?:(?P<mais>aumenta|aumente|sobe)|abaixa|abaixe|baixa) (?:o )?{_SOM} em ")
UNIDADES = {"zero": 0, **NUMEROS, "onze": 11, "doze": 12, "treze": 13, "catorze": 14, "quatorze": 14, "quinze": 15,
            "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19}
DEZENAS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90}
NIVEIS = {"maximo": 100, "o maximo": 100, "tudo": 100, "cem": 100, "cento": 100, "minimo": 0, "o minimo": 0, "metade": 50, "a metade": 50}
# "toca X" é sempre música; "põe" e "coloca" só com a palavra música, playlist, álbum ou Spotify (senão é "coloca isso ali")
TOCAR = re.compile(r"(?:toca|toque|tocar)(?: (?:a|o|as|os|um|uma))? (?P<busca>.{2,60}?)(?: no spotify)?"
                   r"|(?:coloca|coloque|poe|ponha|bota|bote)(?: (?:a|o|um|uma))? (?P<busca2>(?:musica|playlist|album|banda)\b.{2,60}?|.{2,60}? no spotify)")
NAO_E_MUSICA = re.compile(r"^(?:aqui|ai|ali|isso|isto|de novo|outra vez|mais|essa|esse|nisso|la|pra mim|telefone|celular|campainha|sino|alarme|despertador|interfone)$"
                          r"|^(?:no|na|nos|nas|em|pra|para|com|de|do|da|que|se|o|a)\b")      # "toca no assunto", "toca pra mim"
TIPO_TOCAR = re.compile(r"^(?:(?P<tipo>musica|playlist|album|artista|banda)\s+(?:(?:do|da|de|dos|das)\s+)?)?(?P<resto>.+?)(?: no spotify)?$")


def _numero(texto):
    """"trinta e cinco", "35", "cem" -> 35. None se não for um número de 0 a 100."""
    texto = texto.strip()
    if texto in NIVEIS:
        return NIVEIS[texto]
    if texto.isdigit():
        n = int(texto)
        return n if 0 <= n <= 100 else None
    total, partes = 0, [p for p in texto.split() if p != "e"]
    if not partes or len(partes) > 2:
        return None
    if partes[0] in DEZENAS:
        total = DEZENAS[partes[0]]
        partes = partes[1:]
        if partes and (UNIDADES.get(partes[0]) or 10) >= 10:
            return None
    if partes:
        if len(partes) > 1 or partes[0] not in UNIDADES:
            return None
        total += UNIDADES[partes[0]]
    return total


_CRONO = r" (?:o |um |no |do )?cronometro"
_TEMPO = r"(?: (?:o tempo|esse tempo|este tempo|o tempo agora|a volta|uma volta|volta|ai|agora))"
CRONOMETRO = [(acao, re.compile(rf"(?:{verbos}){_CRONO}" + extra)) for acao, verbos, extra in (
    ("ligar", r"liga|ligar|ligue|abre|abra|abrir|mostra|mostre|ativa|coloca|poe|bota", r"|cronometro"),
    ("iniciar", r"dispara|disparar|dispare|inicia|iniciar|inicie|comeca|comecar|comece|roda|rode|solta|retoma|retomar|retome|continua|continuar|continue|despausa|segue|inicio|disparo|disparou", ""),
    ("registrar", r"registra|registrar|registre|registro|marca|marque|anota|anote", rf"|(?:registra|registrar|registre|marca|marque){_TEMPO}(?: no cronometro)?"),
    ("parar", r"para|parar|pare|pausa|pausar|pause|trava|segura", ""),
    ("zerar", r"zera|zerar|zere|reseta|resetar|limpa", ""),
    ("reiniciar", r"reinicia|reiniciar|reinicie|recomeca", ""),
    ("ver", r"quanto (?:tempo )?(?:deu|passou|ta|esta|tem|marca|marcou)|como (?:ta|esta)", ""),
    ("fechar", r"fecha|fechar|feche|tira|tirar|tire|esconde|desliga|desligar|desligue|encerra|sai", ""))]
# o que a fala traz em volta: "não, o Jarvis, pode iniciar o cronômetro", "para o cronômetro e me vê quanto tempo deu"
CRONO_ANTES = (r"^(?:(?:nao|sim|isso|beleza|entao|agora|o|{nomes}|pode|vai|voce|quero que|eu quero que|voce pode|por favor|ai|e)\s+)+(?=\w)")
CRONO_DEPOIS = re.compile(r"\s+(?:e (?:ai )?(?:me )?(?:ve|diz|diga|fala|fale|mostra|conta)?(?: ai)?(?: pra mim)? ?quanto (?:tempo )?(?:deu|foi|passou|ficou)|no zero|no 0|do zero|de novo|pra mim|ai)$")
# sozinhas, só com o cronômetro ligado
CRONOMETRO_SEGUE = {"dispara": "iniciar", "disparar": "iniciar", "dispare": "iniciar", "inicia": "iniciar", "iniciar": "iniciar", "inicie": "iniciar",
                    "comeca": "iniciar", "vai": "iniciar", "ja": "iniciar", "valendo": "iniciar", "registra": "registrar", "registrar": "registrar",
                    "registre": "registrar", "marca": "registrar", "volta": "registrar", "para": "parar", "pare": "parar", "parar": "parar",
                    "zera": "zerar", "zerar": "zerar", "zere": "zerar", "reinicia": "reiniciar", "quanto deu": "ver"}
# estas também são da música: valem para o que a pessoa usou por último
CRONOMETRO_OU_MUSICA = {"pausa": "parar", "pausar": "parar", "pause": "parar", "retoma": "iniciar", "retomar": "iniciar", "continua": "iniciar", "continue": "iniciar"}
_CALENDARIO = r"(?: (?:o|a|meu|minha))? (?:calendario|agenda)(?: (?:do|no) relogio)?"
VER_CALENDARIO = re.compile(rf"(?:abre|abra|abrir|mostra|mostre|mostrar)(?: ai)?{_CALENDARIO}")
FECHAR_CALENDARIO = re.compile(rf"(?:fecha|feche|fechar|esconde){_CALENDARIO}")
BLOQUEAR = re.compile(r"(?:bloqueia|bloquear|bloqueie|tranca|trava) (?:a tela|o (?:pc|computador|windows))")
HORAS = re.compile(r"(?:me (?:diz|diga|fala) )?(?:que horas sao|que hora e|que horas (?:e|tem))|me (?:diz|diga|fala) (?:as horas|a hora)")
FIXOS = {
    "proxima aba": ("atalho", {"teclas": ["ctrl", "tab"]}), "outra aba": ("atalho", {"teclas": ["ctrl", "tab"]}),
    "aba anterior": ("atalho", {"teclas": ["ctrl", "shift", "tab"]}),
    "aumenta o zoom": ("atalho", {"teclas": ["ctrl", "="]}), "mais zoom": ("atalho", {"teclas": ["ctrl", "="]}),
    "diminui o zoom": ("atalho", {"teclas": ["ctrl", "-"]}), "menos zoom": ("atalho", {"teclas": ["ctrl", "-"]}),
    "desfaz": ("atalho", {"teclas": ["ctrl", "z"]}), "desfazer": ("atalho", {"teclas": ["ctrl", "z"]}),
    "desfaca": ("atalho", {"teclas": ["ctrl", "z"]}),
    "clica": ("clicar", {}), "clique": ("clicar", {}), "clica aqui": ("clicar", {}), "clique aqui": ("clicar", {}),
    "clique duplo": ("clicar", {"cliques": 2}), "duplo clique": ("clicar", {"cliques": 2}),
    "clica duas vezes": ("clicar", {"cliques": 2}),
    "clique direito": ("clicar", {"botao": "direito"}), "clica com o direito": ("clicar", {"botao": "direito"}),
    "clique com o botao direito": ("clicar", {"botao": "direito"}),
    "clica com o botao direito": ("clicar", {"botao": "direito"}),
}
SO_NO_NAVEGADOR = {
    "volta": ("atalho", {"teclas": ["alt", "left"]}), "voltar": ("atalho", {"teclas": ["alt", "left"]}),
    "volta a pagina": ("atalho", {"teclas": ["alt", "left"]}), "pagina anterior": ("atalho", {"teclas": ["alt", "left"]}),
    "avanca": ("atalho", {"teclas": ["alt", "right"]}), "avancar": ("atalho", {"teclas": ["alt", "right"]}),
    "recarrega": ("pressionarTecla", {"tecla": "f5"}), "recarrega a pagina": ("pressionarTecla", {"tecla": "f5"}),
    "atualiza a pagina": ("pressionarTecla", {"tecla": "f5"}),
    "nova aba": ("atalho", {"teclas": ["ctrl", "t"]}), "abre uma nova aba": ("atalho", {"teclas": ["ctrl", "t"]}),
    "procura na pagina": ("atalho", {"teclas": ["ctrl", "f"]}), "busca na pagina": ("atalho", {"teclas": ["ctrl", "f"]}),
    "pesquisa na pagina": ("atalho", {"teclas": ["ctrl", "f"]}),
}


def esquecer():
    """A conversa seguiu pelo modelo: um "de novo" ou "continua" depois disso é sobre a conversa, e não o último comando."""
    _ultima["em"] = _midia["em"] = _volume["em"] = -1e9


def cronometroLigado():
    return getattr(contexto_agente.relogio, "crono", None) is not None


def paraOCronometro(texto):
    """Com o cronômetro contando, um "para" é para ele, e não para a fala ou o trabalho do agente."""
    return cronometroLigado() and contexto_agente.relogio.crono["estado"] == "rodando" and CRONOMETRO_SEGUE.get(limpo(texto)) == "parar"


def interpretar(texto, noNavegador=lambda: False, agora=None):
    """A frase -> (ferramenta, argumentos), ou None para ir ao modelo."""
    t, agora = limpo(texto), time.monotonic() if agora is None else agora
    if not t or len(t) > 60:
        return None
    c = CRONO_DEPOIS.sub("", re.sub(CRONO_ANTES.replace("{nomes}", nomes()), "", t))
    acao = next((a for a, padrao in CRONOMETRO if padrao.fullmatch(c) or padrao.fullmatch(t)), None)
    if acao is None and cronometroLigado():
        acao = CRONOMETRO_SEGUE.get(t) or CRONOMETRO_SEGUE.get(c) or (CRONOMETRO_OU_MUSICA.get(t) if _cronometro["em"] > _midia["em"] else None)
    if acao:
        return "cronometro", {"acao": acao}
    if t in FIXOS:
        return FIXOS[t]
    if t in SO_NO_NAVEGADOR:
        return SO_NO_NAVEGADOR[t] if noNavegador() else None
    if agora - _volume["em"] < SEGUIR_VOLUME and _volume["em"] > _ultima["em"]:
        tecla = "volumeup" if VOLUME_ACIMA.fullmatch(t) else "volumedown" if VOLUME_ABAIXO.fullmatch(t) else \
            _volume["tecla"] if VOLUME_IGUAL.fullmatch(t) else None
        if tecla:
            return "pressionarTecla", {"tecla": tecla, "vezes": PASSOS_VOLUME}
    if MAIS.fullmatch(t) and agora - _ultima["em"] < REPETIR and _ultima["quantidade"]:
        q = _ultima["quantidade"]
        return "rolar", {"quantidade": q if "pouc" not in t else (int(q / 2) or (1 if q > 0 else -1))}
    for padrao, tecla, vezes in MIDIA:
        if padrao.fullmatch(t) or tecla == "playpause" and t in ("continua", "continue") and agora - _midia["em"] < CONTINUAR:
            return "pressionarTecla", {"tecla": tecla, "vezes": vezes}
    if (m := VOLUME_EM.fullmatch(t)) and (nivel := _numero(m["n"])) is not None:
        if (v := VOLUME_DE.match(t)) and nivel:         # "aumenta em 10" é mais 10, e não até 10
            return "pressionarTecla", {"tecla": "volumeup" if v["mais"] else "volumedown", "vezes": max(1, round(nivel / 2))}
        return "definirVolume", {"nivel": nivel}
    if VER_CALENDARIO.fullmatch(t):          # o do relógio, e não o app Calendário do Windows
        return "verAgenda", {}
    if FECHAR_CALENDARIO.fullmatch(t):
        return "fecharCalendario", {}
    if ABRIR_ZAP.fullmatch(t):
        return "abrirWhatsapp", {}
    if BLOQUEAR.fullmatch(t):
        return "bloquearTela", {}
    if HORAS.fullmatch(t):
        return "obterHoraAtual", {}
    if m := ROLAR.fullmatch(t):
        vezes = _vezes(m["n"])
        if vezes is None:
            return None
        sobe = m["lado"] == "cima" or (m["lado"] is None and m["verbo"].startswith(("sob", "sub", "sua")))
        return "rolar", {"quantidade": PASSOS * vezes * (1 if sobe else -1)}
    if m := TECLA.fullmatch(t):
        teclas = [p for p in re.split(r"\s*\+\s*|\s+mais\s+|\s+", m["teclas"]) if p]
        if not 1 <= len(teclas) <= 3 or not all(p in TECLAS or re.fullmatch(r"[a-z0-9]", p) for p in teclas):
            return None
        return ("pressionarTecla", {"tecla": teclas[0]}) if len(teclas) == 1 else ("atalho", {"teclas": teclas})
    if (m := ABRIR.fullmatch(t)) and len(m["app"].split()) <= 3 and not TAREFA.search(m["app"]):
        return "abrirApp", {"nome": m["app"]}
    if (m := TOCAR.fullmatch(t)) and not NAO_E_MUSICA.match(busca := (m["busca"] or m["busca2"]).strip()):
        p = TIPO_TOCAR.fullmatch(busca)
        tipo = {"banda": "artista", "musica": ""}.get(p["tipo"], p["tipo"] or "")     # "música do X": qualquer coisa do X
        if " e " in f" {p['resto']} " and not tipo:
            return None                   # "toca rock e abre o navegador": duas coisas, o modelo resolve
        return "tocarNoSpotify", {"busca": p["resto"], **({"tipo": tipo} if tipo else {})}
    return None


PRONTO = ("Apertei", "Atalho", "Rolei", "Clique", "Cliquei")
# teclas que ligam e desligam: não dá para saber em que estado ficou, então só diz o que apertou
ALTERNAM = {"playpause": "Feito.", "volumemute": "Feito."}
NAO_ACHOU = ("Não há app", "Há mais de um app")


TOCANDO = ("Tocando", "Já estava tocando")


def _definirVolume(funcoes, nivel):
    """O Windows só tem as teclas de mais e menos, de 2 em 2%: zera e sobe até o nível."""
    apertar = funcoes.get("pressionarTecla")
    if apertar is None:
        return None
    resultado = str(apertar(tecla="volumedown", vezes=50))
    if not resultado.startswith("Apertei"):
        return resultado
    if nivel >= 2:
        resultado = str(apertar(tecla="volumeup", vezes=min(50, round(nivel / 2))))
        if not resultado.startswith("Apertei"):
            return resultado
    _volume.update(em=time.monotonic(), tecla="volumeup")
    return f"Volume em {nivel}%."


def executar(texto, funcoes, noNavegador=lambda: False, semModelo=False, estrito=False):
    """Roda o comando, se for um. Devolve a resposta para a pessoa, ou None para seguir para o modelo.
    semModelo: não há modelo para onde seguir (o agente está dormindo): o que daria None vira o motivo, para dizer à pessoa.
    estrito: só a frase exata, sem "de novo", "mais" nem "continua" (eles dependem do que veio antes)."""
    achado = interpretar(texto, noNavegador, agora=float("inf") if estrito else None)
    if achado and achado[0] == "obterHoraAtual":
        return f"São {obterHoraAtual()}."
    if achado and achado[0] == "definirVolume":
        resultado = _definirVolume(funcoes, achado[1]["nivel"])
        return resultado if resultado is not None or not semModelo else "A skill de teclado está desligada."
    if not achado or achado[0] not in funcoes:
        return "Não consigo fazer isso sem acordar o modelo. Me chame pelo nome." if semModelo and achado else None
    nome, args = achado
    resultado = str(funcoes[nome](**args))
    if nome == "abrirApp" and resultado.startswith(NAO_ACHOU):
        return resultado if semModelo else None       # pode ser um site ou outra coisa: o modelo decide
    if nome == "abrirWhatsapp":
        return "Pronto." if resultado.startswith("Abrindo") else resultado
    if nome == "cronometro":
        _cronometro["em"] = time.monotonic()
        return "Pronto." if resultado.startswith("Cronômetro ") else resultado
    if nome == "verAgenda":
        return "Pronto."                     # a pessoa vê na tela. As perguntas sobre ele vão ao modelo, que chama verAgenda e lê tudo
    if nome == "fecharCalendario":
        return "Pronto." if resultado == "Calendário fechado." else None if not semModelo else resultado
    if nome == "tocarNoSpotify":
        return "Pronto." if resultado.startswith(TOCANDO) else resultado
    if nome == "rolar" and resultado.startswith("Rolei"):
        _ultima.update(em=time.monotonic(), quantidade=args["quantidade"])
    if args.get("tecla") in ("volumeup", "volumedown") and resultado.startswith("Apertei"):
        _volume.update(em=time.monotonic(), tecla=args["tecla"])
    if args.get("tecla") in ALTERNAM and resultado.startswith("Apertei"):
        if args["tecla"] == "playpause":
            _midia["em"] = time.monotonic()
        return ALTERNAM[args["tecla"]]
    return "Pronto." if resultado.startswith(PRONTO) else resultado


def navegadorNaFrente():
    """A janela da frente é um navegador? (só no Windows; nos outros, não)"""
    try:
        import ctypes
        u = ctypes.windll.user32
        buf = ctypes.create_unicode_buffer(512)
        u.GetWindowTextW(u.GetForegroundWindow(), buf, 512)
        return bool(NAVEGADORES.search(buf.value))
    except (AttributeError, OSError):
        return False
