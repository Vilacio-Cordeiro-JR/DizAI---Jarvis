# TURNOS — de quem é a vez de falar, e o que a pessoa quis com a frase que acabou de dizer. Só regras sobre o texto: nada de modelo.
#
#   esperaPara(texto)   quanto silêncio esperar antes de dar a frase por terminada (voz/escuta.py pergunta na primeira pausa):
#       "Que horas são?"                      frase inteira: 0,5 s
#       "Abre o...", "me lembra de ligar para"  parou no meio: até 2,2 s pelo resto
#       "Abre o Chrome.", "Sim."              mexe no PC, envia, ou autoriza: 1,1 s, como sempre foi. A dúvida também
#   classificar(...)    o que fazer com a frase:
#       RECONHECE  "uhum", "sei" enquanto ele fala          -> ele continua falando
#       CORRIGE    "não, eu quis dizer domingo"             -> cala, abandona a resposta e refaz o pedido corrigido
#       CONTINUA   "...e o Chrome também", logo em seguida  -> junta com o que acabou de dizer, e vira um pedido só
#       SEGUIDA    "e o Spotify" depois de "abre o Chrome"  -> é outro comando com o mesmo verbo: "abre o Spotify"
#       INCOMPLETA "abre o" e mais nada                     -> pergunta o que falta, sem fazer nada
#       NORMAL     o resto, inclusive assunto novo por cima dele
#
# Os tempos e as chaves ficam em config_agente.json, em "voz" (veja PADRAO). Um tempo que falte vale o padrão.

import re

from controller import instantaneo
from controller.nucleo import PARAR
from model.texto import semAcento

PADRAO = {"esperaPeloTexto": True, "esperaFrase": 0.5, "esperaNoMeio": 2.2, "esperaAcao": 1.1,
          "ignorarUhum": True, "juntarContinuacao": True, "janelaContinuacao": 3.0,
          "entenderCorrecao": True, "janelaCorrecao": 20.0, "guardarOndeParou": True, "falarPorFrase": True}

NORMAL, RECONHECE, CORRIGE, CONTINUA, SEGUIDA, INCOMPLETA = "normal", "reconhece", "correcao", "continuacao", "seguida", "incompleta"

# Palavras que pedem outra depois. Com os acentos: "o que é" e "não dá" terminam, "o Chrome e" e "a casa da" não.
SOLTAS = set("o a os as um uma uns umas de do da dos das para pra pro pros pras por pelo pela pelos pelas com sem em no na nos nas num numa ao aos "
             "à às até ate e ou mas nem meu minha meus minhas seu sua entre sobre desde hum hmm hm ahn éh ãh tipo".split())
# estas terminam uma pergunta ("por quê?", "vai quando?"), mas não uma frase solta
SOLTAS_SEM_PERGUNTA = set("que se porque quando onde como qual quais quanto então entao".split())
RETICENCIAS = re.compile(r"(?:\.\.+|…|[,:;\-–])\s*$")

# mexe no PC, guarda, envia ou apaga: esperar o tempo de sempre custa pouco, e agir com meia frase custa caro
ACAO = re.compile(r"\b(?:abr[aei]\w*|fech[ae]\w*|toc(?:a|ar)|toque|coloc\w+|coloqu\w+|poe|ponha|bot[ae]|mand[ae]\w*|envi[ae]\w*|escrev\w+|digit[ae]\w*|cri(?:a|e|ar)|apag\w+"
                  r"|delet\w+|exclu\w+|remov\w+|marc(?:a|ar)|marque|agend[ae]\w*|lembr[ae]\w*|anot[ae]\w*|salv[ae]\w*|guard[ae]\w*|cancel[ae]\w*|respond[ae]\w*|deslig\w+|lig(?:a|ue|ar)|reinici\w+"
                  r"|bloquei\w+|paus\w+|instal[ae]\w*|baix[ae]\w*|clic\w+|clique|aumenta\w*|abaix\w+|diminu\w+|mov[ae]\w*|renomei\w+|compr[ae]\w*|pag(?:a|ue|ar)|public\w+|execut\w+|rod(?:a|e|ar)|mud[ae]\w*|troc\w+|configur\w+|compartilh\w+|reserv\w+)\b")
# um "sim" pode autorizar o que ele perguntou
CONFIRMA = re.compile(r"(?:(?:sim|nao|pode|isso|claro|ok|beleza|manda|envia|confirm[ao]|permit[oe]|quero|vai|uhum|aham|por favor|ser|mesmo|mandar|enviar|abrir)(?:\s|$))+")

RECONHECIMENTO = re.compile(r"(?:(?:u?hu[mn]+|uh[ -]?hum|a?ham|aha|hm+|sei|entendi|entendo|saquei|ta|ta bom|ta certo|certo|ok|okay|beleza|isso|isso ai|isso mesmo|sim|e|e mesmo|pois e|legal"
                            r"|show|nossa|verdade|e verdade|exato|claro|ah|ah sim|ah ta|serio|bacana|boa|interessante|sei la)(?:\s|$))+")

# "não, eu quis dizer domingo", "eu quis dizer domingo", "não, eu falei domingo", "na verdade é domingo", "corrigindo: domingo"
_ANTES = r"(?:(?:nao|opa|ops|perai|pera ai|espera|desculpa|calma|ah|ei|para)[ ,.!…]+)*"
CORRECAO = re.compile(rf"^{_ANTES}(?:(?:eu )?(?:quis|queria|quero) dizer|quer dizer|na verdade|corrigindo|corrige|me enganei|errei|falei errado|eu errei)\b[ ,.:]*(?:que )?(?:(?:era|e|foi) )?(?P<novo>.*)$")
CORRECAO_DISSE = re.compile(rf"^(?:nao)[ ]?[,.!]\s*{_ANTES}(?:eu )?(?:falei|disse|pedi)\b[ ,:]*(?:que )?(?:(?:era|e) )?(?P<novo>.*)$")
CORRECAO_CURTA = re.compile(r"^nao[,.!]\s*(?:(?:e|era) )?(?P<novo>.+)$")
# "não, obrigado", "não, deixa": recusas, e não correções
RECUSA = re.compile(r"^(?:obrigad|brigad|valeu|deixa|esquece|para\b|pare\b|chega|cancela|precisa|nao\b|quero\b|pode\b|so isso|e so|era so|tudo bem|ta bom|ta\b|sei\b|espera|eu\b|voce|isso\b|agora nao|assim|foi\b|tem\b|ainda|mais\b)")

COMECA = re.compile(r"^(?:e|ou|mas|tambem|alem disso|com|sem|pra|pro|junto com|so que|de preferencia|as (?:\d|uma|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|meio)|ao meio dia)\b")
QUANDO = re.compile(r"^(?:amanha|hoje|depois d[eao]|antes d[eao]|(?:na |no )?(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)|daqui a|dia \d+|no dia)\b")
NAO_CONTINUA = re.compile(r"^(?:com certeza|com prazer|e sim|e nao|e isso|e so|e ai|e agora|e voce|e entao|mas que|ou seja|e se|com licenca)\b")
DE_NOVO = re.compile(r"\b(?:mais|de novo|outra vez|outr[oa]s?)\b")
PEDE_SIM_OU_NAO = re.compile(r"responda sim ou nao")

MAX_PALAVRAS = 12      # listas como "e verdade" + "e" + "verdade" casam de muitos jeitos: numa frase longa e repetida, a conta dobra a cada palavra

DIAS = {"segunda": "a", "terca": "a", "quarta": "a", "quinta": "a", "sexta": "a", "sabado": "o", "domingo": "o"}
_DIA = r"(?:segunda|terça|terca|quarta|quinta|sexta|s[áa]bado|domingo)(?:-feira| feira)?"
MESMO_VERBO = ("abrirApp", "tocarNoSpotify")        # o verbo da frase anterior serve para outra coisa: "e o Spotify"


def limpo(texto):
    return " ".join(re.sub(r"[.!?,;:…]+", " ", semAcento(texto)).split())


def opcao(voz, chave):
    """voz: o dict "voz" da configuração. Valor torto (texto, negativo) vale o padrão."""
    padrao, valor = PADRAO[chave], (voz or {}).get(chave)
    if isinstance(padrao, bool):
        return padrao if valor is None else bool(valor)
    try:
        return max(0.0, float(valor))
    except (TypeError, ValueError):
        return padrao


def ehPergunta(texto):
    """A fala termina perguntando, ou pede um sim ou não?"""
    texto = (texto or "").rstrip(" \"”')")
    return texto.endswith("?") or bool(PEDE_SIM_OU_NAO.search(semAcento(texto[-60:])))


def emAberto(texto):
    """A frase parou no meio? "abre o", "ligar para", "amanhã às", "hum..." """
    if limpo(texto) in PARAR:                # "para" sozinho é uma ordem, e "espera" também
        return False
    palavras = re.findall(r"[\w]+", texto.lower())
    if not palavras:
        return True
    if RETICENCIAS.search(texto):
        return True
    if palavras[-1] in SOLTAS or palavras == ["é"]:
        return True
    return palavras[-1] in SOLTAS_SEM_PERGUNTA and len(palavras) > 1 and not texto.rstrip().endswith("?")


def age(texto):
    """A frase pede para mexer no PC, guardar ou enviar algo?"""
    try:
        achado = instantaneo.interpretar(texto)
    except Exception:
        achado = None
    if achado:
        return achado[0] != "obterHoraAtual"
    return bool(ACAO.search(semAcento(texto)))


def esperaPara(texto, voz=None, anterior=""):
    """Segundos de silêncio, contados do fim da fala, até dar a frase por terminada. anterior: o pedido de antes, que esta pode completar."""
    acao = opcao(voz, "esperaAcao")
    frase = limpo(texto)
    if not frase:
        return acao
    if frase in PARAR:
        return opcao(voz, "esperaFrase")
    if emAberto(texto) or correcao(texto, perguntou=False) == "":
        return max(acao, opcao(voz, "esperaNoMeio"))
    if age(texto) or CONFIRMA.fullmatch(frase) or not re.search(r"[.!?]\s*$", texto):
        return acao
    if anterior and age(anterior) and (COMECA.match(frase) or QUANDO.match(frase) or correcao(texto, perguntou=False) is not None):
        return acao                          # "e o Spotify", "não, eu quis dizer domingo": completa um pedido que age
    if len(frase.split()) == 1 and not texto.rstrip().endswith("?"):
        return acao
    return opcao(voz, "esperaFrase")


def reconhece(texto):
    """ "uhum", "sei", "entendi": está só acompanhando."""
    frase = limpo(texto)
    return len(frase.split()) <= MAX_PALAVRAS and bool(RECONHECIMENTO.fullmatch(frase))


def correcao(texto, perguntou):
    """O que a pessoa quis dizer no lugar ("" se não disse), ou None se não é uma correção.
    perguntou: ele acabou de perguntar, e "não, domingo" é a resposta."""
    t = " ".join(semAcento(texto).split())
    inteiro = " ".join(texto.split())

    def novo(m):                             # com os acentos e as maiúsculas de quem falou
        dito = inteiro[m.start("novo"):m.end("novo")] if len(inteiro) == len(t) else m["novo"]
        return dito.strip(" .,!?…")
    m = CORRECAO.match(t) or CORRECAO_DISSE.match(t)
    if m:
        # "na verdade" e "quer dizer" também abrem conversa comum: só curtas
        return novo(m) if len(t.split()) <= 14 else None
    m = CORRECAO_CURTA.match(t)
    if m and not perguntou and len(m["novo"].split()) <= 4 and not t.endswith("?") and not RECUSA.match(m["novo"]):
        return novo(m)
    return None


def _minuscula(frase):
    """A transcrição começa cada fala com maiúscula. No meio da frase, só um nome próprio fica com ela."""
    primeira = re.match(r"\w+", frase)
    if primeira and (semAcento(primeira.group()) in SOLTAS or COMECA.match(semAcento(frase)) or QUANDO.match(semAcento(frase))):
        return frase[0].lower() + frase[1:]
    return frase


def juntar(anterior, frase):
    """ "Me lembra de ligar para..." + "A Ana amanhã às nove." -> um pedido só."""
    return f"{anterior.rstrip(' .!?…,;:-–')} {_minuscula(frase.strip())}"


def _separa(frase):
    """ "e o Spotify também" -> "o Spotify" """
    t = re.sub(r"^(?:[Ee] |[Tt]amb[ée]m[ ,]+|[Oo]u )+", "", frase.strip())
    return re.sub(r"[ ,]+tamb[ée]m\W*$", "", t).strip(" .,!?…")


def _comVerbo(anterior, resto):
    """O verbo do comando anterior com outra coisa, se os dois forem comandos exatos do mesmo tipo. Senão, None."""
    antes, verbo = instantaneo.interpretar(anterior, agora=float("inf")), re.match(r"\w+", anterior.strip())
    if not antes or antes[0] not in MESMO_VERBO or not verbo or not resto or ACAO.match(semAcento(resto)):
        return None
    novo = f"{verbo.group()} {resto}"
    depois = instantaneo.interpretar(novo, agora=float("inf"))
    return novo if depois and depois[0] == antes[0] and depois != antes else None


def seguida(anterior, frase):
    """ "abre o Chrome" + "e o Spotify" -> "abre o Spotify".  "e aumenta o volume" -> "aumenta o volume". None se não é outro comando."""
    resto = _separa(frase)
    if resto and instantaneo.interpretar(resto, agora=float("inf")):
        return resto
    return _comVerbo(anterior, resto)


def corrigir(anterior, frase, novo):
    """O pedido com a correção aplicada, quando a troca é certa (um dia da semana por outro, o app, a música).
    Senão, os dois juntos, e o modelo entende. Devolve (pedido, trocou)."""
    dias = re.findall(rf"\b{_DIA}\b", anterior, re.I)
    dia = re.fullmatch(rf"(?:(?:n?[oa]|para|pra|pro) )*{_DIA}", novo, re.I)
    if dia and len(dias) == 1:
        nome = re.search(_DIA, novo, re.I).group().lower()
        genero = DIAS[re.match(r"[a-z]+", semAcento(nome)).group()]

        def trocar(m):
            antes = m["antes"] or ""
            if antes.strip().lower() in ("no", "na"):
                antes = f"n{genero} "
            elif antes.strip().lower() in ("o", "a"):
                antes = f"{genero} "
            return antes + nome
        return re.sub(rf"\b(?P<antes>(?:no|na|o|a) )?{_DIA}\b", trocar, anterior, flags=re.I), True
    comVerbo = _comVerbo(anterior, novo)
    if comVerbo:
        return comVerbo, True
    return f"{anterior.rstrip(' .!?…,;:-–')}. {frase.strip()}", False


def classificar(frase, anterior="", desde=1e9, desdeQueFalou=1e9, sobrepos=False, perguntou=False, respondeu=False, ouviu=False, incompleta=False, voz=None):
    """(situação, o pedido como deve ser entendido, se a correção já foi aplicada nele por regra).
    anterior: o último pedido da pessoa.  desde: segundos entre ele ser entendido e esta fala começar.
    desdeQueFalou: segundos desde a última palavra do agente.  sobrepos: falou por cima dele.
    perguntou: ele tinha acabado de fazer uma pergunta.  respondeu: já começou a responder ao pedido anterior.
    ouviu: ela ouviu essa resposta até o fim.
    incompleta: o pedido anterior tinha parado no meio."""
    if limpo(frase) in PARAR:
        return NORMAL, frase, False
    if sobrepos and opcao(voz, "ignorarUhum") and not perguntou and reconhece(frase):
        return RECONHECE, frase, False
    if anterior and opcao(voz, "entenderCorrecao") and min(desde, desdeQueFalou) <= opcao(voz, "janelaCorrecao"):
        novo = correcao(frase, perguntou)
        if novo:
            return (CORRIGE, *corrigir(anterior, frase, novo))
    if anterior and opcao(voz, "juntarContinuacao") and desde <= opcao(voz, "janelaContinuacao"):
        t = limpo(frase)
        if incompleta:
            return CONTINUA, juntar(anterior, frase), False
        pergunta = frase.rstrip().endswith("?")
        # "e o trânsito?" depois de ele já ter começado a responder é outro assunto
        if not NAO_CONTINUA.match(t) and not perguntou and not (pergunta and respondeu) \
                and (COMECA.match(t) or QUANDO.match(t) and len(t.split()) <= 5 and not pergunta or t.endswith(" tambem")):
            outro = seguida(anterior, frase)
            if not outro and ouviu and not age(anterior):
                return NORMAL, frase, False       # "capital da França?" "Paris." "e da Itália": o cérebro já entende pela conversa
            return (SEGUIDA, outro, True) if outro else (CONTINUA, juntar(anterior, frase), False)
    if emAberto(frase):
        return INCOMPLETA, frase, False
    return NORMAL, frase, False


# ---- o que vai junto da mensagem, para o modelo (as instruções de como responder ficam em skills/wakeUpAndTalk) ----
def nota(situacao, anterior="", frase="", jaFeito=()):
    feito = f" Já foi feito: {'; '.join(jaFeito)}." if jaFeito else ""
    texto = {
        CONTINUA: f"Continuação do pedido anterior: a pessoa disse \"{anterior}\", fez uma pausa e completou com \"{frase}\". É um pedido só.",
        CORRIGE: f"A pessoa corrigiu você: tinha dito \"{anterior}\" e agora disse \"{frase}\". Vale só a versão corrigida."
                 + (f"{feito} Se isso ficou errado com a correção, desfaça ou mude, sem fazer duas vezes." if feito else ""),
        INCOMPLETA: "A frase da pessoa parou no meio. Não faça nada ainda: pergunte, bem curto, só o que falta.",
    }.get(situacao)
    return f"\n# Sobre esta fala\n{texto[:1200]}" if texto else ""
