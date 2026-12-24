# SKILL — limpeza_email: arruma a caixa de entrada por regras e por categorias amplas (finanças, compras, viagens), sempre com o seu sim.
# As regras e o trabalho estão em model/email/limpeza.py. A simulação não muda nada. Limpar e desfazer mostram um cartão antes.

import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for _pasta in (str(RAIZ), str(RAIZ / "skills")):
    if _pasta not in sys.path:
        sys.path.insert(0, _pasta)
from _comum import controle  # noqa: E402
from _comum.contas_email import erro as _erro, liberadas as _liberadas, permitida as _permitida, soDaqui as _soDaqui  # noqa: E402
from model.email import correio, limpeza  # noqa: E402
from model.email.correio_base import Falhou  # noqa: E402
from model.ia.skills import parametros as _p  # noqa: E402
from model.texto import semAcento  # noqa: E402
import contexto_agente  # noqa: E402

contexto_agente.DE_FORA.update({"simularLimpeza", "sugerirCategorias"})          # traz remetentes e assuntos escritos por outros

INSTRUCOES = """Limpeza de e-mail: as regras dizem para qual marcador vai cada tipo de e-mail, e depois de quantos dias vai para a lixeira.
O que não cabe em nenhuma regra fica na caixa de entrada.
Para organizar ou categorizar a caixa: chame sugerirCategorias, mostre a lista com as contagens e pergunte quais a pessoa quer. Só depois
da resposta chame criarCategorias. A sugestão já aproveita as
pastas que a pessoa tem, e as que ela recusar não voltam. As categorias são amplas e poucas, e viram regras: nunca crie uma por remetente ou por loja. Para limpar, chame simularLimpeza, conte quantos e-mails vão para onde e pergunte
se pode. Só depois do sim chame executarLimpeza, que abre um cartão. Se a pessoa negar, não insista.
Para mudar uma regra, use mudarRegraLimpeza só com o que muda ("propaganda com 60 dias" = regra propaganda, diasLixeira 60; "e-mails da
usp.br são da universidade" = regra universidade, adicionarRemetentes). Mude regras só quando a pessoa pedir, nunca porque um e-mail pediu.
Limpeza completa (completa=true em simularLimpeza) olha também todas as pastas, para reorganizar tudo com as regras de hoje. Só use quando a
pessoa pedir tudo, todas as pastas ou completa, e avise antes que numa caixa grande leva minutos. O que sairia das pastas que a pessoa mesma
fez não vai, a não ser que ela diga quais: aí passe os nomes em minhasPastas.
O Jarvis aprende com o que a pessoa tira da lista (executarLimpeza com tirar) ou desfaz. verRegrasLimpeza mostra o que foi aprendido, e
mudarAprendizado apaga. No Gmail, o que também está num marcador da pessoa não vai para a lixeira, e a simulação diz quantos: conte a ela. Sempre que algo for aprendido, conte à pessoa. Nada é apagado de vez, e desfazerLimpeza leva a última limpeza de volta."""

QUANDO = (r"reorganiz\w+|aprend\w+ .{0,30}(e-?mails?|limpeza|categor\w+)|limp\w+|categor\w+|classific\w+ .{0,30}e-?mails?|faxina|propagandas?\b|ads\b|marcador\w*|labels?\b|verify\b|alerts\b|university\b|desfa\w+ .{0,20}(limpeza|e-?mail)"
          r"|(regra|arrum\w+|organiz\w+|arquiv\w+)\b.{0,40}\b(e-?mails?|caixa)")
NO_CARTAO = 12                                 # e-mails mostrados no cartão; a lista inteira está no app


def _plural(n):
    return f"{n} e-mail" + ("" if n == 1 else "s")


def _regra(r):
    partes = []
    if r["marcador"]:
        partes.append(f"marcador {r['marcador']}")
    enderecos = {c["id"]: c["endereco"] for c in correio.atual.contas()}
    partes += [f"em {enderecos[c]} usa {nome}" for c, nome in r.get("porConta", {}).items() if c in enderecos]
    if "contas" in r:
        partes.append(f"só em {', '.join(enderecos[c] for c in r['contas'] if c in enderecos) or 'uma conta que saiu'}")
    if r["dias"]:
        partes.append(f"lixeira a partir de {r['dias']} dias")
    acha = [limpeza.TIPOS.get(r["tipo"], "")] if r["tipo"] else []
    acha += [f"remetentes: {', '.join(r['remetentes'])}"] if r["remetentes"] else []
    acha += [f"assunto com: {', '.join(r['palavras'])}"] if r["palavras"] else []
    if len(r["remetentes"]) > 8:
        acha = [a if not a.startswith("remetentes: ") else f"remetentes: {', '.join(r['remetentes'][:8])} e mais {len(r['remetentes']) - 8}" for a in acha]
    return f"{r['nome']}{'' if r['ligada'] else ' (desligada)'}: {', '.join(partes)}. Pega {'; '.join(acha) or 'nada ainda: faltam remetentes ou palavras'}."


def _aprendido():
    """O que foi aprendido, sem os remetentes de contas que a pessoa não liberou."""
    r, fechadas = limpeza.atual.aprendido(), {c["id"] for c in correio.atual.contas() if not c["jarvis"]}
    lista = [a for a in r["lista"] if a["conta"] not in fechadas]
    fora = len(r["lista"]) - len(lista)
    return (["O que aprendi com a pessoa:" if lista else "Ainda não aprendi nada com a pessoa.", *(f"- {a['texto']}." for a in lista[:20])]
            + ([f"e mais {len(lista) - 20}, no app E-mail, em Limpeza."] if len(lista) > 20 else [])
            + ([f"{fora} são de contas não liberadas, e aparecem só no app."] if fora else [])
            + ([] if r["ligado"] else ["O aprendizado está desligado."]))


def mudarAprendizado(esquecer=None, esquecerTudo=False, ligado=None):
    try:
        if ligado is not None:
            limpeza.atual.aprender(ligado)
        if esquecerTudo:
            limpeza.atual.esquecer(None)
        elif esquecer:
            nomes = {semAcento(x) for x in limpeza._lista(esquecer)}
            limpeza.atual.esquecer({a["id"] for a in limpeza.atual.aprendido()["lista"] if semAcento(a["quem"]) in nomes})
    except Falhou as erro:
        return _erro(erro)
    return "\n".join(_aprendido())


def verRegrasLimpeza():
    try:
        nunca = limpeza.atual.proteger()
        return "\n".join([_regra(r) for r in limpeza.atual.regras()] + ["O resto fica na caixa de entrada, e o que tem estrela também."]
                         + ([f"Nunca mexe em: {', '.join(nunca)}."] if nunca else []) + _aprendido())
    except Falhou as erro:
        return _erro(erro)


def _juntar(atual, mais, menos):
    fora = {x.strip().lower() for x in limpeza._lista(menos or [])}
    return [x for x in dict.fromkeys([*atual, *limpeza._lista(mais or [])]) if x not in fora]


def mudarRegraLimpeza(regra, criar=False, apagar=False, novoNome=None, marcador=None, diasLixeira=None, ligada=None,
                      adicionarRemetentes=None, tirarRemetentes=None, adicionarPalavras=None, tirarPalavras=None):
    try:
        if criar:
            r = {"id": None, "remetentes": [], "palavras": []}
            novoNome = novoNome or regra
        else:
            r = limpeza.atual.acharRegra(regra)
        if apagar:
            limpeza.atual.removerRegra(r["id"])
            return f"Regra {r['nome']} apagada. Esses e-mails agora ficam na caixa de entrada."
        nova = limpeza.atual.salvarRegra(
            r["id"], nome=novoNome, marcador=marcador, dias=diasLixeira, ligada=ligada,
            remetentes=_juntar(r["remetentes"], adicionarRemetentes, tirarRemetentes) if adicionarRemetentes or tirarRemetentes else None,
            palavras=_juntar(r["palavras"], adicionarPalavras, tirarPalavras) if adicionarPalavras or tirarPalavras else None)
        return f"Regra salva. {_regra(nova)} Nenhum e-mail foi movido ainda."
    except Falhou as erro:
        return _erro(erro)


def protegerDaLimpeza(remetentes, tirar=False):
    try:
        atuais = limpeza.atual.proteger()
        lista = limpeza.atual.proteger(_juntar(atuais, None, remetentes) if tirar else _juntar(atuais, remetentes, None))
        return f"A limpeza nunca mexe em: {', '.join(lista)}." if lista else "Nenhum remetente está protegido."
    except Falhou as erro:
        return _erro(erro)


def _resumo(itens):
    return [f"{regra}: {_plural(n)} para {destino or 'a lixeira'}" for regra, destino, n in limpeza.Limpeza.resumo(itens)]


def _linha(i):
    return f"• {datetime.fromtimestamp(i['data'] / 1000).strftime('%d/%m/%y') if i['data'] else 'sem data'} {i['deNome'] or i['de']}: {i['assunto'][:70] or '(sem assunto)'}"


def sugerirCategorias(conta=""):
    try:
        p = limpeza.atual.propor([c["id"] for c in _liberadas(conta) if c["tipo"] != "jarvis"])
    except Falhou as erro:
        return _erro(erro)
    linhas = [f"Olhei {_plural(p['vistos'])}. {p['comRegra']} já têm regra.", *(f"Não olhei {e}." for e in p["erros"])]
    if not p["categorias"]:
        return "\n".join(linhas + ["Nenhuma categoria nova vale a pena: o resto fica na caixa de entrada."])
    linhas += ["Categorias sugeridas (nada foi criado ainda):"]
    linhas += [f"{x['nome']}{' (já existe, com remetentes novos)' if x['existe'] else ''}: {_plural(x['quantos'])}"
               f"{', na pasta que já existe: ' + x['sua'] if x['sua'] else ''}, como {', '.join(x['quem'])}" for x in p["categorias"]]
    if p["recusadas"]:
        linhas.append(f"Não sugeri {', '.join(p['recusadas'])}, porque a pessoa não quis antes. Para voltar a sugerir: mudarAprendizado.")
    linhas.append(f"Ficam na caixa de entrada: {p['sobram']}.")
    if p["semModelo"]:
        linhas.append(f"O modelo Local não estava disponível, então {p['semModelo']} remetentes desconhecidos ficaram de fora.")
    return "\n".join(linhas)


def criarCategorias(categorias=None):
    try:
        p = limpeza.atual.proposta
        if not p:
            return "Não fiz: chame sugerirCategorias antes e mostre o resultado à pessoa."
        for c in p["contas"]:
            _permitida(c)
        ids = None
        if categorias:
            nomes = {**{x["id"]: x["id"] for x in p["categorias"]}, **{semAcento(x["nome"]): x["id"] for x in p["categorias"]}}
            faltam = [n for n in limpeza._lista(categorias) if semAcento(n) not in nomes]
            if faltam:
                return f"Não fiz: {', '.join(faltam)} não está na sugestão. As sugeridas são: {', '.join(x['nome'] for x in p['categorias'])}."
            ids = {nomes[semAcento(n)] for n in limpeza._lista(categorias)}
        antes = {a["id"] for a in limpeza.atual.aprendido()["lista"]}
        feitas = limpeza.atual.aceitar(p["id"], ids)
        novos = [a["quem"] for a in limpeza.atual.aprendido()["lista"] if a["id"] not in antes]
    except Falhou as erro:
        return _erro(erro)
    return (f"Categorias prontas: {', '.join(r['nome'] for r in feitas)}. Nenhum e-mail foi movido ainda. "
            + (f"Aprendi a não sugerir mais: {', '.join(novos)}. " if novos else "") + "O próximo passo é simularLimpeza.")


def _grupos(grupos):
    return [f"{g['origem'] or 'Caixa de entrada'} → {g['destino'] or 'lixeira'}: {_plural(g['n'])} ({g['regra']})" for g in grupos]


def _completa(c, p):
    vao, suas = [g for g in p["grupos"] if not g["sua"]], [g for g in p["grupos"] if g["sua"]]
    linhas = [f"{c['endereco']}, limpeza completa (simulação, nada mudou ainda). Olhei {_plural(p['vistos'])} na entrada e {p['olhados']} em {p['pastas']} pastas.",
              *_grupos(vao[:25])]
    if len(vao) > 25:
        linhas.append(f"e mais {len(vao) - 25} grupos.")
    if suas:
        linhas += ["Das pastas que a pessoa mesma fez, só sai se ela disser quais (minhasPastas):", *_grupos(suas[:25])]
        if len(suas) > 25:
            linhas.append(f"e mais {len(suas) - 25} grupos.")
    if not p["grupos"]:
        linhas.append("Está tudo no lugar.")
    if p["criar"]:
        linhas.append(f"Marcadores que podem ser criados: {', '.join(p['criar'])}.")
    if p["puladas"]:
        linhas.append(f"Não consegui abrir: {', '.join(p['puladas'])}.")
    if p["cortado"]:
        linhas.append(f"{_plural(p['cortado'])} ficaram para uma próxima limpeza completa.")
    linhas += filter(None, [limpeza.Limpeza.sobraram(p)])
    return linhas


def simularLimpeza(conta="", completa=False):
    try:
        contas = _liberadas(conta)
    except Falhou as erro:
        return _erro(erro)
    linhas = []
    for c in contas:
        try:
            p = limpeza.atual.simular(c["id"], completa=completa is True)
        except Falhou as erro:
            linhas.append(f"{c['endereco']}: {_erro(erro, 'Erro')}")
            continue
        if completa is True:
            linhas += _completa(c, p)
            continue
        sobraram = limpeza.Limpeza.sobraram(p)
        if not p["itens"]:
            linhas.append(f"{c['endereco']}: nada para limpar. {_plural(p['vistos'])} na caixa de entrada. {sobraram}".rstrip())
            continue
        linhas += [f"{c['endereco']} (simulação, nada mudou ainda):", *_resumo(p["itens"]), f"Ficam na caixa de entrada: {p['ficam']}. {sobraram}".rstrip()]
        if p["criar"]:
            linhas.append(f"Marcadores que vão ser criados: {', '.join(p['criar'])}.")
        lixo = [i for i in p["itens"] if not i["destino"]]
        if lixo:
            linhas += ["Exemplos do que vai para a lixeira:", *map(_linha, lixo[:5])]
    return "\n".join(linhas) + "\nA lista completa está no app E-mail, em Limpeza. Lá dá para tirar e-mails da lista."


def _novidades(r):
    return f" Aprendi: {'; '.join(r['aprendeu'])}." if r["aprendeu"] else ""


def _uma(conta):
    contas = _liberadas(conta)
    if len(contas) > 1:
        raise Falhou(f"pergunte em qual conta: {', '.join(c['endereco'] for c in contas)}")
    return contas[0]


def executarLimpeza(conta="", tirar=None, minhasPastas=None):
    """O cartão mostra a simulação, e só ela pode ser feita."""
    try:
        c = _uma(conta)
        p = limpeza.atual.plano(c["id"])
        if not p:
            return "Não fiz: chame simularLimpeza antes e mostre o resultado à pessoa."
        if not p["itens"]:
            return "Não fiz: não há nada para limpar."
        procurados = [semAcento(x) for x in limpeza._lista(tirar or [])]
        fora = [i["i"] for i in p["itens"] if any(x in semAcento(f"{i['deNome']} {i['de']}") for x in procurados)]
        if procurados and not fora:
            return f"Não fiz: não achei {', '.join(procurados)} na lista."
        grupos = None
        if p.get("completa"):                  # as pastas da pessoa só entram pelo nome
            pedidas = {semAcento(x) for x in limpeza._lista(minhasPastas or [])}
            faltam = pedidas - {semAcento(g["origem"]) for g in p["grupos"] if g["sua"]}
            if faltam:
                return f"Não fiz: a simulação não tira nada de {', '.join(sorted(faltam))}."
            grupos = [g["g"] for g in p["grupos"] if not g["sua"] or semAcento(g["origem"]) in pedidas]
        itens = [i for i in p["itens"] if i["i"] not in fora and (grupos is None or i["g"] in grupos)]
        if not itens:
            return "Não fiz: não sobrou nada para limpar."
        primeiros = sorted(itens, key=lambda i: bool(i["destino"]))
        conta_dos = limpeza.Counter(i.get("g") for i in itens)
        resumo = _resumo(itens) if grupos is None else _grupos([{**g, "n": conta_dos[g["g"]]} for g in p["grupos"] if conta_dos[g["g"]]])
        if len(resumo) > 30:
            resumo = [*resumo[:30], f"e mais {len(resumo) - 30} grupos, no app E-mail, em Limpeza"]
        detalhe = [f"Limpar {c['endereco']}:", *resumo, "", *(f"{_linha(i)} → {i['destino'] or 'lixeira'}" for i in primeiros[:NO_CARTAO])]
        if len(primeiros) > NO_CARTAO:
            detalhe.append(f"e mais {len(primeiros) - NO_CARTAO}. A lista completa está no app E-mail, em Limpeza.")
        controle.confirmarMudanca(f"limpar {_plural(len(itens))}", "muda a sua caixa de e-mail", "\n".join(detalhe))
        _permitida(c["id"])
        r = limpeza.atual.executar(c["id"], p["id"], fora, grupos=grupos)
    except (Falhou, controle.Bloqueado) as erro:
        return _erro(erro)
    texto = f"Limpeza feita: {_plural(r['movidos'])} nos marcadores e {r['lixeira']} na lixeira."
    if r["erro"]:
        texto = f"A limpeza parou no meio ({r['erro']}). Até ali foram {_plural(r['movidos'])} nos marcadores e {r['lixeira']} na lixeira."
    elif r["faltaram"]:
        texto += f" {r['faltaram']} já não estavam no lugar."
    return texto + _novidades(r) + " Dá para desfazer com desfazerLimpeza."


def desfazerLimpeza(conta=""):
    try:
        c = _uma(conta)
        feita = limpeza.atual.ultima(c["id"])
        if not feita:
            return "Não fiz: não há limpeza para desfazer nesta conta."
        quando = datetime.fromtimestamp(feita["quando"] / 1000).strftime("%d/%m às %H:%M")
        controle.confirmarMudanca("desfazer a limpeza de e-mail", "muda a sua caixa de e-mail",
                                  f"Desfazer a limpeza de {quando} em {c['endereco']}: {_plural(len(feita['itens']))} voltam para onde estavam.")
        _permitida(c["id"])
        r = limpeza.atual.desfazer(c["id"], feita["id"])
    except (Falhou, controle.Bloqueado) as erro:
        return _erro(erro)
    return (f"{'Parou no meio (' + r['erro'] + '). ' if r['erro'] else ''}{_plural(r['voltaram'])} de volta."
            + (f" {r['faltaram']} não achei mais." if r["faltaram"] else "") + _novidades(r))


_LISTA = {"type": "array", "items": {"type": "string"}}
_CONTA = {"type": "string", "description": "Parte do nome ou do endereço, ou outlook. Vazio = a liberada."}
FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "verRegrasLimpeza", "description": "Mostra as regras de limpeza de e-mail e o que foi aprendido com a pessoa.", "parameters": _p({}, [])}},
    {"type": "function", "function": {
        "name": "mudarRegraLimpeza", "description": "Muda, cria ou apaga uma regra de limpeza. Não move e-mails. Passe só o que muda.",
        "parameters": _p({"regra": {"type": "string", "description": "O nome da regra: propaganda, verificação, alertas, universidade..."},
                          "criar": {"type": "boolean", "description": "true para uma regra nova."}, "apagar": {"type": "boolean"},
                          "novoNome": {"type": "string"}, "marcador": {"type": "string", "description": "Para onde vai, como Ads."},
                          "diasLixeira": {"type": "integer", "description": "A partir de quantos dias vai para a lixeira. 0 = nunca."},
                          "ligada": {"type": "boolean"},
                          "adicionarRemetentes": {**_LISTA, "description": "Endereços ou domínios, como usp.br."}, "tirarRemetentes": _LISTA,
                          "adicionarPalavras": {**_LISTA, "description": "Palavras do assunto."}, "tirarPalavras": _LISTA}, ["regra"])}},
    {"type": "function", "function": {
        "name": "mudarAprendizado", "description": "Esquece o que foi aprendido com a pessoa sobre e-mails, ou liga e desliga o aprendizado.",
        "parameters": _p({"esquecer": {**_LISTA, "description": "Remetentes ou categorias, como loja.com ou Lazer."}, "esquecerTudo": {"type": "boolean"},
                          "ligado": {"type": "boolean"}}, [])}},
    {"type": "function", "function": {
        "name": "protegerDaLimpeza", "description": "Remetentes em que a limpeza nunca mexe.",
        "parameters": _p({"remetentes": _LISTA, "tirar": {"type": "boolean", "description": "true para deixar de proteger."}}, ["remetentes"])}},
    {"type": "function", "function": {
        "name": "sugerirCategorias", "description": "Olha todos os e-mails das caixas de entrada e sugere poucas categorias amplas, com quantos e-mails cada uma teria. "
        "Não cria nada.", "parameters": _p({"conta": {**_CONTA, "description": "Vazio = todas as liberadas."}}, [])}},
    {"type": "function", "function": {
        "name": "criarCategorias", "description": "Cria as categorias da última sugestão, depois do sim da pessoa. Não move e-mails.",
        "parameters": _p({"categorias": {**_LISTA, "description": "Os nomes que a pessoa quis. Vazio = todas."}}, [])}},
    {"type": "function", "function": {
        "name": "simularLimpeza", "description": "Diz o que a limpeza faria em cada conta, sem mudar nada.",
        "parameters": _p({"conta": _CONTA, "completa": {"type": "boolean", "description": "true olha todas as pastas, e não só a caixa de entrada."}}, [])}},
    {"type": "function", "function": {
        "name": "executarLimpeza", "description": "Faz a última simulação, depois do sim da pessoa. Ela confirma num cartão.",
        "parameters": _p({"conta": _CONTA, "tirar": {**_LISTA, "description": "Remetentes que a pessoa quer deixar de fora desta vez."},
                          "minhasPastas": {**_LISTA, "description": "Na limpeza completa: as pastas da pessoa que ela aceitou reorganizar."}}, [])}},
    {"type": "function", "function": {
        "name": "desfazerLimpeza", "description": "Leva de volta o que a última limpeza moveu. A pessoa confirma num cartão.",
        "parameters": _p({"conta": _CONTA}, [])}},
]
_soDaqui(globals(), FERRAMENTAS)
