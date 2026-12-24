# CRIAÇÃO DE MÍDIA — leva um pedido de imagem, vídeo ou 3D ao Claude Code e mostra na ilha o custo, o processo e o resultado.
#
#   aprovar -> criando -> desenhando -> previa -> criando -> desenhando -> pronta
#   De qualquer ponto: pausada (passou do limite, a pessoa parou ou algo falhou; continua depois), cancelada.
#
# Uma criação por vez, em segundo plano. O sim do cartão paga a prévia (no modo Ultron ela começa sem o cartão: model/ia/dispensa.py);
# a versão final só com outro sim, e aceitar a prévia como final não gasta nada, porque quem desenha é o nosso código. Ao passar de X tokens (model/criacao/midia.py) a sessão é encerrada e a ilha pergunta: acabar
# logo, que tem um teto próprio, ou continuar até o próximo múltiplo de X. Sem resposta, fica parada e nada mais é gasto.
# No modo supervisor não há parada no limite: ele só liga com a frase da pessoa (skills/midia/skill.py) e vale para uma criação.
# O Claude só escreve texto (model/criacao/midia_claude.py). Quem confere é model/criacao/midia_validar.py, e quem desenha, ilha/desenhar_midia.py.

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from controller import cartoes
from model import arquivo
from model.ia import dispensa
from model.criacao import midia, midia_claude, midia_externa, midia_validar
from model.criacao.midia import TIPOS, mil
from model.criacao.midia_validar import ErroMidia

DESENHO = Path(__file__).resolve().parents[1] / "ilha" / "desenhar_midia.py"
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TEMPO_DESENHO = 10 * 60
ESPERA_ESCOLHA = 120           # segundos do cartão do limite. Depois disso a criação fica parada, com os botões no modal
TRABALHANDO, ESPERANDO, FIM = ("criando", "desenhando"), ("aprovar", "previa", "pausada"), ("pronta", "cancelada")
ACABAR, CONTINUAR, DEIXAR = "Acabar logo", "Continuar", "Deixar parado"
DE_FORA = "Uma imagem da ferramenta de fora não continua de onde parou. Cancele e peça de novo."
STAND_BY = "A ferramenta local de mídia está em stand by: ainda não cria nada. Por enquanto, quem cria é o Claude."
VER = ({"texto": "Ver e escolher", "acao": "MIDIA_VER", "dados": {}},)       # o botão do cartão da conversa: mostra o modal, onde ficam as escolhas


class Parado(Exception):
    """A pessoa parou ou cancelou no meio do desenho."""


class Midia:
    def __init__(self, config, ponte, problema, comando, permitir, recado=lambda texto, porVoz, **k: None, dizer=lambda texto: None,
                 log=lambda t, n="info": None, guardado=None, abrir=None):
        """problema() -> None se o Claude pode trabalhar, ou o motivo.  comando() -> a lista que abre o programa claude.
        permitir(pedido) -> True só com um sim na ilha.  recado(texto, porVoz, cartao, contar): o agente conta algo (nucleo.recado).  dizer(texto): em voz alta, numa conversa."""
        self.config, self.ponte, self.problema, self.comando, self.permitir = config, ponte, problema, comando, permitir
        self.recado, self.dizer, self.log, self.abrirNoPc = recado, dizer, log, abrir or self._abrirNoWindows
        self.guardado = Path(guardado or ponte.arquivo.with_name("midia.json"))
        self._trava = threading.RLock()
        self._vez = 0                  # muda a cada começo e a cada cancelamento: quem é de uma vez antiga não mexe em mais nada
        self._sessao = self._desenho = self._pedido = None
        self._mandado, self._gasto, self._nota = 0.0, None, ""
        self.item = self._lembrado()

    @property
    def c(self):
        return midia.configuracao(self.config)

    # ---------- o que fica guardado ----------
    def _lembrado(self):
        try:
            it = arquivo.ler(self.guardado, {}).get("item")
        except OSError as erro:
            self.log(f"Mídia: não abri a criação guardada ({erro}).", "erro")
            return None
        if not it or it.get("estado") in (*FIM, "aprovar") or not Path(it.get("pasta") or "?").is_dir():
            return None
        if it["estado"] in TRABALHANDO:
            it |= {"estado": "pausada", "motivo": "O Jarvis fechou no meio desta criação."}
        return {**it, "supervisor": False, "acabando": False}

    def _guardar(self):
        try:
            arquivo.gravar(self.guardado, {"item": self.item})
        except OSError as erro:
            self.log(f"Mídia: não guardei o andamento ({erro}). Se o Jarvis fechar agora, esta criação não continua depois.", "erro")

    # ---------- o que a ilha mostra ----------
    def publico(self):
        it = self.item
        if not it:
            return {"visivel": False}
        fase, estado, b = it["fase"], it["estado"], it["briefing"]
        passo = 0 if estado == "aprovar" else 4 if estado == "pronta" else 2 if estado == "previa" else 1 if fase == "previa" else 3
        nomes = ["Briefing", "Seu sim", "Imagem"] if it["externa"] else ["Briefing", "Prévia", "Sua escolha", "Final"]
        if it["externa"]:
            passo = {0: 1, 4: 3}.get(passo, 2)
        r = it["resultado"] or it["previa"] or {}
        url = lambda p: Path(p).as_uri() if p and Path(p).is_file() else ""  # noqa: E731
        detalhe = [TIPOS[it["tipo"]]["nome"], f"{b['largura']}x{b['altura']}", *([f"{b['duracao']} s"] if b.get("duracao") else [])]
        return {"visivel": it["visivel"], "id": it["id"], "tipo": it["tipo"], "titulo": it["titulo"], "estado": estado, "fase": fase,
                "linha": " · ".join(detalhe), "pedido": b["pedido"].replace("\u2060", ""), "estilo": b["estilo"].replace("\u2060", ""), "etapas": nomes, "passo": passo, "estimativa": self._estimativa(it),
                "gasto": self._gasto if self._gasto is not None else it["gasto"], "lido": it["lido"], "limite": it["limite"],
                "supervisor": it["supervisor"], "acabando": it["acabando"], "externa": it["externa"], "motivo": it["motivo"], "resumo": it["resumo"],
                "porcento": it.get("porcento", 0), "imagem": url(r.get("previa")), "tira": {**r["tira"], "arquivo": url(r["tira"]["arquivo"])} if r.get("tira") else None,
                "detalhe": r.get("detalhe", ""), "aviso": r.get("aviso", ""), "arquivo": Path(r["principal"]).name if r.get("principal") else "",
                "podeAceitar": bool(it["previa"]) and estado in ("previa", "pausada"), "proximo": midia.proximoLimite(it["gasto"], it["x"]),
                "teto": self.c["limiteAcabar"], "custoFinal": mil(midia.estimar(it["tipo"])[1]), "nota": self._nota,
                "soDesenho": estado == "pausada" and it["pendente"] == ""}

    @staticmethod
    def _estimativa(it):
        if it["externa"]:
            return it["custo"]
        previa, final = midia.estimar(it["tipo"])
        return f"Prévia: uns {mil(previa)} tokens. Final: mais uns {mil(final)}, só com outro sim."

    def _mostrar(self):
        self._mandado = time.monotonic()
        self.ponte.avisar("MIDIA", self.publico())

    def _mudar(self, it, **valores):
        with self._trava:
            it.update(valores)
            self._nota = ""
            if it is self.item:
                self._guardar()
                self._mostrar()

    def entrou(self, cliente):
        cliente.enviar("MIDIA", self.publico())

    def _resultado(self, it, estado, texto="", botoes=()):
        """O que ficou pronto, para a conversa (cartoes.py)."""
        r = it["resultado"] or it["previa"] or {}
        b, imagem = it["briefing"], r.get("previa")
        linha = " · ".join([TIPOS[it["tipo"]]["nome"] + (", prévia" if estado == "esperando" and it["previa"] else ""), f"{b['largura']}x{b['altura']}"])
        return cartoes.novo(f"midia-{it['id']}-{estado}-{it['versao']}", "midia", estado, it["titulo"], linha, texto, Path(imagem).as_uri() if imagem and Path(imagem).is_file() else "",
                            arquivo=r.get("principal") if estado == "pronto" else None, botoes=botoes)

    def _gastando(self, it, antes, contador):
        """Ao vivo, umas quatro vezes por segundo."""
        self._gasto = antes + contador.novos
        if time.monotonic() - self._mandado > 0.25:
            self._mostrar()

    # ---------- o pedido ----------
    def ocupada(self):
        """Por que não dá para começar outra agora, ou None."""
        it = self.item
        if it and it["estado"] not in FIM:
            como = {"aprovar": "esperando o sim na ilha", "previa": "com a prévia esperando a escolha da pessoa", "pausada": "parada, e pode continuar"}.get(
                it["estado"], "em andamento")
            return f"já há uma criação ({it['titulo']}), {como}. É uma por vez: termine ou cancele essa antes"

    def criar(self, tipo, titulo, pedido, estilo="", tamanho="", duracao=0, narracao=False, supervisor=False, realista=False, porVoz=False):
        """Mostra o briefing e a estimativa e, com o sim, começa em segundo plano. Devolve o que dizer ao modelo."""
        c = self.c
        if not c["ativo"]:
            return "Não fiz: a criação de mídia está desligada na configuração. Diga isso à pessoa."
        with self._trava:
            if motivo := self.ocupada():
                return f"Não fiz: {motivo}."
            externa = tipo == "imagem" and realista
            if realista and tipo != "imagem":
                return "Não fiz: daqui saem só animações e objetos de formas simples, e não algo com cara de filmagem ou foto. Ofereça uma versão ilustrada."
            if externa and (falta := midia_externa.problema(c)):
                return f"Não fiz: {falta}. Diga isso à pessoa e ofereça uma versão ilustrada."
            if not externa and (motivo := self.problema()):
                return f"Não fiz: o Claude Code não está disponível ({motivo}). Diga isso à pessoa."
            if not self.ponte.temIlha():
                return "Não fiz: preciso do sim da pessoa na ilha, e ela não está aberta."
            if tipo == "video":
                duracao = max(2, min(int(c["duracaoMaxima"]), int(duracao or 8)))
            b = midia.briefing(tipo, pedido, estilo, midia.tamanho(tamanho, tipo), duracao, narracao)
            x = midia.limite(c, tipo)
            it = {"id": uuid.uuid4().hex[:8], "tipo": tipo, "titulo": " ".join(str(titulo).split())[:60] or TIPOS[tipo]["nome"], "briefing": b, "estado": "aprovar",
                  "fase": "previa", "pasta": "", "sessao": midia_claude.novaSessao(), "temSessao": False, "pendente": None, "gasto": 0, "lido": 0, "porFase": {},
                  "limite": x, "x": x, "supervisor": supervisor and not externa, "acabando": False, "correcoes": 0, "corrigiu": "", "versao": 0, "motivo": "", "resumo": "",
                  "previa": None, "resultado": None, "externa": externa, "custo": (c["imagem"]["externa"].get("custo") or "Não sei quanto ela cobra.") if externa else "",
                  "porVoz": porVoz, "visivel": True, "comecou": time.time()}
            velho, self.item, self._gasto = self.item, it, None
            self._mudar(it)
        if velho:
            self._limpar(velho)
        try:
            livre = not externa and dispensa.vale()          # a de fora sempre pergunta: o pedido sai do PC, e pode cobrar
            sim = livre or self.permitir(self._cartao(it))
        except Exception:
            self._descartar(it)
            raise
        if not sim or it["estado"] != "aprovar":
            self._descartar(it)
            return "A pessoa não autorizou, ou não respondeu a tempo na ilha. Nada foi criado nem gasto. Não tente de novo sem ela pedir."
        try:
            pasta = midia.criarPasta(c, tipo, it["titulo"])
        except OSError as erro:
            self._descartar(it)
            return f"Não consegui criar a pasta da criação ({erro}). Nada foi gasto."
        it["pasta"] = str(pasta)
        if externa:
            self._comecar(it, self._deFora)
            return "Começou, com a ferramenta de imagem de fora. O resultado aparece na ilha."
        self._comecar(it, self._trabalhar, "previa", midia.texto(b))
        if livre:
            dispensa.avisar(self.ponte, self.log, "Criando com o Claude", f"“{it['titulo']}”, na pasta {pasta}. "
                            + ("Modo supervisor: não para no limite." if it["supervisor"] else f"Para e pergunta ao passar de {mil(it['limite'])} tokens."))
        return (("Sem perguntar antes. " if livre else "") + "Começou em segundo plano: a prévia aparece na ilha, e a pessoa escolhe se quer a versão final. Diga só isso, e não que ficou pronto."
                + (" O modo supervisor está ligado só para esta criação." if it["supervisor"] else ""))

    def _descartar(self, it):
        with self._trava:
            if self.item is it:
                self.item = None
                self._guardar()
                self._mostrar()

    def _cartao(self, it):
        b = it["briefing"]
        o = {"imagem": "uma imagem", "video": "um vídeo", "3d": "um objeto 3D"}[it["tipo"]]
        linhas = [f"criar {o}: {it['titulo']}", "", f"Pedido: {b['pedido']}".replace("\u2060", ""), f"Estilo: {b['estilo']}".replace("\u2060", ""),
                  f"Tamanho: {b['largura']}x{b['altura']}" + (f", {b['duracao']} s" if b.get("duracao") else "") + (", com narração" if b.get("narracao") else ""),
                  f"Pasta: {midia.raiz(self.c, it['tipo'])}"]
        if it["externa"]:
            nome = self.c["imagem"]["externa"].get("nome") or "ferramenta de imagem configurada"
            linhas += [f"Quem faz: {nome}. O pedido sai deste PC.", f"Custo: {it['custo']}"]
            return {"tipo": "permissao", "origem": "agente", "titulo": f"Gerar com {nome}?", "autor": "", "descricao": "\n".join(linhas),
                    "motivo": "É uma ferramenta de fora, e pode cobrar."}
        previa, final = midia.estimar(it["tipo"])
        linhas += ["", f"Estimativa: uns {mil(previa)} tokens na prévia e mais uns {mil(final)} na versão final, que só começa com outro sim.",
                   "MODO SUPERVISOR: não para no limite. Só nesta criação, porque você pediu." if it["supervisor"]
                   else f"Limite: ao passar de {mil(it['limite'])} tokens ele para e pergunta o que fazer.",
                   "O que aparece acima é tudo o que o Claude recebe. Ele escreve um arquivo de texto, e o desenho é feito neste PC."]
        return {"tipo": "permissao", "origem": "agente", "titulo": "Criar com o Claude?", "autor": "", "descricao": "\n".join(linhas),
                "motivo": "Gasta a cota do seu plano do Claude. Os números são uma estimativa."}

    # ---------- o trabalho ----------
    def _comecar(self, it, fazer, *argumentos):
        with self._trava:
            self._vez += 1
            vez = self._vez
            pedido, self._pedido = self._pedido, None
            it["motivo"], it["visivel"] = "", True
            it["estado"] = "criando"           # já: dois cliques seguidos não começam duas vezes
        if pedido:
            self.ponte.cancelar(pedido)
        self._mudar(it)

        def rodar():
            try:
                fazer(it, vez, *argumentos)
            except Exception as erro:
                self.log(f"Mídia: {type(erro).__name__}: {erro}", "erro")
                if self._minha(vez):
                    self._pausar(it, vez, f"Deu um erro aqui: {str(erro)[:200] or type(erro).__name__}.", it["pendente"])
        threading.Thread(target=rodar, daemon=True).start()

    def _minha(self, vez):
        return vez == self._vez

    def _trabalhar(self, it, vez, fase, texto):
        """Uma fase: o Claude escreve, nós conferimos e desenhamos. Um erro no arquivo volta para ele uma vez por fase."""
        c, trabalho = self.c, Path(it["pasta"]) / "trabalho"
        if it["fase"] != fase:
            it["fase"], it["corrigiu"] = fase, ""
        perdida = False
        while True:
            self._mudar(it, estado="criando", pendente=texto, porcento=0)
            antes = it["gasto"]
            s = midia_claude.Sessao(self.comando(), trabalho, c["modelo"], c["esforco"], c["plugins"])
            with self._trava:
                if not self._minha(vez):
                    return
                self._sessao = s
            try:
                r = s.rodar(texto, it["sessao"], it["temSessao"], lambda contador: self._gastando(it, antes, contador),
                            lambda novos: not it["supervisor"] and antes + novos >= it["limite"])
            finally:
                novos = s.contador.novos
                with self._trava:
                    self._sessao, self._gasto = None, None
                    it["gasto"], it["lido"] = antes + novos, it["lido"] + s.contador.lidos
                    it["porFase"][fase] = it["porFase"].get(fase, 0) + novos
                    it["temSessao"] = it["temSessao"] or bool(s.contador.mensagens)
            if not self._minha(vez):
                return
            motivo = r["motivo"]
            if motivo == "semSessao" and not perdida:      # o Claude apagou a conversa antiga: recomeça com o briefing inteiro
                perdida, it["sessao"], it["temSessao"] = True, midia_claude.novaSessao(), False
                for velho in trabalho.glob("*.json"), trabalho.glob("*.svg"), trabalho.glob("*.obj"):
                    for a in velho:
                        a.unlink(missing_ok=True)          # ele não consegue reescrever um arquivo que não leu nesta conversa
                texto = midia.texto(it["briefing"], fase)
                continue
            if motivo == "fim" or motivo == "limite" and it["acabando"]:
                try:
                    self._entregar(it, vez, fase)
                    return
                except Parado:
                    return self._pausar(it, vez, "Você parou no meio do desenho.", "")
                except ErroMidia as erro:
                    if motivo == "limite":
                        return self._pausar(it, vez, f"Não coube nos {mil(c['limiteAcabar'])} tokens do Acabar logo: {erro}.", self._correcao(erro))
                    texto = self._correcao(erro)
                    if it["corrigiu"] != fase and (it["supervisor"] or it["gasto"] < it["limite"]):
                        it["corrigiu"], it["correcoes"] = fase, it["correcoes"] + 1
                        self.log(f"Mídia: o arquivo não passou ({erro}). Pedi uma correção.", "aviso")
                        self._mudar(it, resumo=f"Corrigindo: {erro}")
                        continue
                    return self._pausar(it, vez, f"O desenho não saiu: {erro}.", texto)
                except (OSError, subprocess.SubprocessError) as erro:
                    return self._pausar(it, vez, f"Não consegui desenhar: {erro}.", "")
            seguir = f"Continue de onde parou e termine a fase {fase}." if it["temSessao"] else texto
            dizer = {"limite": f"Passou do limite: {mil(it['gasto'])} de {mil(it['limite'])} tokens.",
                     "parado": "Você parou esta criação.",
                     "tempo": "O Claude demorou demais, e eu parei.",
                     "fora": "O Claude tentou escrever fora da pasta desta criação. Parei na hora, e nada foi escrito lá.",
                     "conta": "Falta entrar na sua conta do Claude. Entre pela ilha, na conversa com o Claude, e continue.",
                     "semSessao": "A conversa com o Claude se perdeu."}.get(motivo, f"O Claude parou: {r['texto'].rstrip('.')}.")
            return self._pausar(it, vez, dizer, seguir, perguntar=motivo == "limite")

    @staticmethod
    def _correcao(erro):
        return f"O arquivo não passou na conferência: {erro}. Corrija só isso, com Edit, no mesmo arquivo."

    def _pausar(self, it, vez, motivo, pendente, perguntar=False):
        """pendente: o que mandar ao Claude ao continuar. "" = nada: só falta desenhar de novo."""
        if not self._minha(vez):
            return
        self._mudar(it, estado="pausada", motivo=motivo, pendente=pendente, acabando=False, visivel=True)
        if perguntar:
            threading.Thread(target=self._perguntarLimite, args=(it, vez), daemon=True).start()
        elif motivo != "Você parou esta criação." and motivo != "Você parou no meio do desenho.":
            self.recado(f"A criação “{it['titulo']}” parou. {motivo} Está na ilha, e nada mais é gasto até você escolher.", it["porVoz"],
                        cartao=self._resultado(it, "esperando", motivo, VER), contar={"negativo": True})

    def _perguntarLimite(self, it, vez):
        id = uuid.uuid4().hex
        with self._trava:
            if not self._minha(vez) or it["estado"] != "pausada":
                return
            self._pedido = id
        proximo = midia.proximoLimite(it["gasto"], it["x"])
        self.dizer(f"A criação passou do limite de tokens e eu parei. Quer acabar logo ou continuar até {mil(proximo)}?")
        pergunta = f"“{it['titulo']}” já gastou uns {mil(it['gasto'])} tokens. O que eu faço?"
        r = self.ponte.pedir({"tipo": "pergunta", "origem": "agente", "titulo": f"Passou de {mil(it['limite'])} tokens", "perguntas": [{
            "question": pergunta, "header": "Mídia", "multiSelect": False, "options": [
                {"label": ACABAR, "description": f"Só o essencial para entregar, com até {mil(self.c['limiteAcabar'])} tokens a mais."},
                {"label": CONTINUAR, "description": f"Segue normal até {mil(proximo)} tokens, e pergunta de novo."},
                {"label": DEIXAR, "description": "Não gasta mais nada. Você continua quando quiser."}]}]}, ESPERA_ESCOLHA, id)
        with self._trava:
            if self._pedido == id:
                self._pedido = None
        if not self._minha(vez):
            return
        if not isinstance(r, dict):
            return self.recado(f"“{it['titulo']}” passou do limite e está parada, sem gastar mais nada. Quando quiser, diga para continuar ou acabar logo.", it["porVoz"],
                               cartao=self._resultado(it, "esperando", "Passou do limite de tokens e está parada.", VER), contar={"negativo": True})
        escolha = (r.get("respostas") or {}).get(pergunta)
        if escolha == ACABAR:
            self.acabar()
        elif escolha == CONTINUAR:
            self.continuar()

    def _entregar(self, it, vez, fase):
        """Confere e desenha o que está na pasta de trabalho. Levanta ErroMidia se o arquivo não serve."""
        pasta = Path(it["pasta"])
        kb = TIPOS[it["tipo"]]["kb"][1]
        c, b = self.c, it["briefing"]
        fonte, _ = midia_validar.ler(pasta / "trabalho", it["tipo"], kb, b.get("duracao") or 0, c["duracaoMaxima"])
        self._mudar(it, estado="desenhando", porcento=0, versao=it["versao"] + 1)
        r = self._desenhar({"tipo": it["tipo"], "fase": fase, "trabalho": str(pasta / "trabalho"), "saida": str(pasta), "nome": midia.nomeDeArquivo(it["titulo"]),
                            "marca": f"{fase}-{it['versao']}", "largura": b["largura"], "altura": b["altura"], "fps": 24, "kb": kb, "duracao": b.get("duracao") or 0,
                            "maximo": c["duracaoMaxima"], "narracao": bool(b.get("narracao")), "voz": self.config.get("voz") or {}, "ffmpeg": self._ffmpeg()}, it, vez)
        if fase == "previa":
            for antiga in pasta.glob("trabalho_previa*"):
                antiga.unlink(missing_ok=True)
            for a in (fonte, fonte.with_suffix(".mtl")):
                if a.is_file():
                    shutil.copyfile(a, pasta / f"trabalho_previa{a.suffix}")          # a versão final é escrita por cima: esta é a volta
            self._mudar(it, estado="previa", previa=r, acabando=False, visivel=True, resumo="", pendente=None)
            self.recado(f"A prévia de “{it['titulo']}” está na ilha. Gastou uns {mil(it['gasto'])} tokens. Quer a versão final, uns {mil(midia.estimar(it['tipo'])[1])} "
                        "a mais, ou essa já serve?", it["porVoz"],
                        cartao=self._resultado(it, "esperando", f"Gastou uns {mil(it['gasto'])} tokens. A versão final custa uns {mil(midia.estimar(it['tipo'])[1])} a mais.", VER),
                        contar={"pergunta": True})
        else:
            self._pronta(it, r)

    def _pronta(self, it, r):
        supervisor, pasta = it["supervisor"], Path(it["pasta"])
        for a in (*pasta.glob("trabalho_previa*"), pasta / "trabalho_claude.json"):
            a.unlink(missing_ok=True)
        self._mudar(it, estado="pronta", resultado=r, supervisor=False, acabando=False, visivel=False, pendente=None, resumo="")       # o resultado aparece na conversa
        texto = f"Pronto: “{it['titulo']}”, na pasta {pasta.parent.name}, em {pasta.name}."
        if r.get("aviso"):
            texto += f" {r['aviso']}"
        if supervisor:
            partes = ", ".join(f"{'prévia' if f == 'previa' else 'final'} {mil(n)}" for f, n in it["porFase"].items())
            minutos = max(1, round((time.time() - it["comecou"]) / 60))
            texto += (f" Relatório do modo supervisor: {mil(it['gasto'])} tokens novos ({partes}), {mil(it['lido'])} lidos do cache, "
                      f"{it['correcoes']} {'correção' if it['correcoes'] == 1 else 'correções'}, em {minutos} min. O limite normal voltou a valer.")
        elif not it["externa"]:
            texto += f" Gastou uns {mil(it['gasto'])} tokens da sua cota."
        self.recado(texto, it["porVoz"], cartao=self._resultado(it, "pronto", texto.partition(f"em {pasta.name}.")[2]),
                    contar={"fato": f"Ficou pronto: {TIPOS[it['tipo']]['nome']} “{it['titulo']}”." + (f" {r['aviso']}" if r.get("aviso") else ""), "pronta": f"Pronto: “{it['titulo']}”."})

    def _ffmpeg(self):
        dito = str(self.c.get("ffmpeg") or "").strip()
        return dito if dito and Path(dito).is_file() else shutil.which("ffmpeg") or ""

    def _desenhar(self, tarefa, it, vez):
        """Em outro processo, que pode travar ou cair sem levar o Jarvis."""
        ficha = Path(it["pasta"]) / "trabalho_desenho.json"
        ficha.write_text(json.dumps(tarefa, ensure_ascii=False), encoding="utf-8")
        env = {**os.environ, "PYTHONUTF8": "1", **({} if sys.platform == "win32" else {"QT_QPA_PLATFORM": "offscreen"})}
        with self._trava:
            if not self._minha(vez):
                raise Parado()
            p = self._desenho = subprocess.Popen([sys.executable, str(DESENHO), str(ficha)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                 stderr=subprocess.PIPE, env=env, creationflags=SEM_JANELA)
        venceu = []
        relogio = threading.Timer(TEMPO_DESENHO, lambda: (venceu.append(True), midia_externa.matar(p)))
        relogio.daemon = True
        relogio.start()
        erros = []
        t = threading.Thread(target=lambda: erros.append(p.stderr.read().decode("utf-8", "replace")), daemon=True)
        t.start()
        fim = {}
        try:
            for linha in p.stdout:
                try:
                    d = json.loads(linha)
                except ValueError:
                    continue
                if "porcento" in d:
                    self._mudarPorcento(it, d["porcento"])
                else:
                    fim = d
            p.wait()
            t.join(2)
        finally:
            relogio.cancel()
            with self._trava:
                parado, self._desenho = self._desenho is not p, None
            p.stdout.close()
            p.stderr.close()
            ficha.unlink(missing_ok=True)
        if parado or not self._minha(vez):
            raise Parado()
        if "pronto" in fim:
            return fim["pronto"]
        if fim.get("doDesenho"):
            raise ErroMidia(fim["erro"])
        if venceu:
            raise ErroMidia("o desenho demorou demais: use menos formas")
        ultima = ("".join(erros).strip().splitlines() or [f"o desenhista fechou com o código {p.returncode}"])[-1]
        raise OSError(fim.get("erro") or ultima[:200])

    def _mudarPorcento(self, it, n):
        it["porcento"] = n
        if time.monotonic() - self._mandado > 0.25:
            self._mostrar()

    def _deFora(self, it, vez):
        destino = Path(it["pasta"]) / f"{midia.nomeDeArquivo(it['titulo'])}.png"
        try:
            midia_externa.gerar(self.c, it["briefing"], destino, lambda: not self._minha(vez) or it["motivo"] == "parar")
        except (midia_externa.SemFerramenta, OSError) as erro:
            if self._minha(vez):
                self._mudar(it, estado="cancelada", motivo=f"A imagem não saiu: {erro}.")
                self.recado(f"A imagem “{it['titulo']}” não saiu: {erro}.", it["porVoz"], cartao=self._resultado(it, "falhou", f"{erro}."), contar={"negativo": True})
            return
        if self._minha(vez):
            self._mudar(it, fase="final")
            self._pronta(it, {"previa": str(destino), "principal": str(destino), "arquivos": [destino.name], "detalhe": ""})

    # ---------- as escolhas da pessoa ----------
    def _no(self, *estados):
        it = self.item
        return it if it and it["estado"] in estados else None

    def aprovar(self, ajuste=""):
        """Outro sim, para a versão cara. ajuste: o que ela quer diferente da prévia."""
        with self._trava:
            it = self._no("previa")
            if not it:
                return "Não há prévia esperando."
            if motivo := self.problema():
                return f"O Claude não está disponível: {motivo}."
            it["limite"] = midia.proximoLimite(it["gasto"], it["x"])
            ajuste = midia._linha(ajuste, 500)
            self._voltarPrevia(it)
            nome = TIPOS[it["tipo"]]["arquivo"]
            self._comecar(it, self._trabalhar, "final", f"Aprovado. fase: final, em {nome}, com Edit." + (f" A pessoa quer mudar: {ajuste}" if ajuste else ""))

    def aceitar(self):
        """A prévia já serve: desenha em tamanho final, sem chamar o Claude."""
        with self._trava:
            it = self._no("previa", "pausada")
            if not it or not it["previa"]:
                return "Não há prévia para usar."
            self._voltarPrevia(it)
            self._comecar(it, self._soDesenhar, "final")

    def _soDesenhar(self, it, vez, fase):
        it["fase"], it["pendente"] = fase, ""
        try:
            self._entregar(it, vez, fase)
        except Parado:
            self._pausar(it, vez, "Você parou no meio do desenho.", "")
        except ErroMidia as erro:
            self._pausar(it, vez, f"O desenho não saiu: {erro}.", self._correcao(erro))
        except (OSError, subprocess.SubprocessError) as erro:
            self._pausar(it, vez, f"Não consegui desenhar: {erro}.", "")

    @staticmethod
    def _voltarPrevia(it):
        pasta = Path(it["pasta"])
        nome = TIPOS[it["tipo"]]["arquivo"].partition(".")[0]
        for a in pasta.glob("trabalho_previa*"):
            shutil.copyfile(a, pasta / "trabalho" / f"{nome}{a.suffix}")

    def continuar(self):
        """Segue até o próximo múltiplo de X."""
        with self._trava:
            it = self._no("pausada")
            if not it:
                return "Não há criação parada."
            if it["externa"]:                  # o sim foi para a ferramenta de fora, e não para o Claude
                return DE_FORA
            if it["pendente"] == "":
                self._comecar(it, self._soDesenhar, it["fase"])
                return
            if motivo := self.problema():
                return f"O Claude não está disponível: {motivo}."
            it["limite"], it["acabando"] = midia.proximoLimite(it["gasto"], it["x"]), False
            self._comecar(it, self._trabalhar, it["fase"], it["pendente"] or midia.texto(it["briefing"], it["fase"]))

    def acabar(self):
        """Só o que falta para entregar, com um teto pequeno."""
        with self._trava:
            it = self._no("pausada")
            if not it:
                return "Não há criação parada."
            if it["externa"]:
                return DE_FORA
            if it["pendente"] == "":
                return self.continuar()
            if motivo := self.problema():
                return f"O Claude não está disponível: {motivo}."
            it["limite"], it["acabando"] = it["gasto"] + int(self.c["limiteAcabar"]), True
            nome = TIPOS[it["tipo"]]["arquivo"]
            fim = f"Acabe já: deixe {nome} válido e completo, o mais simples possível, sem detalhe novo. Se ele já estiver assim, só responda."
            self._comecar(it, self._trabalhar, it["fase"], fim if it["temSessao"] else f"{midia.texto(it['briefing'], it['fase'])}\n{fim}")

    def parar(self):
        """Para agora e guarda: dá para continuar depois."""
        with self._trava:
            it, s, p = self._no(*TRABALHANDO), self._sessao, self._desenho
            if not it:
                return "Não há nada rodando."
            if it["externa"]:
                it["motivo"] = "parar"
            self._desenho = None
        if s:
            s.parar()
        elif p:
            midia_externa.matar(p)

    def cancelar(self):
        with self._trava:
            it = self._no("previa", "pausada", *TRABALHANDO)
            if not it:
                return "Não há criação para cancelar."
            self._vez += 1
            s, p, pedido, self._desenho, self._pedido, self._gasto = self._sessao, self._desenho, self._pedido, None, None, None
        if s:
            s.parar()
        if p:
            midia_externa.matar(p)
            p.wait(5)
        if pedido:
            self.ponte.cancelar(pedido)
        self._limpar(it)
        self._mudar(it, estado="cancelada", motivo="Cancelada. Os rascunhos foram apagados.", supervisor=False, previa=None, visivel=False)

    @staticmethod
    def _limpar(it):
        """Apaga o que é só nosso: os rascunhos. A pasta da criação sai se ficou vazia."""
        if not it.get("pasta"):
            return
        pasta = Path(it["pasta"])
        shutil.rmtree(pasta / "trabalho", ignore_errors=True)
        for a in (*pasta.glob("trabalho_*"), *pasta.glob("*.parte.*"), *pasta.glob("*.som.mp4")):       # o desenhista morto no meio deixa o pedaço
            try:
                a.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            pasta.rmdir()
        except OSError:                # há um resultado dentro
            pass

    def supervisor(self, ligar):
        """Só chamado com a frase da pessoa conferida. Vale para a criação atual."""
        with self._trava:
            it = self._no("previa", "pausada", *TRABALHANDO)
            if not it or it["externa"]:
                return "Não há criação do Claude em andamento."
            gasto = self._gasto if self._gasto is not None else it["gasto"]
            it["limite"] = it["limite"] if ligar else midia.proximoLimite(gasto, it["x"])
            self._mudar(it, supervisor=ligar)

    def mostrar(self, sim=True):
        with self._trava:
            if not self.item or self.item["estado"] == "cancelada":
                return "Não há mídia para mostrar."
            self._mudar(self.item, visivel=sim)

    def abrir(self, pasta=False):
        """Abre o resultado no programa padrão do Windows, ou a pasta dele. Só o que esta criação gerou."""
        it = self.item
        r = (it or {}).get("resultado")
        if not it or not it["pasta"] or not r and not pasta:
            return "Ainda não há um arquivo final para abrir."
        alvo = Path(it["pasta"]) if pasta else Path(r["principal"])
        if not alvo.exists():
            return f"{alvo.name} não está mais lá."
        try:
            self.abrirNoPc(alvo)
        except OSError as erro:
            return f"Não consegui abrir {alvo.name}: {erro}."

    @staticmethod
    def _abrirNoWindows(alvo):
        if not hasattr(os, "startfile"):
            raise OSError("só sei abrir no Windows")
        os.startfile(str(alvo))

    def skills(self):
        """Com uma escolha esperando a pessoa, a skill fica à mão: ela pode dizer só "continua" ou "gostei"."""
        return {"midia"} if self._no("previa", "pausada") else set()

    def resumo(self):
        """Para o modelo contar à pessoa."""
        it = self.item
        if not it:
            return "Não há nenhuma criação de mídia."
        gasto = self._gasto if self._gasto is not None else it["gasto"]
        estado = {"aprovar": "esperando o sim na ilha", "criando": "o Claude está escrevendo", "desenhando": "desenhando neste PC", "previa": "prévia pronta, esperando a escolha",
                  "pausada": "parada", "pronta": "pronta", "cancelada": "cancelada"}[it["estado"]]
        return (f"“{it['titulo']}” ({TIPOS[it['tipo']]['nome']}): {estado}." + (f" {it['motivo']}" if it["motivo"] else "")
                + ("" if it["externa"] else f" Gastou uns {mil(gasto)} tokens" + (", no modo supervisor, sem limite." if it["supervisor"] else f", e o limite é {mil(it['limite'])}."))
                + (f" Está em {it['pasta']}." if it["resultado"] else ""))

    ACOES = {"MIDIA_APROVAR": lambda self, d: self.aprovar(str(d.get("ajuste") or "")), "MIDIA_ACEITAR": lambda self, d: self.aceitar(),
             "MIDIA_CONTINUAR": lambda self, d: self.continuar(), "MIDIA_ACABAR": lambda self, d: self.acabar(), "MIDIA_PARAR": lambda self, d: self.parar(),
             "MIDIA_CANCELAR": lambda self, d: self.cancelar(), "MIDIA_FECHAR": lambda self, d: self.mostrar(False), "MIDIA_VER": lambda self, d: self.mostrar(), "MIDIA_ABRIR": lambda self, d: self.abrir(),
             "MIDIA_PASTA": lambda self, d: self.abrir(pasta=True)}

    def receber(self, acao, dados):
        """Os botões da ilha. Em outra thread: matar um processo pode demorar, e a ponte não espera."""
        if acao not in self.ACOES:
            return

        def fazer():
            if aviso := self.ACOES[acao](self, dados):
                self.ponte.avisar("AVISO", {"origem": "agente", "titulo": "Mídia", "texto": aviso})
                self._nota = aviso                 # com a ilha aberta o aviso do alto não aparece: vai no próprio modal
                self._mostrar()
        threading.Thread(target=fazer, daemon=True).start()

    def fechar(self):
        """O Jarvis vai fechar: a sessão morre e a criação fica guardada, parada."""
        with self._trava:
            self._vez += 1
            s, p, it = self._sessao, self._desenho, self._no(*TRABALHANDO)
            if it and self._gasto is not None:
                it["gasto"] = self._gasto
            if it and s and s.contador.mensagens:
                it["temSessao"] = True             # guardado já: a linha de execução da sessão pode não chegar a tempo
        if s:
            s.parar()
        if p:
            midia_externa.matar(p)
        midia_externa.fechar()
        if it:
            self._mudar(it, estado="pausada", motivo="O Jarvis fechou no meio desta criação.")
