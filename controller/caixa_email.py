# CAIXA DE E-MAIL — liga o app E-mail (ilha/telas/AppEmail.qml) às contas (model/email/correio.py).
# O que a pessoa faz na janela é ordem dela e não abre cartão. O que o Jarvis faz passa pela skill email, que pergunta antes.
# Cada pedido roda na sua thread: uma conta lenta não segura as outras.

import threading
import time

from model.email import correio, correio_microsoft
from model.email import limpeza as limpezaDeEmail
from model.email.correio_base import Falhou


PEDACO = 1000                                  # itens da simulação por mensagem
PASTAS_VALEM = 300                             # segundos até o menu de pastas ser pedido de novo ao trocar de conta


class CaixaEmail:
    def __init__(self, ponte, abrir, servico=None):
        """abrir(): abre a janela do app ou a traz para a frente."""
        self.ponte, self.abrir, self.correio = ponte, abrir, servico or correio.atual
        self.correio.aoMudar = self._mudou
        self.limpeza = limpezaDeEmail.atual if servico is None else limpezaDeEmail.Limpeza(servico)
        self.limpeza.aoMudar = self._limpezaMudou
        self._ver = None                       # o e-mail a mostrar quando a janela entrar
        self._vez, self._filas = {}, {}        # o último pedido de cada tipo, e uma fila por conta
        self._pastasEm = {}                    # {conta: quando o menu foi pedido}
        self._entrada = None                   # threading.Event da entrada na Microsoft que está esperando

    def mostrar(self, n=None):
        if n is not None:
            self.correio.visto(n)
        self._ver = n
        self.ponte.avisarApps("EMAIL_ABRIR", {"n": n})
        self.abrir()

    def parar(self):
        self._cancelar()
        self.correio.gravarCache()

    def _cancelar(self):
        if self._entrada:
            self._entrada.set()

    # ---- para a janela ----
    def entrou(self, cliente):
        def mandar():
            try:
                cliente.enviar("EMAIL_CONTAS", {"lista": self.correio.contas()})
                cliente.enviar("EMAIL_RASCUNHOS", {"lista": self.correio.rascunhos()})
            except Falhou as erro:
                cliente.enviar("EMAIL_AVISO", {"texto": f"{erro}.", "nivel": "erro"})
            if self._ver is not None:
                cliente.enviar("EMAIL_ABRIR", {"n": self._ver})
        threading.Thread(target=mandar, daemon=True).start()

    def _mudou(self, oQue, **dados):
        try:
            if oQue == "contas":
                self.ponte.avisarApps("EMAIL_CONTAS", {"lista": self.correio.contas()})
            elif oQue == "rascunhos":
                self.ponte.avisarApps("EMAIL_RASCUNHOS", {"lista": self.correio.rascunhos()})
            elif oQue == "limpeza":
                self._pastasEm.pop(dados["conta"], None)
                self.ponte.avisarApps("EMAIL_RECARREGAR", dados)
            else:
                self.ponte.avisarApps("EMAIL_MUDOU", dados)
        except Falhou as erro:
            self._avisar(f"{erro}.", "erro")

    def _avisar(self, texto, nivel="ok"):
        self.ponte.avisarApps("EMAIL_AVISO", {"texto": texto, "nivel": nivel})

    # ---- da janela ----
    def receber(self, acao, dados):
        fazer = self.ACOES.get(acao)
        if acao == "EMAIL_PERMITIR":           # na ordem dos cliques: o último é o que vale
            self._rodar(fazer, acao, dados)
        elif fazer:
            if acao == "EMAIL_LER" or acao == "EMAIL_LISTAR" and not any(dict(dados.get("contas") or {}).values()):
                dados = {**dados, "vez": object()}
                self._vez[acao] = dados["vez"]
            threading.Thread(target=self._rodar, args=(fazer, acao, dados), daemon=True).start()

    def _rodar(self, fazer, acao, dados):
        try:
            fazer(self, dados)
        except Falhou as erro:
            self._avisar(f"{str(erro)[:1].upper()}{str(erro)[1:]}".rstrip(".") + ".", "erro")
            self.ponte.avisarApps("EMAIL_FALHOU", {"acao": acao})
        except Exception:                      # qualquer que seja: sem o EMAIL_FALHOU a janela esperaria para sempre
            self._avisar("Não entendi a resposta do serviço de e-mail.", "erro")
            self.ponte.avisarApps("EMAIL_FALHOU", {"acao": acao})

    def _adicionar(self, d):
        endereco = self.correio.adicionar(d, d.get("segredo"))
        self.ponte.avisarApps("EMAIL_ADICIONADA")
        self._avisar(f"{endereco} está ligada.")

    def _microsoft(self, d):
        self._cancelar()
        fim = self._entrada = threading.Event()
        app = str(d.get("app") or "").strip()
        pedido = correio_microsoft.comecar(app)
        self.ponte.avisarApps("EMAIL_CODIGO", {"codigo": pedido["codigo"], "pagina": pedido["pagina"]})
        try:
            token = correio_microsoft.esperar(app, pedido, fim)
        except Falhou:
            if fim.is_set():                   # a pessoa desistiu
                return
            raise
        self._adicionar({"tipo": "microsoft", "app": app, "nome": d.get("nome"), "segredo": token})

    def _fila(self, conta):
        return self._filas.setdefault(conta, threading.Lock())

    def _passou(self, acao, d):
        """A pessoa já clicou em outra coisa enquanto este pedido esperava: não vale a pena buscar."""
        return "vez" in d and self._vez[acao] is not d["vez"]

    def _listar(self, d):
        """Cada conta responde na sua vez: primeiro o que está guardado, depois o que o serviço diz, e por fim os não lidos.
        pedido: a janela ignora as respostas de uma busca que já mudou."""
        pasta, busca, soNaoLidos = str(d.get("pasta") or ""), str(d.get("busca") or ""), d.get("soNaoLidos") is True

        def uma(conta, mais):
            base = {"conta": conta, "pedido": d.get("pedido"), "continuacao": bool(mais)}
            r = dict(base)
            try:
                guardada = self.correio.guardada(conta, pasta) if d.get("limpar") and not (busca or soNaoLidos or mais) else None
                if guardada:
                    self.ponte.avisarApps("EMAIL_LISTA", {**base, **guardada, "guardado": True})
                with self._fila(conta):
                    if self._passou("EMAIL_LISTAR", d):
                        return
                    r.update(self.correio.listar(conta, busca, soNaoLidos, 30, mais, pasta, app=True))
            except Falhou as erro:
                r["erro"] = str(erro)
            except (KeyError, TypeError, ValueError):
                r["erro"] = "não entendi a resposta do serviço"
            self.ponte.avisarApps("EMAIL_LISTA", r)
            if "erro" not in r and r["naoLidos"] is None and not mais:
                try:
                    self.ponte.avisarApps("EMAIL_NUMERO", {"conta": conta, "pasta": pasta, "naoLidos": self.correio.contarPasta(conta, pasta)})
                except (Falhou, KeyError, TypeError, ValueError):      # o número é só um extra
                    pass
        for conta, mais in dict(d["contas"]).items():
            threading.Thread(target=uma, args=(conta, mais), daemon=True).start()

    def _pastas(self, d):
        """O menu guardado aparece logo. Se já faz um tempo, ou se a pessoa pediu, vem o do serviço, e depois os números."""
        guardadas, agora = self.correio.pastasGuardadas(d["conta"]), time.monotonic()
        if guardadas:
            self.ponte.avisarApps("EMAIL_PASTAS", {"conta": d["conta"], "lista": guardadas})
            if d.get("atualizar") is not True and agora - self._pastasEm.get(d["conta"], -PASTAS_VALEM) < PASTAS_VALEM:
                return
        lista = self.correio.pastas(d["conta"])
        self._pastasEm[d["conta"]] = agora
        self.ponte.avisarApps("EMAIL_PASTAS", {"conta": d["conta"], "lista": lista})
        if any(p["naoLidos"] is None for p in lista):
            self.ponte.avisarApps("EMAIL_PASTAS", {"conta": d["conta"], "lista": self.correio.contarPastas(d["conta"], lista)})

    def _ler(self, d):
        e = self.correio.lido(d["n"])
        if not e:
            with self._fila(self.correio.visto(d["n"])["conta"]):
                if self._passou("EMAIL_LER", d):
                    return
                e = self.correio.ler(d["n"])
        e = dict(e)
        e["cortado"] = len(e["texto"]) > 100_000
        e["texto"] = e["texto"][:100_000]
        self.ponte.avisarApps("EMAIL_LIDO", {k: v for k, v in e.items() if k not in ("messageId", "referencias")})

    def _anexo(self, d):
        self._avisar("Salvo em " + self.correio.salvarAnexo(d["n"], d["a"]))

    def _redigir(self, d):
        campos = {k: d.get(k) for k in ("conta", "para", "cc", "assunto", "texto", "respondeA")}
        return self.correio.redigir(d.get("id"), **campos)

    def _guardar(self, d):
        self.ponte.avisarApps("EMAIL_GUARDADO", {"id": self._redigir(d)["id"]})
        self._avisar("Rascunho salvo.")

    def _enviar(self, d):
        r = self._redigir(d)
        self.ponte.avisarApps("EMAIL_GUARDADO", {"id": r["id"]})       # se o envio falhar, a janela continua no mesmo rascunho
        recusados = self.correio.enviar(r["id"], r["versao"])
        self.ponte.avisarApps("EMAIL_ENVIADO", {"id": r["id"]})
        if recusados:
            self._avisar(f"Enviado, mas o servidor recusou: {', '.join(recusados)}.", "erro")
        else:
            self._avisar("E-mail enviado.")

    # ---- limpeza ----
    def _limpezaMudou(self):
        """As regras, a simulação e a última limpeza de cada conta. A lista vai em pedaços, porque pode ter milhares."""
        try:
            planos, ultimas = {}, {}
            for c in self.correio.contas():
                p, u = self.limpeza.plano(c["id"]), self.limpeza.ultima(c["id"])
                if p:
                    itens = [{k: i[k] for k in ("i", "de", "deNome", "assunto", "data", "destino", "origem", "g") if k in i} for i in p["itens"]]
                    planos[c["id"]] = {**{k: p[k] for k in ("id", "vistos", "ficam", "estrela", "criar", "completa", "grupos", "pastas", "olhados", "puladas", "cortado") if k in p}, "sobraram": self.limpeza.sobraram(p), "resumo": self.limpeza.resumo(p["itens"]), "itens": itens}
                if u:
                    ultimas[c["id"]] = {"id": u["id"], "quando": u["quando"], "quantos": len(u["itens"])}
            self.ponte.avisarApps("EMAIL_LIMPEZA", {"regras": self.limpeza.regras(), "proteger": self.limpeza.proteger(), "ultimas": ultimas,
                                                    "proposta": self.limpeza.proposta, "aprendido": self.limpeza.aprendido(),
                                                    "planos": {c: {**p, "itens": p["itens"][:PEDACO]} for c, p in planos.items()}})
            for c, p in planos.items():
                for n in range(PEDACO, len(p["itens"]), PEDACO):
                    self.ponte.avisarApps("EMAIL_LIMPEZA_MAIS", {"conta": c, "id": p["id"], "itens": p["itens"][n:n + PEDACO]})
        except Falhou as erro:
            self._avisar(f"{erro}.", "erro")

    def _andar(self, texto):
        return lambda feitos, total, onde="": self.ponte.avisarApps("EMAIL_LIMPEZA_ANDA", {"texto": f"{texto} {onde + ': ' if onde else ''}{feitos} de {total}"})

    def _sugerir(self, d):
        contas = [c["id"] for c in self.correio.contas() if c["tipo"] != "jarvis"]           # a caixa do domínio próprio não tem marcadores
        p = self.limpeza.propor(contas, lambda texto: self.ponte.avisarApps("EMAIL_LIMPEZA_ANDA", {"texto": texto}))
        self.ponte.avisarApps("EMAIL_LIMPEZA_FIM")
        if p["erros"]:
            self._avisar(f"Não olhei todas as contas. {'; '.join(p['erros'])}.", "erro")

    def _criarCategorias(self, d):
        feitas = self.limpeza.aceitar(d["id"], set(d["escolhidas"]), dict(d.get("nomes") or {}))
        self._avisar(f"{len(feitas)} {'categoria pronta' if len(feitas) == 1 else 'categorias prontas'}. Agora simule para ver o que vai para onde.")

    def _regra(self, d):
        self.limpeza.salvarRegra(d.get("id"), **{k: d[k] for k in ("nome", "marcador", "dias", "remetentes", "palavras", "ligada") if k in d})
        if "nome" in d:
            self.ponte.avisarApps("EMAIL_LIMPEZA_SALVA")
            self._avisar("Regra salva.")

    def _simular(self, d):
        self.limpeza.simular(d["conta"], self._andar("Olhando"), completa=d.get("completa") is True)
        self.ponte.avisarApps("EMAIL_LIMPEZA_FIM")

    def _limpar(self, d):
        r = self.limpeza.executar(d["conta"], d["id"], d.get("fora") or (), self._andar("Movendo"), d.get("grupos"))
        self.ponte.avisarApps("EMAIL_LIMPEZA_FIM")
        feito = f"{r['movidos']} para marcadores e {r['lixeira']} para a lixeira"
        if r["erro"]:
            self._avisar(f"Parou no meio ({r['erro']}). Até ali: {feito}.", "erro")
        else:
            self._avisar(f"Limpeza feita: {feito}." + (f" {r['faltaram']} já não estavam no lugar." if r["faltaram"] else "") + self._aprendeu(r))

    @staticmethod
    def _aprendeu(r):
        return f" Aprendi {len(r['aprendeu'])} {'preferência' if len(r['aprendeu']) == 1 else 'preferências'}: veja em O que aprendi." if r["aprendeu"] else ""

    def _desfazer(self, d):
        r = self.limpeza.desfazer(d["conta"], d["id"], self._andar("Trazendo de volta"))
        self.ponte.avisarApps("EMAIL_LIMPEZA_FIM")
        self._avisar((f"Parou no meio ({r['erro']}). " if r["erro"] else "") + f"{r['voltaram']} de volta."
                     + (f" {r['faltaram']} não achei mais." if r["faltaram"] else "") + self._aprendeu(r), "erro" if r["erro"] else "ok")

    ACOES = {
        "EMAIL_LIMPEZA_VER": lambda self, d: self._limpezaMudou(), "EMAIL_LIMPEZA_REGRA": _regra,
        "EMAIL_LIMPEZA_APAGAR": lambda self, d: self.limpeza.removerRegra(d["id"]),
        "EMAIL_LIMPEZA_PROTEGER": lambda self, d: self.limpeza.proteger(str(d["lista"])),
        "EMAIL_LIMPEZA_SIMULAR": _simular, "EMAIL_LIMPEZA_LIMPAR": _limpar, "EMAIL_LIMPEZA_DESFAZER": _desfazer,
        "EMAIL_LIMPEZA_PARAR": lambda self, d: self.limpeza.parar(),
        "EMAIL_CATEGORIAS_SUGERIR": _sugerir, "EMAIL_CATEGORIAS_CRIAR": _criarCategorias,
        "EMAIL_CATEGORIAS_DESCARTAR": lambda self, d: self.limpeza.descartar(),
        "EMAIL_APRENDIDO_ESQUECER": lambda self, d: self.limpeza.esquecer(d.get("ids")),
        "EMAIL_APRENDIDO_LIGAR": lambda self, d: self.limpeza.aprender(d["ligado"]),
        "EMAIL_ADICIONAR": _adicionar, "EMAIL_MICROSOFT": _microsoft, "EMAIL_CANCELAR": lambda self, d: self._cancelar(),
        "EMAIL_REMOVER": lambda self, d: self.correio.remover(d["conta"]),
        "EMAIL_PERMITIR": lambda self, d: self.correio.permitir(d["conta"], **{k: d[k] for k in ("jarvis", "nuvem") if k in d}),
        "EMAIL_LISTAR": _listar, "EMAIL_PASTAS": _pastas, "EMAIL_LER": _ler, "EMAIL_ANEXO": _anexo,
        "EMAIL_MARCAR": lambda self, d: self.correio.marcar(d["n"], d["lido"]),
        "EMAIL_MOVER": lambda self, d: self.correio.mover(d["n"], d["destino"]),
        "EMAIL_REDIGIR": _guardar, "EMAIL_ENVIAR": _enviar, "EMAIL_DESCARTAR": lambda self, d: self.correio.descartar(d["id"]),
    }
