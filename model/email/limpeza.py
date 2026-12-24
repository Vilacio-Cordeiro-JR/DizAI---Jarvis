"""LIMPEZA — as regras que arrumam a caixa de entrada: cada tipo de e-mail vai para o seu marcador, e a propaganda antiga para a lixeira.
Quem usa: o app E-mail (controller/caixa_email.py) e a skill limpeza_email.

A limpeza completa olha também as pastas, menos Enviados, Rascunhos, Spam e Lixeira. O que sairia de uma pasta que a pessoa fez só vai
quando ela liga aquele grupo.

Sempre em dois passos: simular diz o que seria feito e não muda nada; executar faz exatamente o que a simulação mostrou. O que não cabe
em nenhuma regra fica onde está, e o que tem estrela também. Nada é apagado de vez. Cada limpeza fica registrada, para desfazer.

A escolha é feita aqui no PC, pelo remetente, pelo assunto e pelo que o serviço já sabe (a categoria Promoções do Gmail). As categorias
amplas (model/email/categorias.py) também são regras, e valem depois de todas as outras. Elas entram em dois passos: propor olha as caixas e
conta, aceitar cria as que a pessoa quis. As pastas que ela já tem são reaproveitadas, conta por conta (model/lembrancas/habitos.py). Só ali o modelo Local ajuda, com o domínio e alguns assuntos do que ninguém reconheceu. As regras ficam em dados/limpeza_email.json, e o registro, fechado pelo Windows, em dados/limpeza_feita.json.

O que se aprende com a pessoa fica à vista em aprendido, no mesmo arquivo das regras, e ela apaga quando quiser. São três coisas: um
remetente que ela tirou de uma regra (fica na entrada), uma categoria que ela não quis (não é mais sugerida), e o que ainda falta para
aprender. Nada do que se aprende manda e-mails para a lixeira.

Aqui não se pede permissão: quem chama pela IA é a skill, e é ela que mostra o cartão."""
import json
import re
import threading
import time
import uuid
from collections import Counter

from model import arquivo
from model.email import categorias, cofre, correio
from model.lembrancas import habitos
from model.email.correio_base import ENDERECO, NOMES, Falhou, limpo
from model.texto import semAcento

VER = 500                                      # e-mails por pergunta sobre os marcadores
LOTE = 100                                     # e-mails por pedido ao servidor
MINIMO = 3                                     # com menos e-mails do que isso, a categoria não é proposta
PERGUNTAR = 100                                # remetentes que vão para o modelo Local, os que mais escrevem primeiro
POR_PASTA = 200                                # os e-mails mais novos de cada pasta da pessoa, para ver o que ela guarda ali
PASTAS = 60
APRENDER = 2                                   # sinais iguais até virar uma preferência
POUCOS = 5                                     # remetentes numa limpeza desfeita, para ela ensinar alguma coisa
MAIOR = 20_000                                 # e-mails por limpeza completa: o resto fica para a próxima
REGISTROS = 10                                 # limpezas que dá para desfazer
DIA = 86_400_000
TIPOS = {"propaganda": "propaganda", "verificacao": "códigos e confirmações", "alerta": "alertas de segurança e avisos", "": "",
         **{c: d[1] for c, d in categorias.CATEGORIAS.items()}}
# a primeira que servir vale. A propaganda é a última: um código ou um alerta nunca vai para a lixeira por engano
PADRAO = [
    {"id": "verificacao", "nome": "Verificação", "tipo": "verificacao", "marcador": "Verify", "dias": 0, "remetentes": [], "palavras": []},
    {"id": "universidade", "nome": "Universidade", "tipo": "", "marcador": "University", "dias": 0,
     "remetentes": [".edu", ".edu.br"], "palavras": []},
    {"id": "alerta", "nome": "Alertas", "tipo": "alerta", "marcador": "Alerts", "dias": 0, "remetentes": [], "palavras": []},
    {"id": "propaganda", "nome": "Propaganda", "tipo": "propaganda", "marcador": "Ads", "dias": 30, "remetentes": [], "palavras": []},
]
# assuntos já sem acento
VERIFICACAO = re.compile(
    r"\b(codigo|code|pin|token|senha)\b.{0,25}\b(verifica|seguranca|security|acesso|access|confirma|login|log-in|sign-?in|unic|autentica|authentica|temporari)"
    r"|\b(verification|security|confirmation|login|sign-?in|access|authentication|one-time|2fa)[ -](code|pin|passcode|password|link)\b"
    r"|\b(verifi(que|car|cacao de)|confirm(e|ar|acao de)|validar|valide|ativar|ative)\b.{0,20}\b(e-?mail|conta|cadastro|identidade|endereco)\b"
    r"|\b(verify|confirm|activate|validate)\b.{0,20}\b(e-?mail|account|identity|address)\b"
    r"|\b\d{4,8}\b (is|e) (your|o seu|seu)\b|\b(otp|passcode)\b|\b(redefin\w+|recupera\w+|reset)\b.{0,15}\b(senha|password)\b|\bpassword reset\b")
ALERTA_FORTE = re.compile(
    r"\b(alerta|aviso|alert|notifica\w+) (de |critic\w+ de )?(seguranca|fraude|login|acesso)|\b(security|fraud|critical|login|sign-?in) (alert|notice|warning)"
    r"|\b(nov[oa]|new|recent)\b.{0,15}\b(login|log-in|acesso|sign-?in|dispositivo|device)\b"
    r"|\b(atividade|activity|acesso|tentativa|login|transacao|compra)\b.{0,15}\b(suspeit\w+|incomum|nao reconhecid\w+|nao autorizad\w+)"
    r"|\b(suspicious|unusual|unauthorized)\b.{0,15}\b(activity|login|sign-?in|access)\b"
    r"|\b(sua |your )?(senha|password)\b.{0,15}\b(foi alterada|alterada|was changed|changed)\b")
ALERTA_FRACO = re.compile(r"\balert[as]?\b|\balerts\b|\baviso importante\b|\bwarning\b")
# uma fatura ou um pedido com link de descadastro não é propaganda, e não pode ir para a lixeira
RECIBO = re.compile(
    r"\b(boleto|nota fiscal|nf-?e|comprovante|recibo|invoice|receipt)\b|\b(sua |your )(fatura|bill|passagem|reserva)\b|\bfatura (de|do|digital|fechad|disponivel)"
    r"|\b(pedido|order|compra|reserva|protocolo)\b\D{0,20}\d{4,}"
    r"|\b(pedido|compra|pagamento|reserva|transferencia)\b.{0,12}\b(confirmad|aprovad|realizad|enviad|recebid|entregue|a caminho)"
    r"|\b(order|booking|payment)\b.{0,12}\b(confirm|received|shipped|delivered)")
RESERVADOS = {semAcento(n) for n in NOMES.values()} | {"inbox", "trash", "spam", "junk", "sent", "drafts", "starred", "important", "all mail"}
DOMINIO = re.compile(r"[@.]?(?:[a-z0-9-]+\.)*[a-z0-9-]{2,}")

# O fim de milhares de endereços não é um remetente: "com.br" numa regra mandaria quase tudo para o mesmo lugar. Um nome sozinho (com, org, br)
# é sempre um destes. Os das escolas ficam de fora: ".edu" e ".edu.br" são a regra Universidade, e ali é isso mesmo que se quer.
PUBLICOS = re.compile(
    r"(?!edu$)[a-z0-9-]+"
    r"|(?:com|co|net|org|gov|gob|gouv|govt|mil)\.[a-z]{2}"
    r"|(?:adv|agr|app|art|blog|coop|dev|eco|emp|eng|etc|far|flog|imb|ind|inf|jor|jus|leg|log|med|mp|nom|ong|pro|psc|psi|rec|srv|tec|tmp|tur|tv|vet|wiki)\.br"
    r"|(?:ltd|me|nhs|plc|police)\.uk|(?:go|ne|or)\.(?:jp|kr|th|id|ke|at)|(?:asn|id)\.au|(?:gen|geek|kiwi)\.nz|(?:firm|gen|ind)\.in|(?:in|web)\.th|web\.id")


def _lista(valor):
    partes = re.split(r"[,;\n]", valor) if isinstance(valor, str) else valor if isinstance(valor, list) else []
    return list(dict.fromkeys(x for x in (limpo(p).lower() for p in partes) if x))


def remetentes(valor, publicos=False):
    """publicos: aceita "com.br" também. Só para proteger, onde pegar demais não faz mal."""
    lista = _lista(valor)
    for x in lista:
        if not (ENDERECO.fullmatch(x) or DOMINIO.fullmatch(x) and "." in x):
            raise Falhou(f'"{x[:60]}" não é um endereço nem um domínio, como usp.br')
        if not publicos and PUBLICOS.fullmatch(x.lstrip("@.")):
            raise Falhou(f'"{x}" é o fim de milhares de endereços, e a regra pegaria e-mails demais: escreva o domínio inteiro, como loja.com.br')
    return lista[:200]


def _marcador(valor):
    nome = re.sub(r"\s*/\s*", "/", limpo(valor)).strip("/")
    if len(nome) > 60 or re.search(r'["\\*%~^|<>\[\]]', nome) or "//" in nome:
        raise Falhou("o nome do marcador tem de ter até 60 letras, sem símbolos especiais")
    if semAcento(nome) in RESERVADOS:
        raise Falhou(f'"{nome}" já é uma pasta do serviço: escolha outro nome para o marcador')
    return nome


def _de(endereco, lista):
    """O endereço está na lista? Um domínio vale também para os subdomínios."""
    endereco = endereco.lower()
    dominio = endereco.rpartition("@")[2]
    for x in lista:
        fim = x.lstrip("@.")
        if endereco == x or ("@" not in fim and (dominio == fim or dominio.endswith("." + fim))):
            return True
    return False


def _serve(regra, e, assunto):
    if _de(e["de"], regra["remetentes"]) or any(re.search(rf"(?<!\w){re.escape(semAcento(p))}(?!\w)", assunto) for p in regra["palavras"]):
        return True
    if regra["tipo"] == "propaganda":
        return e["promo"] and not RECIBO.search(assunto)
    if regra["tipo"] == "verificacao":
        return bool(VERIFICACAO.search(assunto))
    if regra["tipo"] == "alerta":              # "alerta de ofertas" é propaganda
        return bool(ALERTA_FORTE.search(assunto) or not e["promo"] and ALERTA_FRACO.search(assunto))
    return False


def _escolher(regras, e, assunto):
    """A regra deste e-mail, ou None. As categorias só valem se nenhuma outra regra servir, e o que a pessoa pôs nelas vale antes do resto."""
    amplas = [r for r in regras if r["tipo"] in categorias.CATEGORIAS]
    achada = next((r for r in regras if r not in amplas and _serve(r, e, assunto)), None) or next((r for r in amplas if _serve(r, e, assunto)), None)
    if achada or not amplas:
        return achada
    c = categorias.categoria(e["de"], assunto)
    return next((r for r in amplas if r["tipo"] == c), None)


def _daConta(regras, conta):
    """As regras ligadas que valem nesta conta, já com o marcador dela."""
    return [{**r, "marcador": r.get("porConta", {}).get(conta, r["marcador"])} for r in regras if r["ligada"] and conta in r.get("contas", [conta])]


class Limpeza:
    def __init__(self, caixa=None):
        self.correio = caixa or correio.atual
        pasta = self.correio.arquivoContas.parent
        self.arquivoRegras, self.arquivoFeitas = pasta / "limpeza_email.json", pasta / "limpeza_feita.json"
        self.aoMudar = lambda: None            # as regras, a simulação ou o registro mudaram
        self._trava, self._rodando = threading.RLock(), threading.Lock()
        self._planos = {}                      # {conta: a última simulação}
        self.proposta = None                   # as categorias que propor achou, até a pessoa responder
        self._pare = threading.Event()
        self.perguntar = None                  # texto -> texto, sempre no modelo deste PC (controlador_ilha.py)
        self.correio.aoRemover = self._esquecerConta

    # ---- regras ----
    def _dados(self):
        try:
            return arquivo.ler(self.arquivoRegras, {"versao": 1, "regras": [{**r, "ligada": True} for r in PADRAO], "proteger": []},
                               lambda d: isinstance(d["regras"], list) and isinstance(d["proteger"], list) and d["versao"] > 0)
        except OSError as erro:
            raise Falhou("não consegui abrir as regras de limpeza agora") from erro

    def _gravar(self, dados, muda=True, avisar=True):
        """Toda mudança que muda o resultado troca a versão: uma simulação feita com as regras de antes não vale mais."""
        try:
            arquivo.gravar(self.arquivoRegras, {**dados, "versao": dados["versao"] + muda}, indent=2)
        except OSError as erro:
            raise Falhou("não consegui salvar as regras de limpeza") from erro
        if avisar:
            self.aoMudar()

    def regras(self):
        return self._dados()["regras"]

    def proteger(self, lista=None):
        """Os remetentes em que a limpeza nunca mexe. Com lista, troca."""
        with self._trava:
            dados = self._dados()
            if lista is not None:
                self._gravar({**dados, "proteger": remetentes(lista, publicos=True)})
                return self._dados()["proteger"]
            return dados["proteger"]

    def acharRegra(self, nome):
        procurado = semAcento(limpo(nome))
        lista = self.regras()
        for serve in (lambda r: r["id"] == procurado or semAcento(r["nome"]) == procurado or semAcento(r["marcador"]) == procurado,
                      lambda r: procurado and (procurado in semAcento(r["nome"]) or semAcento(r["nome"]) in procurado)):
            achada = next((r for r in lista if serve(r)), None)
            if achada:
                return achada
        raise Falhou(f"não há a regra {limpo(nome)[:40]}. As que existem são: {', '.join(r['nome'] for r in lista)}")

    def salvarRegra(self, id=None, **campos):
        """Muda uma regra (só os campos dados) ou cria uma, antes da de propaganda."""
        with self._trava:
            dados = self._dados()
            antiga = next((r for r in dados["regras"] if r["id"] == id), None)
            if id and antiga is None:
                raise Falhou("essa regra não existe mais")
            r = dict(antiga or {"id": uuid.uuid4().hex[:8], "nome": "", "tipo": "", "marcador": "", "dias": 0, "remetentes": [], "palavras": [], "ligada": True})
            if campos.get("nome") is not None:
                r["nome"] = limpo(campos["nome"])[:40]
            if campos.get("marcador") is not None and limpo(campos["marcador"]) != r["marcador"]:       # outro nome vale para todas as contas
                r["marcador"] = _marcador(campos["marcador"])
                r.pop("porConta", None)
                r.pop("contas", None)
            if campos.get("dias") is not None:
                try:
                    r["dias"] = int(str(campos["dias"]).strip() or 0)
                except ValueError:
                    raise Falhou("os dias têm de ser um número") from None
                if not 0 <= r["dias"] <= 3650:
                    raise Falhou("os dias vão de 0 (nunca vai para a lixeira) a 3650")
            if campos.get("remetentes") is not None:
                r["remetentes"] = remetentes(campos["remetentes"])
            if campos.get("palavras") is not None:
                r["palavras"] = _lista(campos["palavras"])[:200]
                if any(len(p) < 3 for p in r["palavras"]):
                    raise Falhou("cada palavra do assunto tem de ter pelo menos 3 letras")
            if campos.get("ligada") is not None:
                r["ligada"] = campos["ligada"] is True
            if not r["nome"]:
                raise Falhou("falta o nome da regra")
            if any(x["id"] != r["id"] and semAcento(x["nome"]) == semAcento(r["nome"]) for x in dados["regras"]):
                raise Falhou(f"já existe uma regra chamada {r['nome']}")
            if not r["marcador"] and not r["dias"]:
                raise Falhou("a regra precisa de um marcador ou de um prazo para a lixeira")
            if antiga:
                novas = [r if x["id"] == r["id"] else x for x in dados["regras"]]
            else:
                fim = next((i for i, x in enumerate(dados["regras"]) if x["tipo"] == "propaganda"), len(dados["regras"]))
                novas = [*dados["regras"][:fim], r, *dados["regras"][fim:]]
            self._gravar({**dados, "regras": novas})
        return r

    def removerRegra(self, id):
        with self._trava:
            dados = self._dados()
            saiu = next((r["tipo"] for r in dados["regras"] if r["id"] == id), "")
            aprendido = [a for a in dados.get("aprendido", []) if a.get("regra") != id]
            if saiu in categorias.CATEGORIAS and dados.get("aprender", True):
                aprendido.append({"tipo": "recusada", "categoria": saiu})
            self._gravar({**dados, "regras": [r for r in dados["regras"] if r["id"] != id], "aprendido": aprendido})

    # ---- o que aprendeu ----
    @staticmethod
    def _ficam(dados):
        return {(a["quem"], a["regra"]) for a in dados.get("aprendido", []) if a["tipo"] == "fica"}

    @staticmethod
    def _pares(itens):
        return {(habitos.quem(i["de"]), i["regraId"]) for i in itens if i.get("regraId")}

    def _sinais(self, conta, tirados, aceitos=(), nestes=()):
        """tirados: {(remetente, regra): vezes} que a pessoa não quis. aceitos: o que ela já deixou passar, e zera a conta. nestes: o que ela
        aceitou agora, junto com o que tirou: aí foi só aquele e-mail, e não o remetente. Devolve o que passou a valer, em frases."""
        with self._trava:
            dados = self._dados()
            if not dados.get("aprender", True):
                return []
            regras = {r["id"] for r in dados["regras"]}
            aprendido = [a for a in dados.get("aprendido", []) if a["tipo"] != "sinal" or (a["quem"], a["regra"]) not in aceitos]
            novos = []
            for (quem, regra), n in tirados.items():
                if regra not in regras or (quem, regra) in nestes or any(a["tipo"] == "fica" and (a["quem"], a["regra"]) == (quem, regra) for a in aprendido):
                    continue
                antes = next((a for a in aprendido if a["tipo"] == "sinal" and (a["quem"], a["regra"]) == (quem, regra)), None)
                if antes:
                    aprendido.remove(antes)
                n += antes["vezes"] if antes else 0
                aprendido.append({"tipo": "fica" if n >= APRENDER else "sinal", "quem": quem, "regra": regra, "vezes": n, "conta": conta})
                novos += aprendido[-1:] if n >= APRENDER else []
            if aprendido != dados.get("aprendido", []):
                self._gravar({**dados, "aprendido": aprendido[-300:]}, muda=bool(novos))
            return [self._frase(a, dados["regras"]) for a in novos]

    @staticmethod
    def _frase(a, regras):
        if a["tipo"] == "recusada":
            return f"Não sugerir a categoria {categorias.CATEGORIAS[a['categoria']][0]}"
        regra = next((r["nome"] for r in regras if r["id"] == a["regra"]), "?")
        if a["tipo"] == "sinal":
            return f"Observando {a['quem']}: você já tirou da regra {regra} uma vez. Na próxima, passa a ficar na entrada"
        return f"Os e-mails de {a['quem']} ficam na entrada, fora da regra {regra}, porque você os tirou {a['vezes']} vezes"

    def aprendido(self):
        """{ligado, lista: [{id, quem, texto, vale, conta}]}. vale False: ainda é só um sinal."""
        dados = self._dados()
        return {"ligado": dados.get("aprender", True), "lista": [
            {"id": "|".join(filter(None, (a["tipo"], a.get("quem"), a.get("regra") or a.get("categoria")))),
             "quem": a.get("quem") or categorias.CATEGORIAS[a["categoria"]][0], "texto": self._frase(a, dados["regras"]), "vale": a["tipo"] != "sinal", "conta": a.get("conta", "")}
            for a in dados.get("aprendido", []) if a["tipo"] != "recusada" or a["categoria"] in categorias.CATEGORIAS]}

    def esquecer(self, ids):
        """Apaga o que foi aprendido, pelo id. None apaga tudo."""
        with self._trava:
            dados, sai = self._dados(), {a["id"] for a in self.aprendido()["lista"] if ids is None or a["id"] in ids}
            if not sai:
                raise Falhou("não há nada aprendido com esse nome")
            self._gravar({**dados, "aprendido": [a for a in dados.get("aprendido", [])
                                                 if "|".join(filter(None, (a["tipo"], a.get("quem"), a.get("regra") or a.get("categoria")))) not in sai]})

    def aprender(self, ligado):
        with self._trava:
            self._gravar({**self._dados(), "aprender": ligado is True})

    # ---- categorias ----
    def _olharPastas(self, conta, dados, regras, aoAndar):
        """O que as pastas da pessoa ensinam nesta conta. Veja habitos.olhar."""
        # Verify, Alerts e Ads têm regra própria. Nada do que está em Ads ensina, para um remetente não ir para a lixeira por engano
        delas = {semAcento(r["marcador"]) for r in regras if r["tipo"] in ("verificacao", "alerta", "propaganda")}
        lista = [p for p in self.correio.pastas(conta) if not p["papel"] and semAcento(p["nome"]) not in delas][:PASTAS]
        ligacao, emails = self._ligacao(conta), {}
        for n, p in enumerate(lista, 1):
            aoAndar(f"Vendo como você organiza: pasta {n} de {len(lista)}")
            try:
                emails[p["nome"]] = ligacao.varrer(p["id"], lambda *_: None, POR_PASTA)
            except Falhou:                     # uma pasta que não abre não impede as outras
                self._parou()
        marcadores = {semAcento(r["marcador"]): r["tipo"] for r in regras if r["tipo"] in categorias.CATEGORIAS}

        def daRegra(e, nome):
            r = _escolher(regras, e, semAcento(limpo(e["assunto"])))
            return bool(r) and semAcento(r["marcador"]) == semAcento(nome)
        return habitos.olhar(emails, daRegra, {n: marcadores[semAcento(n)] for n in emails if semAcento(n) in marcadores})

    def propor(self, contas, aoAndar=lambda texto: None):
        """Olha as pastas que a pessoa já tem e as caixas de entrada, separa em categorias o que nenhuma regra pega, e conta.
        Não muda nada, nem as regras. id da categoria, ou "pasta:nome" para uma pasta dela que não é de nenhuma categoria."""
        self._so_uma()
        try:
            aoAndar, dados = self._andando(aoAndar), self._dados()
            ficam = self._ficam(dados)
            recusadas = {a["categoria"] for a in dados.get("aprendido", []) if a["tipo"] == "recusada"}
            nomes = {semAcento(d[0]): c for c, d in categorias.CATEGORIAS.items()}
            donas = {}
            for r in dados["regras"]:
                c = r["tipo"] if r["tipo"] in categorias.CATEGORIAS else nomes.get(semAcento(r["nome"])) if not r["tipo"] else None
                donas.setdefault(c or f"pasta:{semAcento(r['marcador'])}", r)
            achadas, vistos, com_regra, sobra, erros = {}, 0, 0, {}, []

            def linha(c, nome):
                return achadas.setdefault(c, {"nome": nome, "quantos": 0, "quem": Counter(), "remetentes": [], "pastas": {}, "contas": []})

            def por(c, quem, n=1, nome=""):
                a = linha(c, nome or categorias.CATEGORIAS[c][0])
                a["quantos"] += n
                a["quem"][quem] += n
                return a
            for conta in contas:
                endereco = self.correio.conta(conta)["endereco"]
                try:
                    regras = _daConta(dados["regras"], conta)
                    emails = self._ligacao(conta).varrer("", lambda feitos, total: aoAndar(f"Olhando {endereco}: {feitos} de {total}"))
                    adotadas, guarda = self._olharPastas(conta, dados, regras, aoAndar)
                except Falhou as erro:
                    self._parou()
                    erros.append(f"{endereco}: {erro}")
                    continue
                gavetas = {nome: c for c, nome in adotadas.items()}
                for c, nome in adotadas.items():
                    linha(c, categorias.CATEGORIAS[c][0])["pastas"][conta] = nome
                for e in emails:
                    vistos += 1
                    assunto, dono, quem = semAcento(limpo(e["assunto"])), categorias.dono(e["de"]), habitos.quem(e["de"])
                    if e["estrela"] or _de(e["de"], dados["proteger"]):
                        continue
                    if regra := _escolher(regras, e, assunto):
                        com_regra += (quem, regra["id"]) not in ficam
                    elif quem in guarda:       # vai para onde ela já guarda este remetente
                        nome = guarda[quem]
                        a = por(gavetas.get(nome) or f"pasta:{semAcento(nome)}", quem, nome="" if nome in gavetas else nome)
                        a["remetentes"] += [quem] if quem not in a["remetentes"] else []
                        a["contas"] += [conta] if conta not in a["contas"] else []
                    elif c := categorias.categoria(e["de"], assunto):
                        por(c, dono)
                    elif dono:
                        grupo = sobra.setdefault(dono, {"quantos": 0, "nome": limpo(e["deNome"]), "assuntos": []})
                        grupo["quantos"] += 1
                        if len(grupo["assuntos"]) < 3 and limpo(e["assunto"]) not in grupo["assuntos"]:
                            grupo["assuntos"].append(limpo(e["assunto"]))
            if len(erros) == len(contas):
                raise Falhou("; ".join(erros) or "nenhuma conta foi escolhida")
            muitos = sorted((q for q in sobra if sobra[q]["quantos"] > 1), key=lambda q: -sobra[q]["quantos"])[:PERGUNTAR]
            sem_modelo = 0
            for n in range(0, len(muitos), categorias.LOTE):
                lote = muitos[n:n + categorias.LOTE]
                aoAndar(f"Perguntando ao modelo Local sobre {len(muitos)} remetentes: {n} já foram")
                try:
                    if not self.perguntar:
                        raise OSError
                    escolhidas = categorias.perguntar(self.perguntar, [(q, sobra[q]["nome"], sobra[q]["assuntos"]) for q in lote])
                except Exception:              # desligado, sem memória, ou com um jogo na placa: esses e-mails ficam onde estão
                    sem_modelo = len(muitos) - n
                    break
                for q, c in escolhidas.items():
                    por(c, q, sobra[q]["quantos"])["remetentes"].append(q)
            lista = []
            for c in [*categorias.CATEGORIAS, *sorted(k for k in achadas if k not in categorias.CATEGORIAS)]:
                a, dona = achadas.get(c), donas.get(c)
                if not a or c in recusadas and not dona or dona and not dona["ligada"]:           # desligada ou recusada: foi escolha da pessoa
                    continue
                # numa regra que já existe só faltam os remetentes novos. Uma pasta que já existe não precisa de um mínimo
                if dona and (a["remetentes"] or c in categorias.CATEGORIAS and not dona["tipo"] and a["quantos"]) \
                        or not dona and a["quantos"] >= (1 if a["pastas"] or c.startswith("pasta:") else MINIMO):
                    lista.append({"id": c, "nome": dona["nome"] if dona else a["nome"], "existe": bool(dona), "quantos": a["quantos"],
                                  "quem": [q for q, _ in a["quem"].most_common(4)], "remetentes": a["remetentes"], "pastas": a["pastas"],
                                  "contas": a["contas"], "sua": "" if dona else a["nome"] if c.startswith("pasta:") else ", ".join(dict.fromkeys(a["pastas"].values()))})
            self.proposta = {"id": uuid.uuid4().hex[:8], "contas": list(contas), "vistos": vistos, "comRegra": com_regra,
                             "sobram": vistos - com_regra - sum(x["quantos"] for x in lista), "semModelo": sem_modelo, "erros": erros, "categorias": lista,
                             "recusadas": [categorias.CATEGORIAS[c][0] for c in categorias.CATEGORIAS if c in recusadas and c in achadas and c not in donas]}
            return self.proposta
        finally:
            self._rodando.release()
            self.aoMudar()

    def aceitar(self, id, escolhidas=None, nomes=None):
        """Cria as categorias da proposta como regras (todas, ou só os ids escolhidos). nomes: {id: outro nome}. Nenhum e-mail se move.
        As que ficaram de fora não são mais sugeridas."""
        with self._trava:
            p, dados = self.proposta, self._dados()
            if not p or p["id"] != id:
                raise Falhou("essa sugestão não vale mais: peça outra")
            regras, feitas, recusadas = [dict(r) for r in dados["regras"]], [], []
            for x in p["categorias"]:
                ampla = x["id"] in categorias.CATEGORIAS
                if escolhidas is not None and x["id"] not in escolhidas:
                    recusadas += [x["id"]] if ampla and not x["existe"] else []
                    continue
                nome = limpo((nomes or {}).get(x["id"]) or x["nome"])[:40] if not x["sua"] else x["nome"][:40]
                r = next((r for r in regras if (r["tipo"] == x["id"] if ampla else f"pasta:{semAcento(r['marcador'])}" == x["id"])), None) \
                    or next((r for r in regras if not r["tipo"] and semAcento(r["nome"]) == semAcento(nome)), None)
                if r is None:
                    if any(semAcento(o["nome"]) == semAcento(nome) for o in regras):
                        raise Falhou(f"já existe uma regra chamada {nome}: escolha outro nome")
                    # a pasta que a pessoa já tem fica com o nome que ela deu; só um nome novo precisa ser conferido
                    dela = Counter(x["pastas"].values()).most_common(1)[0][0] if x["pastas"] else "" if ampla else x["nome"]
                    r = {"id": uuid.uuid4().hex[:8], "nome": nome, "tipo": "", "marcador": dela or _marcador(nome), "dias": 0,
                         "remetentes": [], "palavras": [], "ligada": True}
                    if any(q != r["marcador"] for q in x["pastas"].values()):
                        r["porConta"] = {c: q for c, q in x["pastas"].items() if q != r["marcador"]}
                    if not ampla:              # não cria a pasta nas contas que não a têm
                        r["contas"] = x["contas"]
                    regras.append(r)
                elif not ampla and "contas" in r:
                    r["contas"] = list(dict.fromkeys([*r["contas"], *x["contas"]]))
                if ampla:
                    r["tipo"] = x["id"]
                r["remetentes"] = list(dict.fromkeys([*r["remetentes"], *x["remetentes"]]))[:200]
                feitas.append(r)
            if not feitas:
                raise Falhou("nenhuma categoria foi escolhida")
            self.proposta = None
            prontas = {r["tipo"] for r in feitas}
            aprendido = [a for a in dados.get("aprendido", []) if a["tipo"] != "recusada" or a["categoria"] not in {*prontas, *recusadas}]
            if dados.get("aprender", True):
                aprendido += [{"tipo": "recusada", "categoria": c} for c in recusadas]
            self._gravar({**dados, "regras": regras, "aprendido": aprendido})
        return feitas

    def descartar(self):
        self.proposta = None
        self.aoMudar()

    # ---- simular ----
    def _ligacao(self, conta):
        ligacao = self.correio._ligacao(conta)
        if not hasattr(ligacao, "varrer"):
            raise Falhou("a caixa do domínio próprio não tem marcadores, então a limpeza não funciona nela")
        return ligacao

    def parar(self):
        """Para a simulação ou a limpeza que está andando. O que já foi movido fica no registro, e dá para desfazer."""
        self._pare.set()

    def _parou(self):
        if self._pare.is_set():
            raise Falhou("parei, como você pediu")

    def _andando(self, aoAndar):
        self._pare.clear()

        def andar(*onde):
            self._parou()
            aoAndar(*onde)
        return andar

    def simular(self, conta, aoAndar=lambda feitos, total, onde="": None, completa=False):
        """Olha a caixa de entrada, e os marcadores das regras com prazo, e diz para onde cada e-mail iria. Não muda nada.
        completa: olha todas as pastas. O plano ganha grupos [{g, origem, regra, destino, n, sua}]; sua: sai de uma pasta feita pela pessoa."""
        aoAndar = self._andando(aoAndar)
        dados, ligacao, agora = self._dados(), self._ligacao(conta), time.time() * 1000
        regras, ficam = _daConta(dados["regras"], conta), self._ficam(dados)
        pastas = {semAcento(p["nome"]): p["id"] for p in self.correio.pastas(conta) if not p["papel"]}
        vistos, itens, com_estrela, entrada = 0, [], 0, set()

        def por(e, pasta, regra, destino, origem=""):
            itens.append({"i": len(itens), "id": e["id"], "pasta": pasta, "messageId": e["messageId"], "de": limpo(e["de"]), "deNome": limpo(e["deNome"]),
                          "assunto": limpo(e["assunto"])[:200], "data": e["data"], "regra": regra["nome"], "regraId": regra["id"], "destino": destino, "origem": origem})
        for e in ligacao.varrer("", aoAndar):
            vistos += 1
            entrada.add(e["messageId"])
            assunto = semAcento(limpo(e["assunto"]))
            regra = None if _de(e["de"], dados["proteger"]) else _escolher(regras, e, assunto)
            if regra is None or (habitos.quem(e["de"]), regra["id"]) in ficam:
                continue
            if e["estrela"]:
                com_estrela += 1
            elif self._velho(e, regra, agora):
                por(e, "", regra, "")
            elif regra["marcador"]:
                por(e, "", regra, regra["marcador"])
        entrada.discard("")                    # no Gmail um e-mail pode estar na entrada e no marcador: aí vale o que se decidiu na entrada
        extra = self._todas(conta, dados, regras, ficam, ligacao, itens, por, aoAndar, entrada) if completa else {}
        for r in () if completa else regras:   # o que já foi para o marcador e agora passou do prazo
            pasta = pastas.get(semAcento(r["marcador"])) if r["dias"] and r["marcador"] else None
            if pasta:
                for e in ligacao.varrer(pasta, lambda *_: None):
                    if self._velho(e, r, agora) and e["messageId"] not in entrada and not e["estrela"] and not _de(e["de"], dados["proteger"]) \
                            and (habitos.quem(e["de"]), r["id"]) not in ficam:
                        por(e, pasta, r, "")
        if not completa:                       # a completa já olhou, antes de montar os grupos
            extra = self._semGuardados(conta, dados, regras, ligacao, itens)
        plano = {"id": uuid.uuid4().hex[:8], "conta": conta, "versao": dados["versao"], "quando": agora, "vistos": vistos, "estrela": com_estrela,
                 "ficam": vistos - sum(not i["pasta"] for i in itens), "itens": itens,
                 "criar": sorted({i["destino"] for i in itens if i["destino"] and semAcento(i["destino"]) not in pastas}), **extra}
        self._planos[conta] = plano
        self.aoMudar()
        return plano

    @staticmethod
    def _daLimpeza(conta, dados):
        """As pastas que são da limpeza, e não da pessoa: as das regras de fábrica e as que ela criou. Na dúvida, é da pessoa."""
        return {semAcento(r["marcador"]) for r in PADRAO} | {semAcento(n) for n in dados.get("criadas", {}).get(conta, [])}

    def _semGuardados(self, conta, dados, regras, ligacao, itens, suas=()):
        """No Gmail um e-mail pode estar em vários marcadores, e a lixeira o tira de todos. Tira de itens o que iria para lá e está num marcador
        da pessoa, ou de que não deu para saber. O marcador da própria regra não conta: o prazo dele foi ela quem deu. suas: numa limpeza
        completa, as pastas da pessoa, de onde só sai o que ela ligar. Devolve o que o plano ganha."""
        ver, porPasta, ficam = getattr(ligacao, "marcadores", None), {}, {}
        da_limpeza, proprio = self._daLimpeza(conta, dados), {r["id"]: semAcento(r["marcador"]) for r in regras}
        for i in itens if ver else ():
            if not i["destino"] and i["origem"] not in suas:
                porPasta.setdefault(i["pasta"], []).append(i)
        for lista in porPasta.values():
            for n in range(0, len(lista), VER):
                self._parou()
                lote = lista[n:n + VER]
                try:
                    nomes = ver([i["id"] for i in lote])
                except Falhou:
                    nomes = {}
                if nomes is None:              # aqui cada e-mail fica numa pasta só
                    return {"guardados": 0, "semSaber": 0}
                for i in lote:
                    if i["id"] not in nomes:
                        ficam[i["i"]] = "semSaber"
                    elif {semAcento(m) for m in nomes[i["id"]]} - da_limpeza - {proprio[i["regraId"]]}:
                        ficam[i["i"]] = "guardados"
        itens[:] = [i for i in itens if i["i"] not in ficam]
        for n, i in enumerate(itens):
            i["i"] = n
        return {k: sum(v == k for v in ficam.values()) for k in ("guardados", "semSaber")}

    def _todas(self, conta, dados, regras, ficam, ligacao, itens, por, aoAndar, entrada):
        """A parte da limpeza completa que olha as pastas. Põe em itens o que está fora do lugar e devolve o que o plano ganha."""
        lista = [p for p in self.correio.pastas(conta) if p["papel"] in ("", "arquivo")]
        lidas, puladas = {}, []
        for n, p in enumerate(lista, 1):
            try:
                lidas[p["nome"]] = p, ligacao.varrer(p["id"], lambda feitos, total: aoAndar(feitos, total, f"pasta {n} de {len(lista)}, {p['nome']}"))
            except Falhou:                     # uma pasta que não abre não impede as outras
                self._parou()
                puladas.append(p["nome"])
        da_limpeza = self._daLimpeza(conta, dados)
        suas = {nome for nome, (p, _) in lidas.items() if not p["papel"] and semAcento(nome) not in da_limpeza}
        la = {semAcento(nome): {e["messageId"] for e in emails} - {""} for nome, (_, emails) in lidas.items()}
        guardados = set().union(*(la[semAcento(nome)] for nome in suas)) if suas else set()
        marcador = {r["id"]: r["marcador"] for r in regras}
        # no Gmail um e-mail está em vários marcadores, e a lixeira o tira de todos: o que a pessoa guardou numa pasta dela não vai
        for i in itens:
            if not i["destino"] and i["messageId"] in guardados:
                i["destino"] = marcador[i["regraId"]]
        itens[:] = [i for i in itens if i["destino"] or i["messageId"] not in guardados]
        vao = {(i["messageId"], i["destino"]) for i in itens if i["messageId"]}
        for nome, (p, emails) in lidas.items():
            daqui = next((r for r in regras if semAcento(r["marcador"]) == semAcento(nome)), None)
            for e in emails:
                r = _escolher(regras, e, semAcento(limpo(e["assunto"]))) or (daqui if daqui and daqui["dias"] else None)
                if r is None or e["estrela"] or _de(e["de"], dados["proteger"]) or (habitos.quem(e["de"]), r["id"]) in ficam:
                    continue
                destino, m = "" if self._velho(e, r, time.time() * 1000) else r["marcador"], e["messageId"]
                if semAcento(destino) == semAcento(nome) or not destino and not self._velho(e, r, time.time() * 1000):
                    continue                   # já está no lugar
                if m and (not destino and m in entrada and nome not in suas or (m, destino) in vao or (m in la.get(semAcento(destino), ()) if destino else m in guardados and nome not in suas)):
                    continue
                if m:
                    vao.add((m, destino))
                por(e, p["id"], r, destino, nome)
        guardou = self._semGuardados(conta, dados, regras, ligacao, itens, suas)          # o que não se viu pelas pastas: uma que não abriu, por exemplo
        cortado = max(0, len(itens) - MAIOR)
        del itens[MAIOR:]
        grupos = {}
        for i in itens:
            g = grupos.setdefault((i["origem"], i["regra"], i["destino"]), {"g": len(grupos), "origem": i["origem"], "regra": i["regra"], "destino": i["destino"],
                                                                            "n": 0, "sua": i["origem"] in suas})
            g["n"] += 1
            i["g"] = g["g"]
        itens.sort(key=lambda i: i["g"])
        for n, i in enumerate(itens):
            i["i"] = n
        return {"completa": True, "grupos": list(grupos.values()), "pastas": len(lidas), "olhados": sum(len(emails) for _, emails in lidas.values()),
                "puladas": puladas, "cortado": cortado, **guardou}

    @staticmethod
    def _velho(e, regra, agora):
        return bool(regra["dias"] and e["data"] and agora - e["data"] >= regra["dias"] * DIA)      # sem data não se sabe: não vai para a lixeira

    def plano(self, conta):
        """A última simulação, se as regras ainda são as mesmas. None se não há."""
        p = self._planos.get(conta)
        return p if p and p["versao"] == self._dados()["versao"] else None

    @staticmethod
    def sobraram(plano):
        """O que iria para a lixeira e ficou, em frases. "" se nada."""
        frases = []
        for quantos, um, varios in ((plano.get("guardados"), "está também num marcador seu", "estão também num marcador seu"),
                                    (plano.get("semSaber"), "não consegui ver os marcadores dele", "não consegui ver os marcadores deles")):
            if quantos:
                frases.append(f"1 e-mail iria para a lixeira e fica: {um}." if quantos == 1 else f"{quantos} e-mails iriam para a lixeira e ficam: {varios}.")
        return " ".join(frases)

    @staticmethod
    def resumo(itens):
        """[(regra, destino, quantos)]"""
        contagem = {}
        for i in itens:
            contagem[i["regra"], i["destino"]] = contagem.get((i["regra"], i["destino"]), 0) + 1
        return [(r, d, n) for (r, d), n in contagem.items()]

    # ---- fazer e desfazer ----
    def _so_uma(self):
        if not self._rodando.acquire(blocking=False):
            raise Falhou("já há uma limpeza em andamento")

    def executar(self, conta, id, fora=(), aoAndar=lambda feitos, total: None, grupos=None):
        """Faz a simulação id, menos os itens de fora. Devolve {movidos, lixeira, faltaram, erro}.
        grupos: numa limpeza completa, os que vão. None são todos, menos os que saem de pastas da pessoa."""
        self._pare.clear()
        self._so_uma()
        try:
            plano = self.plano(conta)
            if not plano or plano["id"] != id:
                raise Falhou("a simulação não vale mais, porque algo mudou depois dela: simule de novo")
            fora, completa = {int(i) for i in fora}, bool(plano.get("completa"))
            if completa:                       # daqui não se aprende: um grupo desligado não diz nada de cada remetente
                vao = {g["g"] for g in plano["grupos"] if (not g["sua"] if grupos is None else g["g"] in grupos)}
                fora |= {i["i"] for i in plano["itens"] if i["g"] not in vao}
            itens, tirados = [dict(i) for i in plano["itens"] if i["i"] not in fora], [i for i in plano["itens"] if i["i"] in fora]
            if not itens:
                raise Falhou("não há nada para limpar")
            ligacao, ids = self._ligacao(conta), {}
            for destino in dict.fromkeys(i["destino"] for i in itens):
                ids[destino] = ligacao.criarPasta(destino) if destino else self._lixeira(conta)
            novas = [d for d in ids if d in plano["criar"]]
            if novas:                          # a limpeza completa precisa saber quais pastas são da limpeza
                with self._trava:
                    dados = self._dados()
                    criadas = dados.get("criadas", {})
                    self._gravar({**dados, "criadas": {**criadas, conta: sorted({*criadas.get(conta, []), *novas})}}, muda=False, avisar=False)
            self._planos.pop(conta, None)      # um plano só é feito uma vez
            anterior = self.ultima(conta)
            for i in itens:
                i.update(destinoId=ids[i["destino"]], novo=None, foi=False)
            feita = {"id": id, "conta": conta, "quando": time.time() * 1000, "completa": completa, "itens": itens}
            self._registrar(feita)             # antes de mexer: se o PC desligar no meio, ainda dá para desfazer
            erro = self._levar(ligacao, itens, "id", "pasta", "destinoId", aoAndar)
            foram = [i for i in itens if i["foi"]]
            feita["itens"] = [i for i in itens if i.pop("talvez", False) or i["foi"]]       # numa queda, o último lote pode ter ido
            self._registrar(feita)
            self.correio.esquecerListas(conta)
            # o que ficou da limpeza anterior foi aceito: ela não a desfez
            aprendeu = self._sinais(conta, Counter((habitos.quem(i["de"]), i["regraId"]) for i in tirados if i.get("regraId") and not completa),
                                    aceitos=self._pares(anterior["itens"] if anterior else ()), nestes=self._pares(itens))
            return {"aprendeu": aprendeu, "movidos": sum(bool(i["destino"]) for i in foram), "lixeira": sum(not i["destino"] for i in foram),
                    "faltaram": len(itens) - len(foram), "erro": erro}
        finally:
            self._rodando.release()
            self.aoMudar()

    def _lixeira(self, conta):
        achada = next((p["id"] for p in self.correio.pastas(conta) if p["papel"] == "lixeira"), None)
        if not achada:
            raise Falhou("não achei a lixeira desta conta")
        return achada

    def _levar(self, ligacao, itens, campoId, de, para, aoAndar):
        """Move em lotes, marcando "foi" e "novo". Para no primeiro lote que falhar e devolve o erro."""
        grupos = {}
        for i in itens:
            grupos.setdefault((i[de], i[para]), []).append(i)
        feitos = 0
        for (_, destino), grupo in grupos.items():
            for n in range(0, len(grupo), LOTE):
                lote = grupo[n:n + LOTE]
                try:
                    novos = ligacao.moverVarios([i[campoId] for i in lote], destino)
                except Falhou as erro:
                    for i in lote:
                        i["talvez"] = True
                    return str(erro)
                for i in lote:
                    if i[campoId] in novos:
                        i["novo"], i["foi"] = novos[i[campoId]], True
                feitos += len(lote)
                aoAndar(feitos, len(itens))
                if self._pare.is_set() and feitos < len(itens):
                    return "você pediu para parar"
        return ""

    def _feitas(self):
        try:
            fechado = arquivo.ler(self.arquivoFeitas, {"fechado": ""}, lambda d: isinstance(d["fechado"], str))["fechado"]
            return json.loads(cofre.abrir(fechado)) if fechado else []
        except (OSError, ValueError) as erro:
            raise Falhou("não consegui abrir o registro das limpezas") from erro

    def _gravarFeitas(self, lista):
        try:
            arquivo.gravar(self.arquivoFeitas, {"fechado": cofre.fechar(json.dumps(lista, ensure_ascii=False))}, esquecer=True)
        except OSError as erro:
            raise Falhou("não consegui gravar o registro da limpeza, então parei para você não ficar sem o desfazer") from erro

    def _registrar(self, feita):
        with self._trava:
            self._gravarFeitas([*[f for f in self._feitas() if f["id"] != feita["id"]], feita][-REGISTROS:])

    def ultima(self, conta):
        """A última limpeza que ainda dá para desfazer."""
        return next((f for f in reversed(self._feitas()) if f["conta"] == conta and f["itens"]), None)

    def desfazer(self, conta, id, aoAndar=lambda feitos, total: None):
        """Leva de volta o que a limpeza moveu. Devolve {voltaram, faltaram, erro}."""
        self._pare.clear()
        self._so_uma()
        try:
            feita = self.ultima(conta)
            if not feita or feita["id"] != id:
                raise Falhou("essa limpeza já foi desfeita")
            ligacao, itens = self._ligacao(conta), feita["itens"]
            for i in itens:
                i["foi"] = False
            sem = [i for i in itens if not i["novo"] and i["messageId"]]
            for destino in {i["destinoId"] for i in sem}:           # o servidor não disse o id novo: acha pelo Message-ID
                achados = ligacao.acharMensagens(destino, [i["messageId"] for i in sem if i["destinoId"] == destino])
                for i in sem:
                    if i["destinoId"] == destino:
                        i["novo"] = achados.get(i["messageId"])
            com = [{**i, "volta": i["novo"]} for i in itens if i["novo"]]
            erro = self._levar(ligacao, com, "volta", "destinoId", "pasta", aoAndar)
            voltaram = {i["i"] for i in com if i["foi"]}
            # se parou no meio, o resto continua no registro para tentar de novo
            self._registrar({**feita, "itens": [i for i in itens if i["i"] not in voltaram] if erro else []})
            self.correio.esquecerListas(conta)
            quais = self._pares(i for i in com if i["foi"])              # desfazer uma limpeza grande não diz qual remetente incomodou
            aprendeu = self._sinais(conta, Counter(quais)) if len(quais) <= POUCOS and not feita.get("completa") else []
            return {"aprendeu": aprendeu, "voltaram": len(voltaram), "faltaram": len(itens) - len(voltaram), "erro": erro}
        finally:
            self._rodando.release()
            self.aoMudar()

    def _esquecerConta(self, conta):
        self._planos.pop(conta, None)
        self.proposta = None
        try:
            with self._trava:
                self._gravarFeitas([f for f in self._feitas() if f["conta"] != conta])
        except Falhou:
            pass
        self.aoMudar()


atual = Limpeza()
