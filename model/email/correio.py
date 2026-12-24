"""CORREIO — as contas de e-mail da pessoa, num lugar só. Quem usa: o app E-mail (controller/caixa_email.py) e a skill email.

As contas ficam em dados/contas_email.json, com a senha fechada pelo Windows (cofre.py). Cada e-mail listado ganha um número curto
(#12), que vale enquanto o agente está aberto. Os rascunhos ficam neste PC, em dados/rascunhos_email.json.

Para o app abrir na hora, o começo de cada pasta já vista (quem, quando, assunto) e o menu de pastas ficam em dados/cache_email.json,
fechados pelo Windows como as senhas. O texto dos e-mails abertos fica só na memória. Remover a conta apaga o que era dela.

Aqui não se pede permissão: quem chama pela IA é a skill, e é ela que mostra o cartão."""
import importlib.util
import json
import re
import threading
import time
import uuid
from pathlib import Path

from model import arquivo
from model.email import cofre
from model.email.correio_base import ENDERECO, NOMES, Falhou, SemResposta, limpo
from model.email.correio_imap import SERVICOS, Imap
from model.email.correio_jarvis import Jarvis, endereco as enderecoDaCaixa
from model.email.correio_microsoft import Microsoft
from model.texto import semAcento

RAIZ = Path(__file__).resolve().parents[2]
DADOS = RAIZ / "dados"
TIPOS = {"imap": Imap, "microsoft": Microsoft, "jarvis": Jarvis}
# partes dos nomes que as pessoas e os serviços usam
APELIDOS = {"favorit": "estrela", "estrela": "estrela", "starred": "estrela", "sinalizad": "estrela", "adiad": "adiados", "snoozed": "adiados",
            "enviad": "enviados", "sent": "enviados", "compra": "compras", "purchases": "compras", "important": "importantes", "draft": "rascunhos",
            "rascunho": "rascunhos", "all mail": "todos", "todos": "todos", "arquivad": "arquivo", "archive": "arquivo", "junk": "spam",
            "lixo eletronico": "spam", "trash": "lixeira", "excluid": "lixeira", "lixeira": "lixeira"}
SO_AQUI = {"segredo"}                          # campos que nunca saem deste módulo
PASTAS_GUARDADAS, TEXTOS_GUARDADOS = 80, 100
GRAVAR_EM = 10                                 # segundos: o app não escreve no disco a cada clique
RECENTE = 30                                   # segundos em que uma lista pode vir com o estado de antes de marcar ou mover
INCERTO = "Não dá para saber se este e-mail saiu. Veja os Enviados antes de mandar de novo."
EXECUTAVEIS = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".pif", ".msp", ".scf", ".xll", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
               ".lnk", ".url", ".reg", ".jar", ".cpl", ".msc", ".dll", ".iso", ".img", ".vhd", ".vhdx", ".chm", ".py", ".pyw", ".appx", ".msix"}


def enderecos(valor):
    lista = re.split(r"[,;]", valor) if isinstance(valor, str) else valor
    if not isinstance(lista, list):
        raise Falhou("os destinatários têm de ser uma lista de endereços")
    limpos = list(dict.fromkeys(x for x in (str(x).strip() for x in lista) if x))
    for x in limpos:
        if not ENDERECO.fullmatch(x):
            raise Falhou(f'"{limpo(x)[:80]}" não é um endereço de e-mail')
    return limpos


def _documentos():
    """A skill documentos: ela sabe onde fica Documentos\\Jarvis e que nomes o Windows aceita."""
    spec = importlib.util.spec_from_file_location("correio_documentos", RAIZ / "skills" / "documentos" / "skill.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class Correio:
    def __init__(self, pasta=DADOS):
        self.arquivoContas, self.arquivoRascunhos = Path(pasta) / "contas_email.json", Path(pasta) / "rascunhos_email.json"
        self.aoMudar = lambda oQue, **dados: None      # "contas", "rascunhos" ou "caixa" (n, e lido ou fora): o app atualiza a tela
        self.aoRemover = lambda conta: None            # uma conta saiu do app
        self._trava = threading.RLock()
        self.arquivoCache = Path(pasta) / "cache_email.json"
        self._ligacoes, self._numeros, self._vistos = {}, {}, []
        self._cache, self._gravador = None, None       # {"listas": {"conta|pasta": {itens, mais, naoLidos}}, "pastas": {conta: [...]}}
        self._textos, self._mexidos = {}, {}           # {n: e-mail aberto}, {(conta, pasta, id): (quando, lido ou None se saiu)}
        self._enviando = set()

    # ---- contas ----
    def _contas(self):
        try:
            return arquivo.ler(self.arquivoContas, {"contas": []}, lambda d: isinstance(d["contas"], list))["contas"]
        except OSError as erro:
            raise Falhou("não consegui abrir a lista de contas agora") from erro

    def _gravarContas(self, contas):
        try:                                   # esquecer: a cópia .bak não fica com a senha de uma conta removida
            arquivo.gravar(self.arquivoContas, {"contas": contas}, indent=2, esquecer=True)
        except OSError as erro:
            raise Falhou("não consegui salvar a lista de contas") from erro

    def contas(self):
        return [{k: v for k, v in c.items() if k not in SO_AQUI} for c in self._contas()]

    def conta(self, id):
        achada = next((c for c in self._contas() if c["id"] == id), None)
        if achada is None:
            raise Falhou("essa conta não está mais no app E-mail")
        return achada

    def adicionar(self, dados, segredo):
        """Confere se a conta abre antes de guardar. Ela começa sem permissão para o Jarvis."""
        tipo, segredo = dados.get("tipo"), str(segredo or "").strip()
        if tipo not in TIPOS:
            raise Falhou("tipo de conta desconhecido")
        if not segredo:
            raise Falhou("falta a senha de app" if tipo == "imap" else "falta o token")
        conta = {"id": uuid.uuid4().hex[:8], "tipo": tipo, "nome": limpo(dados.get("nome"))[:60], "endereco": "", "jarvis": False, "nuvem": False}
        if tipo == "imap":
            servico = dados.get("servico")
            conta["endereco"] = (enderecos(str(dados.get("endereco") or "")) or [""])[0]
            conta["servico"] = servico if servico in SERVICOS else "outro"
            if conta["servico"] == "outro":
                conta.update(imap=str(dados.get("imap") or "").strip(), smtp=str(dados.get("smtp") or "").strip(),
                             portaSmtp=465 if str(dados.get("portaSmtp")) == "465" else 587)
            else:
                segredo = segredo.replace(" ", "")          # o Google mostra a senha de app em grupos de 4
        elif tipo == "microsoft":
            conta["app"] = str(dados.get("app") or "")
        else:
            conta["url"] = enderecoDaCaixa(dados.get("url") or "")
            conta["endereco"] = (enderecos(str(dados.get("endereco") or "")) or [""])[0]
        trocado = []
        ligacao = TIPOS[tipo](conta, segredo, trocado.append)
        conta["endereco"] = ligacao.conferir() or conta["endereco"]
        if not conta["endereco"]:
            raise Falhou("falta o endereço de e-mail")
        try:
            conta["segredo"] = cofre.fechar(trocado[-1] if trocado else segredo)
        except OSError as erro:
            raise Falhou(str(erro)) from erro
        with self._trava:
            contas = self._contas()
            if any(c["endereco"].lower() == conta["endereco"].lower() for c in contas):
                raise Falhou(f"{conta['endereco']} já está no app")
            self._gravarContas([*contas, conta])
        self.aoMudar("contas")
        return conta["endereco"]

    def remover(self, id):
        """Tira a conta deste PC. Nada muda no serviço de e-mail."""
        with self._trava:
            self._gravarContas([c for c in self._contas() if c["id"] != id])
            ligacao = self._ligacoes.pop(id, None)
            guardado = self._guardado()
            guardado["pastas"].pop(id, None)
            for chave in [c for c in guardado["listas"] if c.startswith(f"{id}|")]:
                del guardado["listas"][chave]
            self._textos = {n: e for n, e in self._textos.items() if e["conta"] != id}
            self.gravarCache()
        self.aoRemover(id)
        if hasattr(ligacao, "fechar"):
            threading.Thread(target=ligacao.fechar, daemon=True).start()
        self.aoMudar("contas")

    def permitir(self, id, **campos):
        with self._trava:
            contas = self._contas()
            for c in contas:
                if c["id"] == id:
                    c.update({k: v is True for k, v in campos.items() if k in ("jarvis", "nuvem")})
            self._gravarContas(contas)
        self.aoMudar("contas")

    def _guardarSegredo(self, id, segredo):
        with self._trava:
            contas = self._contas()
            for c in contas:
                if c["id"] == id:
                    c["segredo"] = cofre.fechar(segredo)
            self._gravarContas(contas)

    def _ligacao(self, id):
        with self._trava:
            conta = self.conta(id)
            if id not in self._ligacoes:
                try:
                    segredo = cofre.abrir(conta["segredo"])
                except (OSError, ValueError) as erro:
                    raise Falhou(f"não consegui abrir a senha de {conta['endereco']}: remova a conta e adicione de novo") from erro
                self._ligacoes[id] = TIPOS[conta["tipo"]](conta, segredo, lambda s: self._guardarSegredo(id, s))
            return self._ligacoes[id]

    # ---- o que fica guardado para abrir na hora ----
    def _guardado(self):
        with self._trava:
            if self._cache is None:
                try:
                    fechado = arquivo.ler(self.arquivoCache, {"fechado": ""}, lambda d: isinstance(d["fechado"], str))["fechado"]
                    lido = json.loads(cofre.abrir(fechado)) if fechado else {}
                    self._cache = {"listas": dict(lido.get("listas", {})), "pastas": dict(lido.get("pastas", {}))}
                except (OSError, ValueError, TypeError, AttributeError):        # é só um atalho: sem ele, busca no serviço
                    self._cache = {"listas": {}, "pastas": {}}
            return self._cache

    def _guardar(self, onde, conta, chave, valor):
        with self._trava:
            grupo = self._guardado()[onde]
            if conta not in self._ligacoes or grupo.get(chave) == valor:        # a conta pode ter sido removida no meio
                return
            grupo.pop(chave, None)
            grupo[chave] = valor
            while len(grupo) > PASTAS_GUARDADAS:
                del grupo[next(iter(grupo))]
            self._agendar()

    def _agendar(self):
        if self._gravador is None:
            self._gravador = threading.Timer(GRAVAR_EM, self.gravarCache)
            self._gravador.daemon = True
            self._gravador.start()

    def gravarCache(self):
        with self._trava:
            if self._gravador:
                self._gravador.cancel()
            self._gravador = None
            if self._cache is None or not self.arquivoCache.parent.is_dir():
                return
            texto = json.dumps(self._cache, ensure_ascii=False)
        try:
            arquivo.gravar(self.arquivoCache, {"fechado": cofre.fechar(texto)}, esquecer=True)
        except OSError:
            pass

    def _mexeu(self, v, lido=None):
        """lido None: saiu da pasta. Vale também para a lista guardada."""
        with self._trava:
            self._mexidos = {k: x for k, x in self._mexidos.items() if time.monotonic() - x[0] < RECENTE}
            self._mexidos[v["conta"], v["pasta"], v["id"]] = (time.monotonic(), lido)
            lista = self._guardado()["listas"].get(f"{v['conta']}|{v['pasta']}")
            if lista:
                lista["itens"] = self._atualizados(v["conta"], v["pasta"], lista["itens"])
                self._agendar()

    def _atualizados(self, conta, pasta, itens):
        novos = []
        for i in itens:
            quando, lido = self._mexidos.get((conta, pasta, i["id"]), (0, i["lido"]))
            if time.monotonic() - quando >= RECENTE and quando:
                lido = i["lido"]
            if lido is not None:
                novos.append({**i, "lido": lido})
        return novos

    def guardada(self, conta, pasta=""):
        """A lista como estava da última vez, sem falar com o serviço. None se nunca foi vista."""
        self.conta(conta)
        r = self._guardado()["listas"].get(f"{conta}|{pasta or ''}")
        return {**r, "itens": self._mostrados(conta, str(pasta or ""), r["itens"])} if r else None

    def esquecerListas(self, conta):
        """Muita coisa mudou de lugar de uma vez: as listas guardadas não valem mais."""
        with self._trava:
            listas = self._guardado()["listas"]
            for chave in [c for c in listas if c.startswith(f"{conta}|")]:
                del listas[chave]
            self._agendar()
        self.aoMudar("limpeza", conta=conta)

    def pastasGuardadas(self, conta):
        return self._guardado()["pastas"].get(conta)

    # ---- pastas ----
    def pastas(self, conta):
        """[{id, papel, nome, naoLidos}], na ordem do menu. naoLidos None: ainda não contado, veja contarPastas."""
        ordem = list(NOMES)
        lista = [{**p, "nome": NOMES.get(p["papel"]) or limpo(p["nome"])[:120]} for p in self._ligacao(conta).pastas()]
        lista.sort(key=lambda p: (ordem.index(p["papel"]) if p["papel"] else len(ordem), semAcento(p["nome"])))
        antes = {p["id"]: p["naoLidos"] for p in self.pastasGuardadas(conta) or ()}
        self._guardar("pastas", conta, conta, [{**p, "naoLidos": antes.get(p["id"]) if p["naoLidos"] is None else p["naoLidos"]} for p in lista])
        return lista

    def contarPastas(self, conta, lista):
        """No IMAP os números são outra pergunta: vêm depois, para o menu não esperar."""
        ligacao, contadas = self._ligacao(conta), []
        contar = getattr(ligacao, "contar", None)
        varias = ligacao.contarVarias() if contar and hasattr(ligacao, "contarVarias") else None
        for p in lista:
            if p["naoLidos"] is None and contar:
                try:
                    p = {**p, "naoLidos": contar(p["id"], p["papel"], *([varias] if varias else []))}
                except SemResposta:
                    raise
                except Falhou:                # uma pasta que não abre não esconde as outras
                    p = {**p, "naoLidos": 0}
            contadas.append(p)
        self._guardar("pastas", conta, conta, contadas)
        return contadas

    def contarPasta(self, conta, pasta):
        n = self._ligacao(conta).contar(pasta, self.pasta(conta, pasta)["papel"])
        self._guardar("pastas", conta, conta, [{**p, "naoLidos": n} if p["id"] == pasta else p for p in self.pastasGuardadas(conta) or ()])
        return n

    def acharPasta(self, conta, nome):
        """A pasta pelo nome que a pessoa usa ("spam", "enviados", "Clientes"). Vazio é a caixa de entrada."""
        procurado = semAcento(limpo(nome)).strip()
        if procurado in ("", "entrada", "inbox", NOMES["entrada"].lower()):
            return ""
        lista = self.pastasGuardadas(conta) or self.pastas(conta)
        papel = next((p for a, p in APELIDOS.items() if a in procurado), procurado)
        for serve in (lambda p: semAcento(p["nome"]) == procurado, lambda p: p["papel"] == papel, lambda p: procurado in semAcento(p["nome"])):
            achada = next((p for p in lista if serve(p)), None)
            if achada:
                return achada["id"]
        raise Falhou(f"não há a pasta {limpo(nome)[:60]}. As que existem são: {', '.join(p['nome'] for p in lista[:60])}")

    def pasta(self, conta, id):
        """{papel, nome} de uma pasta já vista."""
        if not id:
            return {"papel": "entrada", "nome": NOMES["entrada"]}
        return next((p for p in self.pastasGuardadas(conta) or () if p["id"] == id), {"papel": "", "nome": "outra pasta"})

    # ---- e-mails ----
    def _numero(self, conta, pasta, item):
        chave = (conta, pasta, item["id"])
        with self._trava:
            if chave not in self._numeros:
                self._vistos.append(None)
                self._numeros[chave] = len(self._vistos)
            n = self._numeros[chave]
            self._vistos[n - 1] = {"conta": conta, "pasta": pasta, "id": item["id"], "de": limpo(item["de"]), "assunto": limpo(item["assunto"])}
        return n

    def visto(self, n):
        """O que se sabe de um e-mail já listado: {conta, pasta, id, de, assunto}."""
        try:
            n = int(n)
            if n < 1:
                raise IndexError
            return self._vistos[n - 1]
        except (IndexError, ValueError, TypeError):
            raise Falhou(f"não conheço o e-mail #{limpo(n)[:20]}: liste de novo") from None

    def listar(self, conta, busca="", soNaoLidos=False, limite=30, mais="", pasta="", app=False):
        """app: guarda o começo da pasta para a próxima vez, e naoLidos pode vir None (veja contarPasta)."""
        pasta, busca = str(pasta or ""), limpo(busca)[:200]
        r = self._ligacao(conta).listar(busca, bool(soNaoLidos), max(1, min(int(limite), 50)), str(mais or ""), pasta, not app)
        with self._trava:
            crus = self._atualizados(conta, pasta, r["itens"])
        if app and not (busca or soNaoLidos or mais):
            self._guardar("listas", conta, f"{conta}|{pasta}", {"itens": crus, "mais": r["mais"], "naoLidos": r["naoLidos"]})
        return {"itens": self._mostrados(conta, pasta, crus), "mais": r["mais"], "naoLidos": r["naoLidos"]}

    def _mostrados(self, conta, pasta, itens):
        return [{**{k: v for k, v in i.items() if k != "id"}, "de": limpo(i["de"]), "deNome": limpo(i["deNome"]),
                  "para": limpo(i.get("para"))[:200], "assunto": limpo(i["assunto"]), "conta": conta, "n": self._numero(conta, pasta, i)} for i in itens]

    def lido(self, n):
        """O e-mail, se já foi aberto agora há pouco."""
        self.visto(n)
        return self._textos.get(int(n))

    def ler(self, n):
        v = self.visto(n)
        if self.lido(n):
            return dict(self.lido(n))
        e = self._ligacao(v["conta"]).ler(v["id"])
        limpos = {k: limpo(e.get(k)) for k in ("de", "deNome", "para", "responderPara", "assunto")}
        r = {**e, **limpos, "n": int(n), "conta": v["conta"], "papel": self.pasta(v["conta"], v["pasta"])["papel"],
             "anexos": [{**a, "nome": limpo(a["nome"]) or "anexo", "a": i + 1} for i, a in enumerate(e["anexos"])]}
        with self._trava:                      # um rascunho do serviço pode mudar: esse é sempre lido de novo
            if r["papel"] != "rascunhos" and v["conta"] in self._ligacoes:
                self._textos[int(n)] = r
                while len(self._textos) > TEXTOS_GUARDADOS:
                    del self._textos[next(iter(self._textos))]
        return dict(r)

    def marcar(self, n, lido):
        v = self.visto(n)
        self._ligacao(v["conta"]).marcar(v["id"], bool(lido))
        self._mexeu(v, bool(lido))
        self.aoMudar("caixa", n=int(n), lido=bool(lido))

    def mover(self, n, destino):
        if destino not in ("arquivo", "lixeira"):
            raise Falhou("só dá para arquivar ou mandar para a lixeira")
        v = self.visto(n)
        papel = self.pasta(v["conta"], v["pasta"])["papel"]
        if destino == "arquivo" and papel != "entrada":
            raise Falhou("só dá para arquivar o que está na caixa de entrada")
        if papel == destino:
            raise Falhou("este e-mail já está na lixeira")
        self._ligacao(v["conta"]).mover(v["id"], destino)
        self._mexeu(v)
        self.aoMudar("caixa", n=int(n), fora=True)

    def salvarAnexo(self, n, a):
        """Salva em Documentos\\Jarvis\\Anexos, sem abrir. Devolve o caminho."""
        v, anexos = self.visto(n), self.ler(n)["anexos"]
        achado = next((x for x in anexos if str(x["a"]) == str(a)), None)
        if achado is None:
            raise Falhou(f"o e-mail #{n} não tem o anexo {limpo(a)[:20]}")
        nome = achado["nome"].replace("\\", "/").rpartition("/")[2].rstrip(". ")
        final = Path(nome).suffix.lower()
        limpa = re.sub(r"[^\w.]", "", final)[:12]                      # como vai para o disco: "nota.e-xe" viraria nota.exe
        if final in EXECUTAVEIS or limpa in EXECUTAVEIS:
            raise Falhou(f"{nome} é um programa ou atalho, e pode ser perigoso")
        dados = self._ligacao(v["conta"]).anexo(v["id"], achado["id"])
        documentos = _documentos()
        pasta, base, i = documentos._pasta() / "Anexos", documentos._nome(Path(nome).stem), 1
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            while True:
                alvo = pasta / f"{base}{f' ({i})' if i > 1 else ''}{limpa}"
                try:
                    with open(alvo, "xb") as f:
                        f.write(dados)
                    return str(alvo)
                except FileExistsError:
                    i += 1
        except OSError as erro:
            raise Falhou(f"não consegui salvar o anexo ({erro.strerror})") from erro

    # ---- rascunhos ----
    def _lerRascunhos(self):
        try:
            return arquivo.ler(self.arquivoRascunhos, {"proximo": 1, "lista": []}, lambda d: isinstance(d["lista"], list) and d["proximo"] > 0)
        except OSError as erro:
            raise Falhou("não consegui abrir os rascunhos agora") from erro

    def _gravarRascunhos(self, dados):
        try:
            arquivo.gravar(self.arquivoRascunhos, dados, esquecer=True)
        except OSError as erro:
            raise Falhou("não consegui salvar os rascunhos") from erro

    def _mostrar(self, r):
        """Um envio que ficou no meio quando o agente fechou é incerto."""
        return {**r, "estado": "incerto", "aviso": INCERTO} if r["estado"] == "enviando" and r["id"] not in self._enviando else dict(r)

    def rascunhos(self):
        return [self._mostrar(r) for r in reversed(self._lerRascunhos()["lista"])]

    def rascunho(self, id):
        achado = next((r for r in self.rascunhos() if str(r["id"]) == str(id)), None)
        if achado is None:
            raise Falhou(f"o rascunho {limpo(id)[:20]} já foi enviado ou não existe")
        return achado

    def redigir(self, id=None, conta=None, para=None, cc=None, assunto=None, texto=None, respondeA=None):
        """Cria um rascunho, ou muda um (só os campos dados). Toda mudança troca a versão: a aprovação da anterior não vale."""
        original = None
        if respondeA is not None:
            v, e = self.visto(respondeA), self.ler(respondeA)
            if conta not in (None, v["conta"]):
                raise Falhou("a resposta tem de sair da conta que recebeu o e-mail")
            original = {"id": v["id"], "messageId": e.get("messageId", ""), "referencias": e.get("referencias", "")}
            conta = v["conta"]
            meu = e["de"].lower() == self.conta(conta)["endereco"].lower()          # responder a um enviado é seguir a conversa
        with self._trava:
            dados = self._lerRascunhos()
            if id is None:
                r = {"id": dados["proximo"], "versao": 0, "conta": None, "para": [], "cc": [], "assunto": "", "texto": "", "original": None}
            else:
                r = self.rascunho(id)
                if r["estado"] == "enviando":
                    raise Falhou("este rascunho está sendo enviado agora")
            if original:
                r["original"] = original
                r["para"] = r["para"] or enderecos(ENDERECO.findall(e["para"]) if meu else [e["responderPara"] or e["de"]])
                r["assunto"] = r["assunto"] or (e["assunto"] if re.match(r"(re|res):", e["assunto"], re.I) else f"Re: {e['assunto']}")[:900]
            if conta is not None and conta != r["conta"]:
                self.conta(conta)
                if not original:
                    r["original"] = None       # a conversa é da outra conta
                r["conta"] = conta
            if para is not None:
                r["para"] = enderecos(para)
            if cc is not None:
                r["cc"] = enderecos(cc)
            r["assunto"] = limpo(assunto if assunto is not None else r["assunto"])[:900]
            r["texto"] = str(texto if texto is not None else r["texto"])[:200_000]
            if not r["conta"]:
                raise Falhou("falta dizer de qual conta vai sair")
            if len(r["para"]) + len(r["cc"]) > 50:
                raise Falhou("são no máximo 50 destinatários")
            r.update(versao=r["versao"] + 1, estado="rascunho", aviso="")
            if id is None:
                dados["proximo"] += 1
                dados["lista"].append(r)
            else:
                dados["lista"] = [r if x["id"] == r["id"] else x for x in dados["lista"]]
            self._gravarRascunhos(dados)
        self.aoMudar("rascunhos")
        return dict(r)

    def descartar(self, id):
        with self._trava:
            if self.rascunho(id)["estado"] == "enviando":
                raise Falhou("este rascunho está sendo enviado agora")
            self._trocar(id, None)
        self.aoMudar("rascunhos")

    def _trocar(self, id, campos):
        dados = self._lerRascunhos()
        dados["lista"] = [{**x, **campos} if str(x["id"]) == str(id) else x for x in dados["lista"]
                          if campos is not None or str(x["id"]) != str(id)]
        self._gravarRascunhos(dados)

    def enviar(self, id, versao):
        """Envia exatamente a versão aprovada, uma vez só. Devolve os destinatários que o servidor recusou."""
        with self._trava:
            r = self.rascunho(id)
            if r["estado"] != "rascunho":
                raise Falhou("este rascunho está sendo enviado agora" if r["estado"] == "enviando" else INCERTO)
            if r["versao"] != versao:
                raise Falhou("o rascunho mudou depois da aprovação: mostre de novo")
            if not r["para"] or not r["assunto"] or not r["texto"].strip():
                raise Falhou("falta o destinatário, o assunto ou o texto")
            ligacao = self._ligacao(r["conta"])
            self._enviando.add(r["id"])        # antes de gravar: ninguém vê este envio como parado
            try:
                self._trocar(id, {"estado": "enviando"})
            except Falhou:
                self._enviando.discard(r["id"])
                raise
        depois = {"estado": "incerto", "aviso": INCERTO}
        try:
            recusados = ligacao.enviar(r) or []
            depois = None
            return recusados
        except SemResposta:
            raise
        except Falhou as erro:
            depois = {"estado": "rascunho", "aviso": str(erro)}
            raise
        finally:
            try:
                with self._trava:
                    self._trocar(id, depois)
            except Falhou:                     # não gravou: no arquivo segue "enviando", que é lido como incerto
                pass
            self._enviando.discard(r["id"])
            self.aoMudar("rascunhos")


atual = Correio()
