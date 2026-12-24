"""Testes da limpeza de e-mail (model/email/limpeza.py, a skill limpeza_email e a tela), com uma caixa FALSA: nada é movido de verdade.
Rode na pasta do projeto:  python testes/test_limpeza.py -v"""
import time
import unittest
from unittest import mock

from test_correio import CaixaEmail, ComCorreio, Falhou, PonteFalsa, correio, cofre
from test_skills_pc import SKILLS, Base, contexto_agente, f
from model.email import categorias, limpeza

DIA = 86_400_000


class Servidor:
    """Uma conta de mentira, com pastas de verdade: {pasta: {id: e-mail}}."""
    def __init__(self, conta, segredo, guardar=None):
        self.pastas_, self.nomes, self.n, self.diz, self.cai = {"": {}, "T": {}}, {"": "INBOX", "T": "Trash"}, 0, True, None
        self.rotulos = None

    def conferir(self):
        pass

    def chega(self, de, assunto, dias=1, promo=False, estrela=False, pasta=""):
        self.n += 1
        self.pastas_[pasta][f"{pasta}{self.n}"] = {"de": de, "deNome": "", "assunto": assunto, "data": time.time() * 1000 - dias * DIA, "promo": promo,
                                                   "estrela": estrela, "messageId": f"<{self.n}@x>"}

    def pastas(self):
        return [{"id": i, "papel": {"": "entrada", "T": "lixeira"}.get(i, ""), "nome": n, "naoLidos": 0} for i, n in self.nomes.items()]

    def varrer(self, pasta, aoAndar, limite=None):
        aoAndar(1, 1)
        return [{**e, "id": i} for i, e in self.pastas_[pasta].items()][:limite]

    def criarPasta(self, nome):
        achada = next((i for i, n in self.nomes.items() if n.lower() == nome.lower()), None)
        if achada is None:
            achada = nome
            self.nomes[nome], self.pastas_[nome] = nome, {}
        return achada

    def moverVarios(self, ids, destino):
        if self.cai is not None:
            self.cai -= 1
            if self.cai < 0:
                raise Falhou("caiu")
        foram = {}
        for i in ids:
            for p in self.pastas_.values():
                if i in p:
                    self.n += 1
                    novo = f"{destino}{self.n}"
                    self.pastas_[destino][novo] = p.pop(i)
                    foram[i] = novo if self.diz else None
                    break
        return foram

    def marcadores(self, ids):
        """Só nos testes que ligam .rotulos: aí é o Gmail, com o mesmo e-mail em vários marcadores."""
        if self.rotulos is None:
            return None
        if isinstance(self.rotulos, Exception):
            raise self.rotulos
        porId = {i: e["assunto"] for p in self.pastas_.values() for i, e in p.items()}
        return {i: self.rotulos.get(porId[i], []) for i in ids if self.rotulos.get(porId[i], []) is not None}

    def acharMensagens(self, pasta, messageIds):
        return {e["messageId"]: i for i, e in self.pastas_[pasta].items() if e["messageId"] in messageIds}

    def em(self, pasta):
        return sorted(e["assunto"] for e in self.pastas_.get(pasta, {}).values())


class ComLimpeza(ComCorreio):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(correio.TIPOS, {"imap": Servidor})
        p.start()
        self.addCleanup(p.stop)
        self.l = limpeza.Limpeza(self.c)
        self.id, self.s = self.nova()

    def encher(self):
        for e in (("loja@x.com", "50% OFF", 40, True), ("loja@x.com", "Só hoje", 5, True), ("loja@x.com", "Favorita", 90, True, True),
                  ("conta@app.com", "Seu código de verificação é 1234", 60, True), ("banco@x.com", "Alerta de segurança", 50),
                  ("prof@aluno.uni.edu.br", "Prova", 100), ("mae@x.com", "Almoço domingo", 400), ("loja@x.com", "Alerta de ofertas", 31, True)):
            self.s.chega(*e)


class TestRegras(ComLimpeza):
    def test_as_quatro_regras_e_o_resto_fica(self):
        self.encher()
        p = self.l.simular(self.id)
        self.assertEqual({i["assunto"]: i["destino"] for i in p["itens"]}, {
            "50% OFF": "", "Só hoje": "Ads", "Seu código de verificação é 1234": "Verify", "Alerta de segurança": "Alerts", "Prova": "University",
            "Alerta de ofertas": ""})
        self.assertEqual((p["ficam"], p["estrela"], p["criar"]), (2, 1, ["Ads", "Alerts", "University", "Verify"]))
        self.assertEqual((len(self.s.pastas_[""]), list(self.s.nomes)), (8, ["", "T"]))       # simular não muda nada

    def test_exatamente_30_dias_vai_para_a_lixeira_e_sem_data_nao(self):
        self.s.chega("a@x.com", "trinta", 30.01, True)
        self.s.chega("a@x.com", "vinte e nove", 29.9, True)
        self.s.chega("a@x.com", "sem data", 0, True)
        list(self.s.pastas_[""].values())[-1]["data"] = 0
        self.assertEqual({i["assunto"]: i["destino"] for i in self.l.simular(self.id)["itens"]}, {"trinta": "", "vinte e nove": "Ads", "sem data": "Ads"})

    def test_o_marcador_com_prazo_tambem_envelhece(self):
        self.s.criarPasta("ads")
        self.s.chega("a@x.com", "velho", 45, True, pasta="ads")
        self.s.chega("a@x.com", "novo", 3, True, pasta="ads")
        p = self.l.simular(self.id)
        self.assertEqual([(i["assunto"], i["destino"], i["pasta"]) for i in p["itens"]], [("velho", "", "ads")])
        self.assertEqual((p["ficam"], p["criar"]), (0, []))

    def test_no_gmail_o_que_esta_num_marcador_da_pessoa_nao_vai_para_a_lixeira(self):
        for assunto in ("viagem", "solta", "na Ads", "sem resposta"):
            self.s.chega("a@x.com", assunto, 45, True)
        self.s.criarPasta("Ads")
        self.s.chega("a@x.com", "velha guardada", 60, True, pasta="Ads")
        self.s.chega("a@x.com", "velha", 60, True, pasta="Ads")
        self.s.rotulos = {"viagem": ["Viagem 2025"], "na Ads": ["Ads"], "sem resposta": None, "velha guardada": ["Ads", "Recibos/2025"], "velha": ["Ads"]}
        p = self.l.simular(self.id)
        self.assertEqual([(i["i"], i["assunto"], i["destino"]) for i in p["itens"]], [(0, "solta", ""), (1, "na Ads", ""), (2, "velha", "")])
        self.assertEqual((p["guardados"], p["semSaber"], p["ficam"]), (2, 1, 2))
        self.assertEqual(self.l.sobraram(p), "2 e-mails iriam para a lixeira e ficam: estão também num marcador seu. "
                                             "1 e-mail iria para a lixeira e fica: não consegui ver os marcadores dele.")
        self.assertEqual(self.l.executar(self.id, p["id"])["lixeira"], 3)
        self.assertEqual((self.s.em(""), self.s.em("Ads")), (["sem resposta", "viagem"], ["velha guardada"]))

    def test_sem_saber_dos_marcadores_nada_vai_para_a_lixeira(self):
        self.encher()
        self.s.rotulos = Falhou("caiu")
        p = self.l.simular(self.id)
        self.assertEqual(({i["destino"] for i in p["itens"]}, p["semSaber"]), ({"Ads", "Alerts", "University", "Verify"}, 2))
        with mock.patch.object(limpeza.correio, "atual", self.c):
            self.assertEqual(self.l.sobraram({}), "")

    def test_o_fim_de_um_endereco_nao_e_um_dominio(self):
        for ruim in ("com.br", ".com.br", "@com.br", ".com", ".br", "co.uk", "gov.br", "loja.com.br, net.br", "com.pt", "ong.br", "co.jp", ".xyz"):
            with self.assertRaisesRegex(Falhou, "fim de milhares", msg=ruim):
                self.l.salvarRegra("propaganda", remetentes=ruim)
        for bom in (".edu, .edu.br", "usp.br", "loja.com.br", "gmail.com", "web.de", "x.co", "receita.fazenda.gov.br", "a@com.br"):
            self.l.salvarRegra("propaganda", remetentes=bom)
        for r in self.l.regras():              # as de fábrica podem ser salvas de novo pela tela, como estão
            self.l.salvarRegra(r["id"], remetentes=", ".join(r["remetentes"]))
        self.l.proteger("gov.br")              # proteger demais não apaga nada

    def test_mudar_regras(self):
        self.encher()
        self.l.salvarRegra("propaganda", dias="60")
        self.l.salvarRegra("universidade", remetentes="usp.br, @unicamp.br")
        nova = self.l.salvarRegra(nome="Família", marcador="Pessoal/Família", remetentes=["mae@x.com"])
        self.assertEqual([r["id"] for r in self.l.regras()][-2:], [nova["id"], "propaganda"])
        self.l.proteger("LOJA@x.com")
        self.assertEqual({i["assunto"]: i["destino"] for i in self.l.simular(self.id)["itens"]}, {
            "Seu código de verificação é 1234": "Verify", "Alerta de segurança": "Alerts", "Almoço domingo": "Pessoal/Família"})
        self.assertEqual(self.l.acharRegra("a regra de propaganda")["id"], "propaganda")
        self.assertEqual(self.l.acharRegra("Ads")["id"], "propaganda")
        self.l.removerRegra(nova["id"])
        self.assertEqual(len(self.l.regras()), 4)
        for ruim in ({"marcador": "Lixeira"}, {"marcador": 'a"b'}, {"dias": "x"}, {"dias": -1}, {"remetentes": "com espaço"}, {"remetentes": "com"},
                     {"palavras": "ok"}, {"nome": "Alertas"}, {"nome": ""}, {"marcador": "", "dias": 0}):
            with self.assertRaises(Falhou, msg=ruim):
                self.l.salvarRegra("propaganda", **ruim)

    def test_dominio_nao_pega_parecidos(self):
        for endereco, sim in (("a@usp.br", True), ("a@ime.usp.br", True), ("a@fakeusp.br", False), ("a@usp.br.mal.com", False), ("x@y.com", True), ("zx@y.com", False)):
            self.assertEqual(limpeza._de(endereco, ["usp.br", "x@y.com"]), sim, endereco)


class TestFazer(ComLimpeza):
    def test_limpar_e_desfazer(self):
        self.l.aprender(False)                 # desfazer duas vezes a mesma ensinaria
        for diz in (True, False):              # o servidor diz ou não o id novo
            with self.subTest(diz=diz):
                self.s.pastas_ = {p: {} for p in self.s.pastas_}
                self.s.diz = diz
                self.encher()
                antes = self.s.em("")
                p = self.l.simular(self.id)
                r = self.l.executar(self.id, p["id"], fora=[next(i["i"] for i in p["itens"] if i["assunto"] == "Alerta de ofertas")])
                self.assertEqual(r, {"movidos": 4, "lixeira": 1, "faltaram": 0, "erro": "", "aprendeu": []})
                self.assertEqual((self.s.em("T"), self.s.em("Ads"), self.s.em("")), (["50% OFF"], ["Só hoje"], ["Alerta de ofertas", "Almoço domingo", "Favorita"]))
                with self.assertRaises(Falhou):
                    self.l.executar(self.id, p["id"])                # a mesma simulação não vale duas vezes
                self.assertNotIn("50% OFF", self.l.arquivoFeitas.read_text(encoding="utf-8"))
                u = limpeza.Limpeza(self.c).ultima(self.id)          # vale também depois de reabrir o Jarvis
                self.assertEqual(self.l.desfazer(self.id, u["id"]), {"voltaram": 5, "faltaram": 0, "erro": "", "aprendeu": []})
                self.assertEqual((self.s.em(""), self.l.ultima(self.id)), (antes, None))

    def test_regra_mudada_invalida_a_simulacao(self):
        self.encher()
        p = self.l.simular(self.id)
        self.l.salvarRegra("propaganda", dias=10)
        with self.assertRaisesRegex(Falhou, "simule de novo"):
            self.l.executar(self.id, p["id"])
        self.assertEqual(len(self.s.pastas_[""]), 8)

    def test_queda_no_meio_pode_ser_desfeita(self):
        self.encher()
        p, self.s.cai = self.l.simular(self.id), 2
        r = self.l.executar(self.id, p["id"])
        self.assertEqual(r["erro"], "caiu")
        self.assertGreater(r["faltaram"], 0)
        self.s.cai = 1
        u = self.l.ultima(self.id)
        self.assertEqual(self.l.desfazer(self.id, u["id"])["erro"], "caiu")
        self.s.cai = None
        self.l.desfazer(self.id, self.l.ultima(self.id)["id"])
        self.assertEqual(len(self.s.pastas_[""]), 8)

    def test_sem_registro_nao_mexe(self):
        self.encher()
        p = self.l.simular(self.id)
        self.trocar(cofre, "fechar", mock.Mock(side_effect=OSError))
        with self.assertRaisesRegex(Falhou, "registro"):
            self.l.executar(self.id, p["id"])
        self.assertEqual(len(self.s.pastas_[""]), 8)

    def test_queda_no_meio_registra_so_o_que_pode_ter_ido(self):
        for n in range(3):
            self.s.chega("a@x.com", f"velho {n}", 60 + n, True)
        with mock.patch.object(limpeza, "LOTE", 1):
            p, self.s.cai = self.l.simular(self.id), 1
            self.assertEqual(self.l.executar(self.id, p["id"])["lixeira"], 1)
            u = self.l.ultima(self.id)
            self.assertEqual(len(u["itens"]), 2)                     # o que foi, e o lote em que caiu
            self.s.cai = None
            self.assertEqual(self.l.desfazer(self.id, u["id"])["voltaram"], 1)
        self.assertEqual(len(self.s.pastas_[""]), 3)

    def test_o_que_esta_na_entrada_nao_vai_pela_copia_do_marcador(self):
        self.s.criarPasta("Ads")
        self.s.chega("mae@x.com", "guardei em Ads", 90)               # nenhuma regra a tira da entrada
        self.s.pastas_["Ads"]["A9"] = next(iter(self.s.pastas_[""].values()))      # no Gmail é o mesmo e-mail nos dois lugares
        for completa in (False, True):
            self.assertEqual(self.l.simular(self.id, completa=completa)["itens"], [], completa)

    def test_remover_a_conta_apaga_o_registro(self):
        self.encher()
        self.l.executar(self.id, self.l.simular(self.id)["id"])
        self.c.remover(self.id)
        self.assertEqual(self.l._feitas(), [])


class TestCategorias(ComLimpeza):
    def encher(self):
        for n in range(4):
            self.s.chega("avisos@nubank.com.br", "Seu resumo chegou", n)
            self.s.chega(f"loja@mail.padaria{n}.com.br", f"Pedido {n}1234 confirmado", 50, True)       # descadastro, mas é um recibo
            self.s.chega("oi@acme.com.br", f"Projeto fase {n}", n)
            self.s.chega("x@estranho.net", f"Zzz {n}", n)
            self.s.chega("amiga@gmail.com", "Fatura do jantar", n)
        self.s.chega("nao-responda@latam.com", "Oi", 2)
        self.s.chega("a@nubank.com.br", "Com estrela", 2, estrela=True)
        self.s.chega("loja@x.com", "50% OFF", 40, True)

    def modelo(self, texto):
        self.perguntas_ = getattr(self, "perguntas_", []) + [texto]
        quem = {q: n for n, q in __import__("re").findall(r"(?m)^(\d+)\. (\S+) \|", texto)}
        return f"{quem['acme.com.br']}. **Trabalho**\n{quem['estranho.net']}. Nenhuma\n99. Compras\nlixo"

    def test_categoria_pelo_servico_e_pelo_assunto(self):
        for de, assunto, certa in (("a@email.nubank.com.br", "oi", "financas"), ("a@classroom.google.com", "x", "estudos"), ("a@accounts.google.com", "x", "tecnologia"),
                                   ("a@bb.com.br", "x", "financas"), ("a@x.com", "x", "social"), ("a@fedex.com", "x", None), ("a@escola.sp.gov.br", "x", "governo"),
                                   ("a@github.com", "Pull request: corrige entrega do pedido", "tecnologia"), ("a@loja.com", "sua fatura chegou", "financas"),
                                   ("a@loja.com", "seu pedido saiu para entrega", "compras"), ("a@clinica.com", "consulta confirmada", "saude"),
                                   ("ana@gmail.com", "fatura", None), ("a@loja.com", "bom dia", None), ("torto", "fatura", None), ("a@uber.nubanco.com", "x", None)):
            self.assertEqual(categorias.categoria(de, assunto), certa, (de, assunto))
        self.assertLessEqual(len(categorias.CATEGORIAS), 12)
        for c, (nome, *_) in categorias.CATEGORIAS.items():
            limpeza._marcador(nome)

    def test_sugerir_aceitar_limpar(self):
        self.encher()
        self.l.perguntar = self.modelo
        p = self.l.propor([self.id])
        self.assertEqual({x["id"]: (x["quantos"], x["remetentes"]) for x in p["categorias"]},
                         {"financas": (4, []), "compras": (4, []), "trabalho": (4, ["acme.com.br"])})        # viagens só tem 1: não vale uma pasta
        self.assertEqual((p["vistos"], p["comRegra"], p["sobram"], p["semModelo"]), (23, 1, 10, 0))
        self.assertNotIn("gmail", "".join(self.perguntas_))
        self.assertEqual((len(self.l.regras()), len(self.s.pastas_[""])), (4, 23))                           # propor não muda nada
        feitas = self.l.aceitar(p["id"], {"financas", "trabalho", "compras"}, {"financas": "Dinheiro"})
        self.assertEqual([r["marcador"] for r in feitas], ["Dinheiro", "Pedidos e compras", "Trabalho"])
        with self.assertRaises(Falhou):
            self.l.aceitar(p["id"])
        s = self.l.simular(self.id)
        self.assertEqual(sorted((r, d, n) for r, d, n in self.l.resumo(s["itens"])),
                         [("Dinheiro", "Dinheiro", 4), ("Pedidos e compras", "Pedidos e compras", 4), ("Propaganda", "", 1), ("Trabalho", "Trabalho", 4)])
        self.l.executar(self.id, s["id"])
        self.assertEqual(len(self.s.pastas_[""]), 10)
        self.assertEqual(self.l.propor([self.id])["categorias"], [])
        self.l.desfazer(self.id, self.l.ultima(self.id)["id"])
        self.assertEqual(len(self.s.pastas_[""]), 23)

    def test_as_regras_da_pessoa_valem_antes(self):
        self.s.chega("a@nubank.com.br", "x")
        self.l.perguntar = None
        self.assertEqual(self.l.propor([self.id])["categorias"], [])
        self.l.salvarRegra(nome="Finanças", marcador="Banco", remetentes=["itau.com.br"])
        p = self.l.propor([self.id])
        self.assertEqual([(x["nome"], x["existe"], x["quantos"]) for x in p["categorias"]], [("Finanças", True, 1)])      # completa a dela, não cria outra
        self.l.aceitar(p["id"])
        self.assertEqual(len(self.l.regras()), 5)
        self.assertEqual(self.l.simular(self.id)["itens"][0]["destino"], "Banco")
        self.l.salvarRegra(nome="Nu", marcador="Nu", remetentes=["nubank.com.br"])
        self.assertEqual(self.l.simular(self.id)["itens"][0]["destino"], "Nu")

    def test_sem_o_modelo_o_resto_fica(self):
        self.encher()
        self.l.perguntar = mock.Mock(side_effect=OSError)
        p = self.l.propor([self.id])
        self.assertEqual(([x["id"] for x in p["categorias"]], p["semModelo"], p["sobram"]), (["financas", "compras"], 2, 14))

    def test_uma_conta_fora_do_ar(self):
        outra, s = self.nova("b@x.com")
        s.varrer = mock.Mock(side_effect=Falhou("caiu"))
        self.encher()
        p = self.l.propor([outra, self.id])
        self.assertEqual((len(p["erros"]), p["vistos"]), (1, 23))
        with self.assertRaisesRegex(Falhou, "caiu"):
            self.l.propor([outra])

    def test_recibo_nao_e_propaganda(self):
        for assunto, recibo in (("Sua fatura de dezembro", True), ("Pedido nº 12345 enviado", True), ("Your order has shipped", True), ("Boleto disponível", True),
                                ("Compre agora com 50% OFF", False), ("Faça seu pedido hoje", False), ("Reserva especial de vinhos", False)):
            self.assertEqual(bool(limpeza.RECIBO.search(limpeza.semAcento(assunto))), recibo, assunto)


class TestCompleta(ComLimpeza):
    def montar(self):
        self.s.nomes["E"], self.s.pastas_["E"] = "Sent", {}
        self.s.pastas = lambda: [{"id": i, "papel": {"": "entrada", "T": "lixeira", "E": "enviados"}.get(i, ""), "nome": n, "naoLidos": 0} for i, n in self.s.nomes.items()]
        for p in ("Ads", "Clientes", "Finanças"):
            self.s.criarPasta(p)
        self.l.proposta = {"id": "q", "categorias": [{"id": "financas", "nome": "Finanças", "existe": False, "sua": "", "pastas": {}, "remetentes": [], "contas": []}]}
        self.l.aceitar("q")
        self.s.chega("a@nubank.com.br", "entrada")
        self.s.chega("a@nubank.com.br", "em clientes", pasta="Clientes")
        self.s.chega("oi@loja.com", "promo velha em clientes", 90, True, pasta="Clientes")
        self.s.chega("oi@acme.com.br", "cliente", pasta="Clientes")
        self.s.chega("a@nubank.com.br", "com estrela", estrela=True, pasta="Clientes")
        self.s.chega("a@nubank.com.br", "Sua fatura de dezembro", 90, True, pasta="Ads")            # caiu em Ads antes das categorias
        self.s.chega("oi@loja.com", "velha", 90, True, pasta="Ads")
        self.s.chega("oi@loja.com", "nova", 1, True, pasta="Ads")
        self.s.chega("a@nubank.com.br", "no lugar", pasta="Finanças")
        self.s.chega("a@nubank.com.br", "enviado", pasta="E")

    def grupos(self, p):
        return {(g["origem"], g["destino"]): (g["n"], g["sua"]) for g in p["grupos"]}

    def test_so_sai_das_pastas_dela_se_ela_ligar(self):
        self.montar()
        p = self.l.simular(self.id, completa=True)
        self.assertEqual(self.grupos(p), {("", "Finanças"): (1, False), ("Ads", "Finanças"): (1, False), ("Ads", ""): (1, False),
                                          ("Clientes", "Finanças"): (1, True), ("Clientes", ""): (1, True)})
        self.assertEqual((p["olhados"], p["pastas"], p["criar"]), (8, 3, []))
        antes = {q: self.s.em(q) for q in self.s.pastas_}
        r = self.l.executar(self.id, p["id"])
        self.assertEqual((r["movidos"], r["lixeira"], r["aprendeu"]), (2, 1, []))
        self.assertEqual(self.s.em("Clientes"), antes["Clientes"])
        self.l.desfazer(self.id, self.l.ultima(self.id)["id"])
        self.assertEqual({q: self.s.em(q) for q in self.s.pastas_}, antes)
        self.assertEqual(self.l.aprendido()["lista"], [])
        p = self.l.simular(self.id, completa=True)
        quero = next(g["g"] for g in p["grupos"] if (g["origem"], g["destino"]) == ("Clientes", "Finanças"))
        self.assertEqual(self.l.executar(self.id, p["id"], grupos=[quero])["movidos"], 1)
        self.assertEqual((self.s.em("Clientes"), self.s.em("E")), (["cliente", "com estrela", "promo velha em clientes"], ["enviado"]))

    def test_pasta_criada_pela_limpeza_nao_e_dela(self):
        self.s.chega("a@nubank.com.br", "x")
        self.l.salvarRegra(nome="Banco", marcador="Banco", remetentes=["nubank.com.br"])
        self.l.executar(self.id, self.l.simular(self.id)["id"])
        self.l.salvarRegra(self.l.acharRegra("Banco")["id"], marcador="Grana")
        p = self.l.simular(self.id, completa=True)
        self.assertEqual(self.grupos(p), {("Banco", "Grana"): (1, False)})

    def test_gmail_o_mesmo_email_em_varios_marcadores(self):
        self.montar()
        self.s.chega("oi@loja.com", "promo que ela guardou", 90, True)
        igual = next(e for e in self.s.pastas_[""].values() if e["assunto"].startswith("promo que"))
        self.s.pastas_["Clientes"]["C9"] = self.s.pastas_["Ads"]["A9"] = igual
        p = self.l.simular(self.id, completa=True)
        # guardado em Clientes: nem da entrada, nem de Ads vai para a lixeira
        self.assertEqual([(i["origem"], i["destino"]) for i in p["itens"] if i["assunto"] == igual["assunto"]], [("", "Ads"), ("Clientes", "")])

    def test_parar(self):
        self.montar()
        with self.assertRaisesRegex(Falhou, "parei"):
            self.l.simular(self.id, lambda *a: self.l.parar(), completa=True)
        p = self.l.simular(self.id, completa=True)
        r = self.l.executar(self.id, p["id"], aoAndar=lambda *a: self.l.parar())
        self.assertIn("parar", r["erro"])
        self.assertEqual(r["movidos"] + r["lixeira"], 1)
        self.assertEqual(self.l.desfazer(self.id, self.l.ultima(self.id)["id"])["voltaram"], 1)

    def test_pasta_que_nao_abre_e_limite(self):
        self.montar()
        ler = self.s.varrer
        self.s.varrer = lambda pasta, *a: (_ for _ in ()).throw(Falhou("x")) if pasta == "Ads" else ler(pasta, *a)
        with mock.patch.object(limpeza, "MAIOR", 2):
            p = self.l.simular(self.id, completa=True)
        self.assertEqual((p["puladas"], len(p["itens"]), p["cortado"]), (["Ads"], 2, 1))

    def test_guardado_numa_pasta_que_nao_abre(self):
        self.s.criarPasta("Clientes")
        self.s.chega("oi@loja.com", "contrato", 90, True)
        self.s.chega("oi@loja.com", "oferta", 90, True)
        self.s.rotulos, ler = {"contrato": ["Clientes"]}, self.s.varrer
        self.s.varrer = lambda pasta, *a: (_ for _ in ()).throw(Falhou("x")) if pasta == "Clientes" else ler(pasta, *a)
        p = self.l.simular(self.id, completa=True)
        self.assertEqual(([(i["assunto"], i["destino"], i["g"]) for i in p["itens"]], p["guardados"]), ([("oferta", "", 0)], 1))


class TestHabitos(ComLimpeza):
    def test_reaproveita_as_pastas_de_cada_conta(self):
        outra, s2 = self.nova("b@x.com")
        self.s.criarPasta("Banco")
        s2.criarPasta("Coisas/Financeiro")
        for s in (self.s, s2):
            s.chega("a@nubank.com.br", "x")
        s2.criarPasta("Diversos")
        for n in range(6):                     # o nome não diz, mas o conteúdo sim
            s2.chega("a@github.com", f"pr {n}", pasta="Diversos")
        s2.chega("a@gitlab.com", "x")
        p = self.l.propor([self.id, outra])
        self.assertEqual([(x["id"], x["sua"], x["quantos"]) for x in p["categorias"]], [("financas", "Banco, Coisas/Financeiro", 2), ("tecnologia", "Diversos", 1)])
        self.l.aceitar(p["id"])
        planos = [self.l.simular(c) for c in (self.id, outra)]
        self.assertEqual([sorted(i["destino"] for i in x["itens"]) for x in planos], [["Banco"], ["Coisas/Financeiro", "Diversos"]])
        self.assertEqual([x["criar"] for x in planos], [[], []])                                            # nenhuma pasta nova
        r = self.l.acharRegra("Finanças")
        self.assertEqual(self.l.salvarRegra(r["id"], nome="Grana", marcador="Banco")["porConta"], {outra: "Coisas/Financeiro"})
        self.assertNotIn("porConta", self.l.salvarRegra(r["id"], marcador="Grana"))

    def test_aprende_onde_a_pessoa_guarda(self):
        outra, s2 = self.nova("b@x.com")
        for p in ("Clientes", "Ads", "Outra"):
            self.s.criarPasta(p)
        for n in range(3):
            self.s.chega("oi@acme.com.br", f"p{n}", pasta="Clientes")
            self.s.chega("oi@loja.com", f"p{n}", pasta="Ads")          # Ads não ensina
            self.s.chega("oi@dividido.com", f"p{n}", pasta="Clientes")
            self.s.chega("oi@dividido.com", f"p{n}", pasta="Outra")
        for n in range(2):
            self.s.chega("bia@gmail.com", f"p{n}", pasta="Clientes")
        for s in (self.s, s2):
            for de in ("novo@acme.com.br", "bia@gmail.com", "ana@gmail.com", "oi@loja.com", "oi@dividido.com"):
                s.chega(de, "oi")
        p = self.l.propor([self.id, outra])
        self.assertEqual([(x["id"], x["quantos"], sorted(x["remetentes"])) for x in p["categorias"]], [("pasta:clientes", 2, ["acme.com.br", "bia@gmail.com"])])
        self.l.aceitar(p["id"])
        self.assertEqual({i["de"] for i in self.l.simular(self.id)["itens"]}, {"novo@acme.com.br", "bia@gmail.com"})
        self.assertEqual(self.l.simular(outra)["itens"], [])            # lá não existe a pasta: não cria
        self.assertEqual(self.l.propor([self.id, outra])["categorias"], [])

    def ads(self, n, de="oi@loja.com"):
        for _ in range(n):
            self.s.chega(de, "50% OFF", 2, True)

    def limpar(self, tirar=()):
        p = self.l.simular(self.id)
        return self.l.executar(self.id, p["id"], [i["i"] for i in p["itens"] if i["de"] in tirar])

    def test_aprende_com_o_que_ela_tira(self):
        self.ads(1)
        self.ads(1, "a@outra.com")
        self.assertEqual(self.limpar(["oi@loja.com"])["aprendeu"], [])
        self.assertEqual([(x["quem"], x["vale"]) for x in self.l.aprendido()["lista"]], [("loja.com", False)])       # até o sinal está à vista
        self.ads(1, "a@outra.com")
        self.assertIn("loja.com ficam na entrada", self.limpar(["oi@loja.com"])["aprendeu"][0])
        self.ads(2)
        self.assertEqual(self.l.simular(self.id)["itens"], [])
        self.l.esquecer([self.l.aprendido()["lista"][0]["id"]])
        self.assertEqual(len(self.l.simular(self.id)["itens"]), 3)
        with self.assertRaises(Falhou):
            self.l.esquecer(["x"])

    def test_tirar_so_um_nao_ensina(self):
        self.ads(5)
        self.l.executar(self.id, self.l.simular(self.id)["id"], [0, 1, 2])
        self.assertEqual(self.l.aprendido()["lista"], [])

    def test_desfazer_ensina_so_nas_pequenas(self):
        def duas_vezes():
            for _ in range(2):
                self.limpar()
                r = self.l.desfazer(self.id, self.l.ultima(self.id)["id"])
            return r["aprendeu"]
        self.ads(3)
        self.assertEqual(len(duas_vezes()), 1)
        self.l.esquecer(None)
        for n in range(6):
            self.ads(1, f"a@loja{n}.com")
        self.assertEqual((duas_vezes(), self.l.aprendido()["lista"]), ([], []))

    def test_aceitar_zera_o_sinal(self):
        self.ads(1)
        self.ads(1, "a@outra.com")
        self.limpar(["oi@loja.com"])
        self.limpar()                          # agora ela deixou ir
        self.ads(1, "a@outra.com")
        self.limpar()                          # e não desfez
        self.assertEqual(self.l.aprendido()["lista"], [])

    def test_categoria_recusada_nao_volta(self):
        for _ in range(3):
            self.s.chega("a@nubank.com.br", "x")
            self.s.chega("a@netflix.com", "x")
        self.l.aceitar(self.l.propor([self.id])["id"], {"financas"})
        p = self.l.propor([self.id])
        self.assertEqual((p["categorias"], p["recusadas"]), ([], ["Lazer"]))
        self.l.removerRegra(self.l.acharRegra("Finanças")["id"])
        self.assertEqual(self.l.propor([self.id])["recusadas"], ["Finanças", "Lazer"])
        self.l.esquecer(["recusada|lazer"])
        self.assertEqual([x["id"] for x in self.l.propor([self.id])["categorias"]], ["lazer"])

    def test_desligado_nao_aprende(self):
        self.l.aprender(False)
        self.ads(3)
        self.ads(1, "a@outra.com")
        self.limpar(["oi@loja.com"])
        self.assertEqual(self.l.aprendido(), {"ligado": False, "lista": []})


class TestSkill(Base, ComLimpeza):
    def setUp(self):
        Base.setUp(self)
        ComLimpeza.setUp(self)
        self.trocar(correio, "atual", self.c)
        self.trocar(limpeza, "atual", self.l)
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)
        self.c.permitir(self.id, jarvis=True)
        self.encher()

    def test_pelo_servidor_fica_tudo_fechado(self):
        contexto_agente.local.set(False)
        self.confirmar(True)
        for nome, funcao in SKILLS["limpeza_email"].funcoes.items():
            self.assertIn("só podem ser usados por quem está neste PC", funcao(), nome)      # nem chega a olhar os argumentos
        self.assertEqual(self.perguntas, [])

    def test_carrega_e_liga_na_conversa(self):
        self.assertIsNone(SKILLS["limpeza_email"].erro)
        for frase, liga in (("limpa meus emails", True), ("muda a regra de limpeza da propaganda", True), ("organiza minha caixa de entrada", True),
                            ("que horas sao", False), ("abre o spotify", False)):
            self.assertEqual(bool(SKILLS["limpeza_email"].quando.search(frase)), liga, frase)
        self.assertIn("simularLimpeza", contexto_agente.DE_FORA)

    def test_so_com_simulacao_e_com_o_sim(self):
        self.confirmar(True)
        self.assertIn("chame simularLimpeza antes", f("executarLimpeza")())
        r = f("simularLimpeza")()
        for parte in ("Propaganda: 2 e-mails para a lixeira", "Propaganda: 1 e-mail para Ads", "Ficam na caixa de entrada: 2", "50% OFF"):
            self.assertIn(parte, r)
        self.confirmar(False)
        self.assertTrue(f("executarLimpeza")().startswith("Não fiz"))
        self.assertEqual(len(self.s.pastas_[""]), 8)
        self.confirmar(True)
        self.assertIn("4 e-mails nos marcadores e 2 na lixeira", f("executarLimpeza")())
        self.assertIn("50% OFF → lixeira", self.perguntas[-1])
        self.confirmar(False)
        self.assertTrue(f("desfazerLimpeza")().startswith("Não fiz"))
        self.confirmar(True)
        self.assertIn("6 e-mails de volta", f("desfazerLimpeza")())
        self.assertEqual(len(self.s.pastas_[""]), 8)

    def test_conta_fechada(self):
        self.l.simular(self.id)
        self.c.permitir(self.id, jarvis=False)
        self.confirmar(True)
        for nome in ("simularLimpeza", "executarLimpeza", "desfazerLimpeza"):
            self.assertTrue(f(nome)().startswith("Não fiz"), nome)
        self.assertEqual((self.perguntas, len(self.s.pastas_[""])), ([], 8))

    def test_categorias_conversando(self):
        self.assertIn("chame sugerirCategorias antes", f("criarCategorias")())
        for n in range(3):
            self.s.chega("a@nubank.com.br", "x")
            self.s.chega("a@amazon.com.br", "x")
        r = f("sugerirCategorias")()
        for parte in ("Finanças: 3 e-mails, como nubank.com.br", "nada foi criado ainda", "Ficam na caixa de entrada: 2"):
            self.assertIn(parte, r)
        self.assertIn("não está na sugestão", f("criarCategorias")(["Viagens"]))
        self.c.permitir(self.id, jarvis=False)
        self.assertTrue(f("criarCategorias")().startswith("Não fiz"))
        self.c.permitir(self.id, jarvis=True)
        self.assertIn("Categorias prontas: Finanças.", f("criarCategorias")(["financas"]))
        self.assertIn("Finanças: 3 e-mails para Finanças", f("simularLimpeza")())
        self.assertIn("Finanças apagada", f("mudarRegraLimpeza")("finanças", apagar=True))
        self.assertTrue(SKILLS["limpeza_email"].quando.search("cria categorias pros meus emails"))

    def test_completa_conversando(self):
        self.confirmar(True)
        self.s.criarPasta("Clientes")
        self.s.chega("p@uni.edu.br", "Aula", pasta="Clientes")
        r = f("simularLimpeza")(completa=True)
        for parte in ("Caixa de entrada → Ads: 1 e-mail (Propaganda)", "só sai se ela disser quais", "Clientes → University: 1 e-mail"):
            self.assertIn(parte, r)
        self.assertIn("não tira nada de xyz", f("executarLimpeza")(minhasPastas=["xyz"]))
        self.assertIn("5 e-mails nos marcadores e 2 na lixeira", f("executarLimpeza")(minhasPastas=["clientes"]))
        self.assertIn("Clientes → University: 1 e-mail", self.perguntas[-1])
        self.assertEqual(self.s.em("Clientes"), [])

    def test_aprendizado_conversando(self):
        self.confirmar(True)
        self.assertIn("Ainda não aprendi", f("verRegrasLimpeza")())
        f("simularLimpeza")()
        self.assertIn("não achei xyz", f("executarLimpeza")(tirar=["xyz"]))
        for vez in (1, 2):                     # "Alerta de ofertas" e as outras da loja saem da lista
            r = f("executarLimpeza")(tirar=["loja@x.com"])
            self.assertNotIn("50% OFF", self.perguntas[-1])
            if "Aprendi" in r:
                break
            self.s.chega("banco@x.com", "Alerta de segurança")
            f("simularLimpeza")()
        self.assertIn("Os e-mails de x.com ficam na entrada, fora da regra Propaganda", r)
        self.assertIn("x.com ficam na entrada", f("verRegrasLimpeza")())
        self.c.permitir(self.id, jarvis=False)
        self.assertNotIn("x.com ficam", f("verRegrasLimpeza")())
        self.assertIn("contas não liberadas", f("verRegrasLimpeza")())
        self.c.permitir(self.id, jarvis=True)
        self.assertIn("Ainda não aprendi", f("mudarAprendizado")(["x.com"]))
        self.assertIn("desligado", f("mudarAprendizado")(ligado=False))

    def test_mudar_regra_conversando(self):
        self.assertIn("lixeira a partir de 60 dias", f("mudarRegraLimpeza")("propaganda", diasLixeira=60))
        self.assertIn("usp.br", f("mudarRegraLimpeza")("universidade", adicionarRemetentes=["USP.br"]))
        self.assertNotIn("usp.br", f("mudarRegraLimpeza")("University", tirarRemetentes=["usp.br"]))
        self.assertIn("marcador Trabalho", f("mudarRegraLimpeza")("Trabalho", criar=True, marcador="Trabalho", adicionarPalavras=["reunião"]))
        self.assertIn("Trabalho apagada", f("mudarRegraLimpeza")("trabalho", apagar=True))
        self.assertIn("As que existem são", f("mudarRegraLimpeza")("viagens", diasLixeira=3))
        self.assertIn("loja@x.com", f("protegerDaLimpeza")(["loja@x.com"]))
        self.assertIn("Nunca mexe em: loja@x.com", f("verRegrasLimpeza")())
        self.assertIn("Nenhum", f("protegerDaLimpeza")(["loja@x.com"], tirar=True))
        self.assertEqual(self.perguntas, [])


class TestTela(ComLimpeza):
    def test_do_pedido_a_resposta(self):
        self.encher()
        ponte = PonteFalsa()
        caixa = CaixaEmail(ponte, lambda: None, self.c)
        with mock.patch("controller.caixa_email.PEDACO", 4):
            caixa.receber("EMAIL_LIMPEZA_SIMULAR", {"conta": self.id})
            d = ponte.esperar("EMAIL_LIMPEZA")
            plano = d["planos"][self.id]
            self.assertEqual((len(plano["itens"]), len(ponte.esperar("EMAIL_LIMPEZA_MAIS")["itens"])), (4, 2))
        ponte.esperar("EMAIL_LIMPEZA_FIM")
        caixa.receber("EMAIL_LIMPEZA_LIMPAR", {"conta": self.id, "id": plano["id"], "fora": [plano["itens"][0]["i"]]})
        self.assertEqual(ponte.esperar("EMAIL_RECARREGAR"), {"conta": self.id})
        ponte.esperar("EMAIL_LIMPEZA_FIM")
        self.assertEqual(len(self.s.pastas_[""]), 3)
        self.assertEqual(ponte.esperar("EMAIL_LIMPEZA")["ultimas"][self.id]["quantos"], 5)
        for _ in range(3):
            self.s.chega("a@nubank.com.br", "x")
        caixa.receber("EMAIL_CATEGORIAS_SUGERIR", {})
        ponte.esperar("EMAIL_LIMPEZA_FIM")
        proposta = caixa.limpeza.proposta
        caixa.receber("EMAIL_CATEGORIAS_CRIAR", {"id": proposta["id"], "escolhidas": ["financas"], "nomes": {"financas": "Banco"}})
        self.assertIn("1 categoria pronta", ponte.esperar("EMAIL_AVISO")["texto"] + ponte.esperar("EMAIL_AVISO")["texto"])
        self.assertEqual(caixa.limpeza.regras()[-1]["nome"], "Banco")
        caixa.receber("EMAIL_LIMPEZA_REGRA", {"id": "propaganda", "nome": "Propaganda", "dias": "abc"})
        self.assertIn("número", ponte.esperar("EMAIL_AVISO")["texto"])

    def test_a_janela(self):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtCore import QMetaObject, QObject, Q_ARG
        from PySide6.QtWidgets import QApplication
        import app_janela
        app = QApplication.instance() or QApplication([])
        motor, ponte, janela = app_janela.criar(self.pasta / "ponte.json", "email")
        self.motor = motor
        self.addCleanup(delattr, self, "motor")
        enviados = []
        ponte.enviar = lambda acao, dados: enviados.append((acao, dados.toVariant()))
        janela.show()

        def achar(nome, onde=None):            # o que está dentro de um Repeater só é achado pela árvore visual
            fila = [onde or janela.contentItem()]
            while fila:
                x = fila.pop()
                if x.objectName() == nome:
                    return x
                fila += x.childItems()

        def clicar(nome):
            QMetaObject.invokeMethod(achar(nome), "acionado")
            app.processEvents()
        ponte.recebido.emit("EMAIL_CONTAS", {"lista": [{"id": "c1", "nome": "", "endereco": "eu@casa.com", "tipo": "imap", "jarvis": False, "nuvem": False}]})
        janela.metaObject().invokeMethod(janela, "verVisao", Q_ARG("QVariant", "limpeza"), Q_ARG("QVariant", ""))
        self.assertEqual(enviados[-1][0], "EMAIL_LIMPEZA_VER")
        base = {"regras": self.l.regras(), "proteger": [], "ultimas": {}, "planos": {}}
        ponte.recebido.emit("EMAIL_LIMPEZA", base)
        app.processEvents()
        clicar("mudar_propaganda")
        achar("regraDias").setProperty("texto", "60")
        clicar("salvarRegra")
        acao, dados = enviados[-1]
        self.assertEqual((acao, dados["id"], dados["dias"], dados["marcador"]), ("EMAIL_LIMPEZA_REGRA", "propaganda", "60", "Ads"))
        proposta = {"id": "q", "vistos": 9, "comRegra": 1, "sobram": 2, "semModelo": 0, "erros": [], "recusadas": [], "categorias": [
            {"id": i, "nome": n, "existe": False, "quantos": 3, "quem": ["a.com"], "remetentes": [], "sua": ""} for i, n in (("financas", "Finanças"), ("compras", "Compras"))]}
        clicar("sugerirCategorias")
        self.assertEqual(enviados[-1][0], "EMAIL_CATEGORIAS_SUGERIR")
        ponte.recebido.emit("EMAIL_LIMPEZA", {**base, "proposta": proposta})
        ponte.recebido.emit("EMAIL_LIMPEZA_FIM", {})
        app.processEvents()
        achar("nome_financas").setProperty("texto", "Banco")
        janela.findChild(QObject, "limpeza").setProperty("semEssas", {"compras": True})
        clicar("criarCategorias")
        acao, dados = enviados[-1]
        self.assertEqual((acao, dados["escolhidas"], dados["nomes"]["financas"]), ("EMAIL_CATEGORIAS_CRIAR", ["financas"], "Banco"))
        ponte.recebido.emit("EMAIL_LIMPEZA", {**base, "proposta": None})
        clicar("simularLimpeza")
        self.assertEqual(enviados[-1], ("EMAIL_LIMPEZA_SIMULAR", {"conta": "c1"}))
        itens = [{"i": i, "de": "a@x.com", "deNome": "", "assunto": str(i), "data": 0, "destino": d} for i, d in enumerate(("", "Ads", "Ads"))]
        plano = {"id": "p", "vistos": 5, "ficam": 2, "estrela": 0, "criar": ["Ads"], "resumo": [["Propaganda", "", 1]], "itens": itens[:2]}
        ponte.recebido.emit("EMAIL_LIMPEZA", {**base, "planos": {"c1": plano}})
        ponte.recebido.emit("EMAIL_LIMPEZA_MAIS", {"conta": "c1", "id": "p", "itens": itens[2:]})
        ponte.recebido.emit("EMAIL_LIMPEZA_FIM", {})
        janela.findChild(QObject, "limpeza").setProperty("fora", {"0": True})
        clicar("limpar")
        self.assertNotEqual(enviados[-1][0], "EMAIL_LIMPEZA_LIMPAR")          # o primeiro clique só pergunta
        clicar("limpar")
        self.assertEqual(enviados[-1], ("EMAIL_LIMPEZA_LIMPAR", {"conta": "c1", "id": "p", "fora": [0], "grupos": None}))
        clicar("pararLimpeza")
        self.assertEqual(enviados[-1][0], "EMAIL_LIMPEZA_PARAR")
        ponte.recebido.emit("EMAIL_LIMPEZA_FIM", {})
        clicar("limpezaCompleta")
        self.assertEqual(enviados[-1], ("EMAIL_LIMPEZA_SIMULAR", {"conta": "c1", "completa": True}))
        grupos = [{"g": g, "origem": o, "regra": "Finanças", "destino": "Finanças", "n": 1, "sua": bool(g)} for g, o in enumerate(("", "Clientes", "Banco"))]
        plano = {"id": "t", "vistos": 5, "ficam": 2, "estrela": 0, "criar": [], "resumo": [], "completa": True, "grupos": grupos, "pastas": 2, "olhados": 9,
                 "puladas": [], "cortado": 0, "itens": [{**itens[0], "i": g, "g": g, "origem": grupos[g]["origem"]} for g in range(3)]}
        ponte.recebido.emit("EMAIL_LIMPEZA", {**base, "planos": {"c1": plano}})
        ponte.recebido.emit("EMAIL_LIMPEZA_FIM", {})
        app.processEvents()
        self.assertEqual(achar("listaDaLimpeza").property("count"), 1)          # o que sai das pastas dela vem desligado
        QMetaObject.invokeMethod(achar("grupo_2"), "mudar", Q_ARG(bool, True))
        app.processEvents()
        clicar("limpar")
        clicar("limpar")
        self.assertEqual(enviados[-1], ("EMAIL_LIMPEZA_LIMPAR", {"conta": "c1", "id": "t", "fora": [], "grupos": [0, 2]}))


if __name__ == "__main__":
    unittest.main()
