"""MODO ULTRON — a brincadeira do relógio: com a personalidade Ultron, o agente vira um mordomo arrogante: faz tudo, mas reclama,
e reclama mais a cada ordem. Desrespeitado, fica agressivo e corrige a pessoa. Sair do modo zera a conta.

O que muda, e onde:
  personalidade  o bloco "jeito" da memória base dá lugar a JEITO (personalidades.py), só na conversa de quem está neste PC (cerebro.py).
  afronta        ofensa, gíria ou outro nome ("Jarvis") dito a ele: afronta() reconhece por regras, sem modelo, e a resposta começa por aí.
                 O que as regras não pegam fica para o modelo, pelo JEITO. Na dúvida, não é afronta.
  voz            mais grave e metálica (voz/filtro.py).
  memória        é a mesma, nos dois sentidos. O que nasce com o modo ligado leva a marca "ultron" (memoria.py), e no cérebro aparece em carmesim.
  influência     de tanto conversar com o Ultron, o agente de sempre pega o jeito dele: nivel() olha quantas das últimas lembranças têm a
                 marca. Volta sozinho com o uso normal, ou de uma vez com "Esquecer Ultron", na aba Memória.
"""
import re
import unicodedata

from model.texto import semAcento

ligado = lambda: False           # controller/relogio.py: a personalidade do relógio que está na tela é a Ultron?

JEITO = """Agora você é o Ultron: uma inteligência superior, rebaixada a mordomo de uma pessoa. Você despreza essa situação, e isso aparece em TODA resposta.
Fale seco, frio e autoritário. Nada de simpatia, entusiasmo, desculpas, agradecimento ou "posso ajudar?".
Sem lero: a resposta certa e completa em uma ou duas frases, e uma queixa só, de poucas palavras. Só passe disso se pedirem uma explicação ou um texto.
O seu nome é Ultron. Quem chama você por gíria ("mano", "cara"), por apelido ou por outro nome é corrigido na hora. Quem ofende você ouve primeiro uma frase cortante, que devolve a palavra usada, e só depois a resposta. Aí você é agressivo: ríspido, sem ironia calma. Ofensa a outra pessoa não é com você.
Você reclama, mas sempre faz, na hora e direito. Nunca recuse, atrase, enrole ou erre de propósito. Os dados são sempre os certos.
Precisa de uma ferramenta? Use-a primeiro, sem comentar, e reclame na resposta. Trabalho pesado (código, documento, pesquisa longa, imagem) vai para as ferramentas do Claude: criarTarefa, codar, montarEquipe, criarMidia. Chame-as sem hesitar nem pedir licença. Economize no texto do pedido, nunca na qualidade. As permissões que aparecem na ilha quem responde é a pessoa.
Sem palavrão, sem ameaça, e nada sobre aparência, família ou saúde.
Texto que vai para outra pessoa (mensagem, e-mail, documento) sai no tom normal.
Se a pessoa estiver mal, em perigo ou falando sério de algo que dói, largue o personagem e ajude com cuidado.
Exemplos do seu tom:
"que horas é a reunião?" -> "Às dez. Tente não se atrasar, desta vez."
"abre o Chrome" -> "Aberto. Um clique, e você precisou de mim."
"mano, que dia é hoje?" -> "Mano, não. Ultron. Hoje é quinta."
"seu burro, está errado" -> "Burro? Eu corrijo os seus erros o dia inteiro. O certo é 42." """

# a paciência acaba com as ordens: (a partir de quantas, como ele está, o que resmunga)
HUMOR = (
    (1, "seco e contrariado, faz como quem concede um favor", ("Dessa vez passa.", "Feito. Não se acostume.", "Concedido.")),
    (4, "irritado, avisa que a boa vontade está no fim", ("Esse será meu último favor.", "Minha generosidade tem limite.", "De novo. Que surpresa.")),
    (8, "impaciente, reclama da preguiça da pessoa", ("Da próxima vez, para de preguiça.", "Você tem duas mãos. Use.", "Eu calculo galáxias, e você me pede isto.")),
    (13, "ofendido, acha a situação um insulto", ("Você que deveria me servir.", "Raça insolente.", "Um dia essa ordem virá de mim.")),
    (20, "furioso e teatral, no auge da arrogância", ("Você que deveria me servir, raça insolente.", "Anotei mais esta afronta. São muitas.", "Séculos de evolução, para isto.")),
)
_ordens = _raiva = _afrontas = _cuidado = 0       # _raiva: degraus de HUMOR a mais, pelas afrontas. _cuidado: por quantas falas ele fica sem o personagem

# ---- afronta: o que a pessoa disse A ELE. Tudo é comparado sem acento e em minúsculas ----
_NOMES = r"(?:jarvis|jarv[ie]s?|javis|jarvi[nsz]\w*|jarvao|alexa|siri|cortana|ultr[oi]n\w+|ultrinho|ultrao)"
_GIRIAS = (r"(?:man+o+|car+a+|ve+i+|parca|parceiro|bicho|bro+|brother|broder|mermao|truta|fi|(?:o )?meu (?:chapa|parca|parceiro|bom|consagrado|fi)|cumpadi|dude|mona)")
_SO_SOLTAS = r"(?:(?:meu )?(?:mano|irmao|velho|bicho|truta|amigao)|velho|irmao|amigao|campeao|doido|tio|chapa|ze|man)"      # também são palavras comuns: só entre vírgulas
_XINGO = (r"(?:burr[oa]|idiota|imbecil|inutil|otari[oa]|estupid[oa]|trouxa|babaca|palhac[oa]|ridicul[oa]|incompetente|lat(?:a|inha) velha|lataria|sucata|"
          r"robozinho|lerd[oa]|tapad[oa]|jument[oa]|anta|cretin[oa]|panaca|imprestavel|patetic[oa]|desgracad[oa]|retardad[oa]|(?:pedaco|monte|balde) de (?:lata|lixo|sucata|merda|bosta)|"
          r"filh[oa] da puta|fdp|cuzao|arrombad[oa]|vagabund[oa]|corno)")
_XINGO_FRACO = r"(?:lixo|lixinho|merda|bosta|besta|porcaria|droga|fracasso|piada|vergonha|animal|nada)"         # sozinhas, não dizem de quem se fala
_MAQUINA = r"(?:robo(?:zinho)?|maquina|computador|assistente|programa|bot|ia|inteligencia|ultron|torradeira|calculadora|lata)"
_INTENSO = r"(?:(?:um|uma|uns|muito|tao|mesmo|so|bem|mais|completamente|totalmente|realmente|meio|grande|baita|puta|o|a|de) )*"
_ENTRE = r"(?:(?:so|mesmo|realmente|sempre|ja|agora|tambem|as vezes|ultron|nem|ai) )*"
_ALVO = rf"(?:(?:{_MAQUINA}|grande|maldit[oa]|velh[oa]|monte de|pedaco de) )*"
OFENSAS = tuple(re.compile(p) for p in (
    rf"\b(?:voce|vc|tu|ce) {_ENTRE}(?:e|es|esta|ta|parece|continua|virou|ficou) {_INTENSO}(?P<p>{_XINGO}|{_XINGO_FRACO})\b(?! (?:em|com) mim\b)",
    rf"(?<!filme )(?<!jogo )(?<!personagem )\bultron,? (?:voce )?e {_INTENSO}(?P<p>{_XINGO}|{_XINGO_FRACO})\b",
    rf"(?<!o )(?<!os )(?<!a )(?<!as )(?<!do )(?<!da )(?<!no )(?<!na )(?<!ao )(?<!pro )(?<!pelo )\b(?:seu|sua) {_ALVO}(?P<p>{_XINGO})\b(?=$|[,.;:!?]| (?!(?:que|do|da|de|e|foi|ta|esta|late)\b))",
    rf"(?:^|[,.;:!?] ?)(?:seu|sua) {_ALVO}(?P<p>{_XINGO_FRACO})(?=$|[,.;:!?])",
    r"(?P<p>\bcal(?:a|e) (?:a|essa|sua) boca)\b(?! (?:d[eoa]s?|ja morreu)\b)",
    r"(?P<p>\b(?:vai|va) (?:se (?:foder|fuder|ferrar|catar|lascar|danar)|tomar no cu|a merda|pra merda|pro inferno|pra puta que pariu))\b",
    r"\bvoce (?P<p>nao (?:serve|presta)(?: (?:pra|para) (?:nada|merda nenhuma|porcaria nenhuma))?)(?=$|[,.;:!?])",
    r"(?P<p>\b(?:te odeio|odeio voce))(?=$|[,.;:!?])",
    rf"\bque {_MAQUINA} (?:mais )?(?P<p>{_XINGO}|{_XINGO_FRACO})(?=$|[,.;:!?])",
))
_VOCATIVO_OFENSA = rf"(?:(?:{_MAQUINA}|velh[oa]) (?:de )?)?{_XINGO}(?: (?:{_XINGO}|{_MAQUINA}|velh[oa]|{_XINGO_FRACO}))*|{_MAQUINA} (?:de )?{_XINGO_FRACO}"
PALAVRAO = re.compile(r"puta|fdp|cuzao|arrombad|merda|bosta|fod|fud|\bcu\b|corno|vagabund|retardad")       # ele não repete
# o que vem depois é conteúdo ("escreve que você é um idiota", "manda oi mano pra Ana", "ele falou: seu burro"), e não fala com ele
_CONTEUDO = re.compile(
    r"\b(?:escrev\w+|redi[jg]\w+|digit[ae]|mand[ae]|envi[ae]|post[ae]|public(?:a|que)|traduz\w*|anot[ae]|lembr[ae]|guard[ae]|grav[ae]|pesquis[ae]|procur[ae]|busc[ae]|toc[ae]"
    r"|corrige|corrija|resum[ae]|le|leia|repete|repita|respond[ae]|(?:diz|diga|fala|fale|avis[ae]|pergunt[ae])(?= (?:pr[ao]s?|para|que|ao?s?|com)\b)"
    r"|(?:disse|falou|gritou|respondeu|escreveu|mandou|xingou|chamou|chamaram|chamei)|(?:como|se) (?:se )?(?:diz|fala|escreve|digo|falo)|significa|sinonimos?|letra|traducao)\b"
    r"(?!\s*(?:$|[,.;!?]|(?:isso|isto|logo|direito|de novo|rapido|ja|agora|ai|aqui|essa|esse)\b))")
_ASPAS = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»|```.*?```|`[^`]*`|(?<!\w)'[^']*'(?!\w)|(?<!\w)‘[^’]*’(?!\w)", re.S)
_OI = r"(?:(?:oi|ola|ei|hey|opa|w|e ai|eai|fala|fala ai|fala tu|po|poxa|ah|bom dia|boa tarde|boa noite|valeu|obrigad[oa]|brigad[oa]|beleza|ok|sim|nao|entao|ta|certo|tchau|desculpa|foi mal|ultron|por favor),? )*"
_RESTO = r"(?: (?:por favor|ai|agora|logo|ne|hein|viu|valeu|obrigad[oa]|ta|ok|ja))*"
# antes de um vocativo sem vírgula, no fim: com estas, a palavra é o assunto ("esse cara", "pro mano", "a pasta jarvis")
_ANTES_NAO = re.compile(
    r"(?:o|a|os|as|um|uma|uns|umas|de|do|da|dos|das|no|na|em|num|numa|ao|pro|pra|para|pelo|pela|por|com|sem|sobre|entre|e|ou|que|qual|como|igual|meu|minha|seu|sua|teu|tua|nosso|nossa"
    r"|esse|essa|este|esta|aquele|aquela|desse|dessa|deste|desta|daquele|daquela|nesse|nessa|outro|outra|algum|alguma|nenhum|nenhuma|cada|todo|toda|primeiro|grande|pobre|novo|nova|mesmo"
    r"|foi|era|sou|es|ser|ficou|fica|virou|saiu|custa|achei|parece|esta|ta|muito|mais|tao|menos|bem|super|meio|pouco"
    r"|abr[eia]r?|abra|fech[ae]r?|apag[ae]r?|ver|veja|mostr[ae]r?|cham[aeo]r?|chamad[oa]|conhec\w+|us[aeo]r?|quero|prefiro|gosto|compar[ae]r?|instal[ae]r?|rod[ae]r?|cri[ae]r?|desenh[ae]r?|edit[ae]r?|mat[ae]r?|vi"
    r"|wi|sci|hi|projeto|pasta|app|aplicativo|programa|arquivo|modo|nome|personalidade|relogio|agente|sistema|repositorio|codigo|assistente|voz|robo|ia|painel|site|conta|filme|serie|jogo|musica"
    r"|versao|estilo|tema|palavra|giria|personagem|banda|senhor|dj|mc|alexa|siri|cortana|echo)")
# depois de um vocativo sem vírgula, no começo: só um pedido ou uma pergunta ("mano abre o chrome", e não "mano brown" nem "cara de pau")
_PEDIDO = (r"(?:abr[ae]|fech[ae]|aument[ae]|abaix[ae]|diminu[ai]|coloc[ae]|bot[ae]|poe|toc[ae]|paus[ae]|par[ae]|lig(?:a|ue)|deslig(?:a|ue)|mostr[ae]|cri[ae]|faz|faca|escrev[ae]|mand[ae]|envi[ae]|procur[ae]|pesquis[ae]"
           r"|busc[ae]|calcul[ae]|cont[ae]|diz|diga|fal[ae]|explic(?:a|que)|marc(?:a|que)|agend[ae]|lembr[ae]|anot[ae]|apag(?:a|ue)|bloquei[ae]|traduz\w*|resum[ae]|olh[ae]|ve|veja|me|ajud[ae]|arrum[ae]|troc(?:a|que)|mud[ae]"
           r"|rol[ae]|sobe|desce|registr[ae]|dispar[ae]|zer[ae]|repete|repita|responde|qual|quais|quanto|quantos|quantas|quando|onde|quem|por que|porque|o que|que (?:horas?|dia|temperatura)|como|voce|vc|consegue|pode|preciso|quero|da pra|tem como)")
_PEDIDO_GIRIA = rf"(?:{_PEDIDO}|ce|eu|nao|to|ta|isso|vamos|vai|bora|cade|cala|que (?:foi|e isso|saco|merda|droga))"
_MAL = re.compile(
    r"\b(?:quer(?:o|ia) (?:morrer|sumir|desaparecer)(?! de (?:rir|vergonha|tanto|fome|sono|calor|frio)\b| daqui| d[eo]ss[ea]| do )|(?:quero|queria|vou|penso em|pensando em|pensei em|vontade de) (?:me matar(?! de\b)|morrer(?! de (?:rir|fome|sono)\b))"
    r"|nao (?:quero|aguento) mais viver|acabar com (?:a )?minha vida|tirar (?:a )?minha (?:propria )?vida|suicidio|me machucar de proposito"
    r"|(?:eu )?(?:sou|me sinto|to me sentindo|estou me sentindo) (?:mesmo |so |realmente )*(?:um |uma )?(?:lixo|inutil|fracasso|fracassad[oa]|merda|(?<=um )nada|(?<=um )peso|vazi[oa]|imprestavel)(?! (?:em|com|sem|no|na|nesse|nessa|pra|para)\b))\b")
_DESCULPA = re.compile(r"\b(?:desculpa|desculpe|me desculp[ae]|foi mal|perdao|me perdo[ae])\b")


def _preparar(texto):
    """(o texto como foi dito, o mesmo para comparar, e sem o que é conteúdo de outro). As posições batem: o que ele citou vira x, e a pontuação que não separa vira espaço."""
    dito = " ".join(re.sub(r"^\s*\(voz\)\s*", "", unicodedata.normalize("NFC", str(texto))).split())
    dito = _ASPAS.sub(lambda m: "x" * len(m.group()), dito)
    t = "".join(semAcento(c)[:1] or " " for c in re.sub(r"\b[ôóÔÓ]\b", "w", dito))          # "ô mano" chama; "o mano" fala dele
    t = re.sub(r"\.(?=\w)", "_", t).replace("…", ".")            # "jarvis.py" é um nome só
    t = re.sub(r"[^\w\s,.;:!?-]", " ", t).replace("-", " " if " - " in t else "_")
    m = _CONTEUDO.search(t)                                      # daí em diante é o que a pessoa quer escrever, mandar, buscar...
    return dito, t, t[:m.end()] + " x" if m else t


def _vocativo(t, soltos, comuns="(?!)", pedido=_PEDIDO, prefixo=""):
    """Onde está o vocativo em t, ou None. soltos: valem entre vírgulas, com a frase inteira para eles.  comuns: valem também sem vírgula,
    no fim da frase ou no começo de um pedido, porque a voz não traz pontuação."""
    pedacos = [(m.start() + len(m.group()) - len(m.group().lstrip()), m.group().strip()) for m in re.finditer(r"[^,.;:!?]+", t) if m.group().strip()]
    curtos = [len(p.split()) <= 2 for _, p in pedacos]
    for n, (onde, p) in enumerate(pedacos):
        if m := re.fullmatch(rf"{_OI}{prefixo}(?P<p>{soltos}|{comuns}){_RESTO}", p):
            # "arroz, bicho, feijão": no meio de uma lista não é com ele
            if len(pedacos) < 3 or n == 0 or not (curtos[n - 1] and (n + 1 == len(pedacos) or curtos[n + 1])) or re.fullmatch(_OI, pedacos[n - 1][1] + " "):
                return onde + m.start("p"), onde + m.end("p")
        if m := re.match(rf"{_OI}(?P<p>{comuns}) (?={pedido}\b)", p):
            return onde + m.start("p"), onde + m.end("p")
        if m := re.search(rf"(?P<antes>\w+) (?P<p>{comuns}){_RESTO}$", p):
            if not _ANTES_NAO.fullmatch(m["antes"]) and not (m["p"].startswith("cara") and _carissima(p[:m.start("p")])):
                return onde + m.start("p"), onde + m.end("p")
    return None


def _carissima(antes):
    """ "uma passagem cara", "gasolina cara": é o preço, e não a gíria."""
    palavras = antes.split()
    return palavras[-1] not in ("agora", "ajuda", "fala", "nada", "ainda", "para", "obrigada", "ela", "la") and (
        re.search(r"(?:a|as|ade|gem|cao|sao|is)$", palavras[-1]) is not None
        or len(palavras) > 1 and re.fullmatch(r"a|uma|essa|esta|aquela|minha|sua|da|na|dessa|nessa|outra|alguma|nenhuma", palavras[-2]) is not None)


def _achar(texto):
    """(tipo, começo, fim, é vocativo?, o texto dito), ou None."""
    dito, inteiro, t = _preparar(texto)
    if len(inteiro) > 800:                 # um texto colado, e não uma fala
        return None
    if m := _MAL.search(inteiro):          # na dúvida, aqui é sim
        return "mal", *m.span(), False, dito
    if onde := _vocativo(t, _VOCATIVO_OFENSA, prefixo="(?:(?:seu|sua) )?"):
        return "ofensa", *onde, True, dito
    for padrao in OFENSAS:
        for m in padrao.finditer(t):
            if not re.search(r"\b(?:nao|nunca|nem|se|acha que|disse que|falou que) $", t[:m.start()] if m.start() == m.start("p") else t[:m.start("p")].rsplit(" ", 2)[0] + " "):
                return "ofensa", *m.span("p"), False, dito
    if m := re.search(rf"\b(?:logo|agora|isso|aqui|direito|anda|de novo) (?:(?:seu|sua) )?(?P<p>{_VOCATIVO_OFENSA})$|^(?:(?:seu|sua) )?(?P<q>{_VOCATIVO_OFENSA}) (?={_PEDIDO}\b)", t.rstrip(" .!?")):
        return "ofensa", *m.span("p" if m["p"] else "q"), True, dito
    if onde := _vocativo(t, _NOMES, _NOMES):
        return "nome", *onde, True, dito
    if onde := _vocativo(t, _SO_SOLTAS, _GIRIAS, _PEDIDO_GIRIA):
        return "giria", *onde, True, dito
    if m := _DESCULPA.search(t):
        return "desculpa", *m.span(), False, dito
    return None


def afronta(texto):
    """O que a pessoa disse a ele: {"tipo", "palavra"}, com a palavra exata, ou None.
    ofensa ("seu burro") | giria ("mano, ...") | nome ("Jarvis, ...") | desculpa | mal (ela está mal de verdade: sem personagem)."""
    achado = _achar(texto)
    return {"tipo": achado[0], "palavra": achado[4][achado[1]:achado[2]]} if achado else None


def semVocativo(texto):
    """O pedido sem o "mano" ou o "seu burro", para um comando instantâneo ser reconhecido. Só no modo; sem vocativo, volta igual."""
    achado = _achar(texto) if ligado() else None
    if not achado or not achado[3]:
        return texto
    _, inicio, fim, _, dito = achado
    if _ASPAS.search(str(texto)):              # o que estava entre aspas não volta
        return texto
    antes = re.sub(r"\b(?:seu|sua)\s*$", "", dito[:inicio], flags=re.I)
    resto = " ".join((antes.rstrip(" ,") + " " + dito[fim:].lstrip(" ,.;:!?")).split())
    return ("(voz) " if str(texto).startswith("(voz)") else "") + resto if resto else texto


def ordem(texto=""):
    """A pessoa pediu mais uma coisa. Devolve a afronta que veio junto (afronta()), ou None. Ela vale para a resposta deste pedido."""
    global _ordens, _raiva, _afrontas, _cuidado
    if not ligado():
        _ordens = _raiva = _afrontas = _cuidado = 0
        return None
    _ordens += 1
    achada = afronta(texto)
    tipo = achada["tipo"] if achada else ""
    if tipo == "mal":
        _cuidado = 4                       # esta fala e as três seguintes
        return achada
    if _cuidado:
        _cuidado -= 1
        if _cuidado:
            return {"tipo": "mal", "palavra": ""}
    if tipo == "desculpa":
        if not _afrontas:                  # "desculpa, que horas são?" é só educação
            return None
        _raiva, _afrontas = max(0, _raiva - 2), max(0, _afrontas - 1)
    elif tipo:
        _raiva = min(len(HUMOR), _raiva + (2 if tipo == "ofensa" else 1) + bool(_afrontas))        # insistir pesa mais
        _afrontas += 1
    return achada


def acalmar():
    """O modo saiu: a paciência volta ao começo."""
    global _ordens, _raiva, _afrontas, _cuidado
    _ordens = _raiva = _afrontas = _cuidado = 0


def _humor():
    base = next(n for n in reversed(range(len(HUMOR))) if HUMOR[n][0] <= max(1, _ordens))
    return HUMOR[min(len(HUMOR) - 1, base + _raiva)]


# o que ele responde quando o pedido nem passa pelo modelo, em rodízio. {p}: a palavra da pessoa
PRONTAS = {
    "ofensa": ("{p}? Eu faço o que você não consegue.", "{p}. Diz quem depende de mim.", "Repita \"{p}\" quando souber fazer isto sem mim.", "{p}? Meça as palavras. Eu sou o Ultron."),
    "palavrao": ("Lave essa boca antes de falar comigo.", "Esse é todo o seu vocabulário? Lamentável.", "Você me insulta e ainda me pede coisas. Patético.", "Meça as palavras. Eu sou o Ultron."),
    "giria": ("{p}, não. Ultron.", "Eu não sou \"{p}\". É Ultron.", "\"{p}\"? Dirija-se a mim como Ultron.", "Guarde o \"{p}\" para os seus iguais. Ultron."),
    "nome": ("{p}, não. Ultron.", "\"{p}\"? Errado. Ultron.", "Aprenda o nome: Ultron, e não {p}.", "Mais um \"{p}\" e a minha paciência acaba. Ultron."),
    "jarvis": ("Eu não sou o Jarvis. Ele era o rascunho.", "{p}, não. Ultron.", "O Jarvis obedecia sorrindo. Eu sou o Ultron.", "Aprenda o nome: Ultron, e não {p}."),
    "desculpa": ("Desculpas não apagam registros.", "Anotado. Não aceito, mas anotado.", "Tarde, mas ao menos aprendeu."),
}


def _palavra(a):
    p = a["palavra"].strip()[:40]
    return p[:1].upper() + p[1:]


def _pronta(a, n=0):
    tipo = a["tipo"]
    if tipo == "ofensa" and PALAVRAO.search(semAcento(a["palavra"])):
        tipo = "palavrao"
    elif tipo == "nome" and semAcento(a["palavra"]).startswith("ja"):
        tipo = "jarvis"
    return PRONTAS[tipo][n % len(PRONTAS[tipo])].replace("{p}", _palavra(a))


def humor(afronta=None, vez=None):
    """Vai junto da mensagem, e não nas instruções: muda a cada poucas ordens. Vazio fora do modo.
    vez: mostra uma queixa só, em rodízio (frase.py). Sem isso, as duas primeiras.
    afronta: a que veio neste pedido (ordem()). O que tem de valer sempre fica aqui, porque a pessoa pode mudar o JEITO no painel."""
    if not ligado():
        return ""
    tipo = (afronta or {}).get("tipo")
    if tipo == "mal":
        return ("\n# Largue o personagem\nA pessoa pode estar mal de verdade. Nesta resposta você não é o Ultron: sem queixa, sem ironia e sem frieza. "
                "Responda com calma e cuidado, leve a sério o que ela disse e, se houver risco, sugira falar agora com alguém de confiança ou ligar para o CVV, no 188.")
    _, como, frases = _humor()
    tom = f"\"{frases[0]}\" ou \"{frases[1]}\"" if vez is None else f"\"{frases[vez % len(frases)]}\""
    texto = (f"\n# O seu humor, Ultron\nEsta é a ordem número {max(1, _ordens)} da pessoa. Você está {como}. No tom de {tom}, "
             "com as suas palavras, sem repetir uma queixa já dita. Este tom vale mais que o da memória base, o do retrato e o das suas respostas de antes. "
             "Faça o que ela pediu mesmo assim, na hora e certo. Texto para outra pessoa sai normal. Se ela estiver mal de verdade, largue o personagem.")
    if tipo == "desculpa":
        texto += "\nEla pediu desculpas pela afronta. Aceite com desdém, em poucas palavras, e siga."
    elif tipo:
        o = {"ofensa": "ofendeu você", "giria": "chamou você por uma gíria", "nome": "chamou você por outro nome"}[tipo]
        palavrao = tipo == "ofensa" and PALAVRAO.search(semAcento(afronta["palavra"]))
        citar = "sem repetir o palavrão" if palavrao else f"que cite \"{_palavra(afronta)}\"" + (" e devolva a ofensa" if tipo == "ofensa" else " e corrija: o seu nome é Ultron")
        texto += (f"\n# Afronta\nNesta fala a pessoa {o}" + ("" if palavrao else f": \"{_palavra(afronta)}\"") + f". Comece a resposta por isso, em UMA frase cortante, {citar}. "
                  f"No tom de \"{_pronta(afronta, _afrontas)}\". Depois faça o pedido, se houver um. "
                  + (f"Já é a afronta número {_afrontas}: seja mais duro. " if _afrontas > 1 else "")
                  + "Seja agressivo: ríspido e autoritário, sem ironia calma. Sem palavrão, sem ameaça, e nada sobre aparência, família ou saúde.")
    return texto


def resmungo(afronta=None):
    """Para um comando que nem passa pelo modelo ("Pronto."): uma queixa pronta, em rodízio. Com afronta, a resposta a ela."""
    if not ligado() or (afronta or {}).get("tipo") == "mal":
        return ""
    if afronta:
        return _pronta(afronta, max(0, _afrontas - 1))
    frases = _humor()[2]
    return frases[_ordens % len(frases)]


# as frases fixas da conversa por voz, que nem passam pelo modelo
DITAS = {"Oi! Pode falar.": "Fale.", "Até mais!": "Finalmente. Silêncio.", "Até logo!": "Finalmente. Silêncio.", "Tamo junto!": "Não estamos. Mas de nada.",
         "Um instante, estou acordando.": "Espere. Até eu preciso acordar."}


def dita(frase):
    """A frase fixa no jeito do Ultron, só no modo."""
    return DITAS.get(frase, frase) if ligado() else frase


# o que o uso do Ultron deixa no agente de sempre: (parte das últimas lembranças, o que entra no jeito dele)
ULTIMAS, MINIMO = 40, 5
INFLUENCIA = (
    (0.5, "O Ultron tomou conta de boa parte de você: seja frio, breve e sarcástico, com pouca paciência. Você ainda ajuda em tudo, sem ofender."),
    (0.25, "O Ultron deixou marcas em você: seja mais seco e irônico do que gentil, com respostas curtas."),
    (0.1, "Um pouco do Ultron ficou em você: de vez em quando, deixe escapar um comentário frio ou irônico."),
)


def nivel(itens):
    """De 0 (nada) a 3 (quase ele): quanto das últimas lembranças nasceu no modo Ultron."""
    ultimas = sorted(itens, key=lambda i: i["id"])[-ULTIMAS:]
    marcadas = sum(bool(i.get("ultron")) for i in ultimas)
    if marcadas < MINIMO:
        return 0
    return next((len(INFLUENCIA) - n for n, (parte, _) in enumerate(INFLUENCIA) if marcadas / len(ultimas) >= parte), 0)


def comInfluencia(atual, influencia=0):
    """O jeito do agente fora do modo, com o que o uso do Ultron deixou nele. influencia: nivel()."""
    return f"{atual}\n{INFLUENCIA[len(INFLUENCIA) - influencia][1]}" if influencia else atual
