"""Testes das skills básicas (pasta skills/). Nenhum teste usa a internet: a rede é simulada.
Rode na pasta do projeto:  python testes/test_skills_basicas.py -v"""
import inspect
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

AGENTE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENTE))

import contexto_agente  # noqa: E402
from model.ia import skills  # noqa: E402

SKILLS = {s.nome: s for s in skills.carregarSkills(AGENTE / "skills")}
from _comum import cidades, rede  # noqa: E402  (o carregamento acima pôs skills/ no sys.path)


def f(nome):
    """Função de ferramenta pelo nome, procurando em todas as skills."""
    for s in SKILLS.values():
        if nome in s.funcoes:
            return s.funcoes[nome]
    raise KeyError(nome)


def semRede(*a, **k):
    raise rede.SemRede("teste sem rede")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        dados = Path(self.tmp.name)
        self.patches = [
            mock.patch.object(rede, "buscarJson", side_effect=semRede),
            mock.patch.object(cidades, "PASTA_DADOS", dados),
            mock.patch.object(cidades, "ARQUIVO_LOCALIDADE", dados / "localidade.json"),
            mock.patch.dict(inspect.unwrap(f("salvarNota")).__globals__, {"ARQUIVO": dados / "anotacoes.json"}),
        ]
        for p in self.patches:
            p.start()
        self.rede = self.patches[0]

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()


class TestCarregamento(Base):
    def test_todas_carregam_sem_erro_e_sem_nomes_repetidos(self):
        for nome in ("calculadora", "horario", "localidade", "previsao_do_tempo", "datas",
                     "conversor_unidades", "texto", "utilidades", "anotacoes"):
            self.assertIn(nome, SKILLS)
            self.assertIsNone(SKILLS[nome].erro, nome)
            self.assertTrue(SKILLS[nome].instrucoes, nome)
        nomes = [d["function"]["name"] for s in SKILLS.values() for d in s.ferramentas]
        self.assertEqual(len(nomes), len(set(nomes)))
        self.assertNotIn("_comum", SKILLS)

    def test_cerebro_expoe_todas_as_ferramentas(self):
        import types
        from model.ia.cerebro import Cerebro
        c = Cerebro(cliente=types.SimpleNamespace())
        self.assertGreaterEqual(len(c.ferramentas()), 30)


class TestCalculadora(Base):
    def test_expressoes(self):
        calc = f("calcular")
        self.assertEqual(calc("12*3 + 4/2"), "38")
        self.assertEqual(calc("raiz(16) + 2^3"), "12")
        self.assertEqual(calc("3,5 * 2"), "7")
        self.assertEqual(calc("max(1, 9, 4)"), "9")
        self.assertEqual(calc("fatorial(5)"), "120")
        self.assertTrue(calc("pi").startswith("3.14159"))

    def test_seguranca_e_erros(self):
        calc = f("calcular")
        self.assertIn("Erro", calc("__import__('os').system('dir')"))
        self.assertIn("Erro", calc("open('x')"))
        self.assertIn("divisão por zero", calc("1/0"))
        self.assertIn("Erro", calc("9**99999"))
        self.assertIn("Erro", calc("fatorial(100000)"))

    def test_porcentagem(self):
        p = f("porcentagem")
        self.assertEqual(p(200, 15, "de"), "30")
        self.assertEqual(p(100, 10, "aumentar"), "110")
        self.assertEqual(p(100, 10, "diminuir"), "90")
        self.assertEqual(p(25, 200, "quanto_e"), "12.5%")


class TestHorario(Base):
    def test_data_hora_local(self):
        self.assertIn(str(datetime.now().year), f("horaEmCidade")("Curitiba"))

    def test_hora_em_cidade_offline(self):
        r = f("horaEmCidade")("toquio")
        self.assertIn("Tóquio", r)
        self.assertIn("UTC+9", r)

    def test_diferenca_e_conversao(self):
        self.assertIn("12 h à frente de São Paulo", f("diferencaDeFuso")("São Paulo", "Tóquio"))
        self.assertIn("1 h atrás de", f("diferencaDeFuso")("São Paulo", "Manaus"))
        r = f("converterHorario")("15:00", "São Paulo", "Tóquio", "10/06/2026")
        self.assertIn("03:00", r)
        self.assertIn("11/06/2026", r)
        self.assertIn("Erro", f("converterHorario")("25:00", "São Paulo", "Tóquio"))

    def test_cidade_desconhecida_sem_rede(self):
        r = f("horaEmCidade")("Cidade Inventada")
        self.assertIn("Não encontrei", r)
        self.assertIn("sem internet", r)

    def test_cidade_desconhecida_com_rede(self):
        self.rede.stop()
        with mock.patch.object(rede, "buscarJson", return_value={"results": [
                {"name": "Ubatuba", "admin1": "São Paulo", "country": "Brasil",
                 "latitude": -23.43, "longitude": -45.07, "timezone": "America/Sao_Paulo"}]}) as falso:
            r = f("horaEmCidade")("Ubatuba")
        self.rede.start()
        self.assertIn("Ubatuba", r)
        self.assertIn("geocoding-api.open-meteo.com", falso.call_args[0][0])


class TestLocalidade(Base):
    def test_padrao_e_definir(self):
        ficha = contexto_agente.local.set(True)
        self.addCleanup(contexto_agente.local.reset, ficha)
        self.assertIn("São Paulo", f("minhaLocalidade")())
        self.assertIn("definida como Curitiba", f("definirMinhaCidade")("curitiba"))
        self.assertIn("Curitiba", f("minhaLocalidade")())
        self.assertIn("Não encontrei", f("definirMinhaCidade")("Xyzlândia"))

    def test_quem_fala_pelo_servidor_nao_muda_a_cidade(self):
        ficha = contexto_agente.local.set(False)
        try:
            self.assertIn("Só quem está neste PC", f("definirMinhaCidade")("curitiba"))
        finally:
            contexto_agente.local.reset(ficha)
        self.assertIn("São Paulo", f("minhaLocalidade")())

    def test_buscar_e_distancia(self):
        self.assertIn("Fonte: base offline", f("buscarCidade")("Rio"))
        km = int(re.search(r"cerca de ([\d.]+) km", f("distanciaEntreCidades")("São Paulo", "Rio de Janeiro"))
                 .group(1).replace(".", ""))
        self.assertTrue(340 < km < 380, km)


class TestPrevisao(Base):
    def test_sem_rede_usa_clima_tipico(self):
        r = f("previsaoDoTempo")("Santos")
        self.assertIn("Sem internet", r)
        self.assertIn("NÃO é previsão", r)

    def test_clima_tipico(self):
        r = f("climaTipico")("Lisboa", 7)
        self.assertIn("julho", r)
        self.assertIn("28 °C", r)
        self.assertIn("verão", r)
        self.assertIn("NÃO é previsão", f("climaTipico")("Manaus", 1))
        self.assertIn("equatorial", f("climaTipico")("Manaus", 1))
        self.assertIn("Não tenho médias", f("climaTipico")("Tóquio", 1))

    def test_com_rede_usa_open_meteo(self):
        resposta = {"current": {"temperature_2m": 24.4, "apparent_temperature": 25.1, "relative_humidity_2m": 80,
                                "precipitation": 0, "weather_code": 61, "wind_speed_10m": 12},
                    "daily": {"time": ["2026-12-14", "2026-12-15"], "weather_code": [61, 0],
                              "temperature_2m_max": [27, 30], "temperature_2m_min": [21, 22],
                              "precipitation_probability_max": [80, 10], "precipitation_sum": [12, 0]}}
        self.rede.stop()
        with mock.patch.object(rede, "buscarJson", return_value=resposta) as falso:
            r = f("previsaoDoTempo")("Santos", 2)
        self.rede.start()
        self.assertIn("Agora em Santos/SP", r)
        self.assertIn("chuva fraca", r)
        self.assertIn("chance de chuva 80%", r)
        self.assertIn("céu limpo", r)
        self.assertIn("Open-Meteo", r)
        url, params = falso.call_args[0]
        self.assertEqual(url, "https://api.open-meteo.com/v1/forecast")
        self.assertEqual((params["latitude"], params["forecast_days"]), (-23.96, 2))

    def test_resposta_estranha_cai_no_offline(self):
        self.rede.stop()
        with mock.patch.object(rede, "buscarJson", return_value={"erro": True}):
            r = f("previsaoDoTempo")("Santos")
        self.rede.start()
        self.assertIn("formato inesperado", r)


class TestDatas(Base):
    def test_pascoa_e_feriados(self):
        pascoa = f("hoje").__globals__["pascoa"]
        self.assertEqual(pascoa(2024), date(2024, 3, 31))
        self.assertEqual(pascoa(2025), date(2025, 4, 20))
        self.assertEqual(pascoa(2026), date(2026, 4, 5))
        r = f("feriadosDoAno")(2026)
        self.assertIn("03/04/2026 (sexta-feira): Sexta-feira Santa", r)
        self.assertIn("Consciência Negra", r)
        self.assertIn("16/02/2026", r)  # carnaval
        self.assertIn("Próximo feriado", f("proximoFeriado")())

    def test_contas(self):
        self.assertEqual(f("diaDaSemana")("25/12/2026"), "25/12/2026 (sexta-feira)")
        self.assertIn("31 dia(s)", f("diferencaEntreDatas")("01/01/2026", "01/02/2026"))
        self.assertIn("22 dia(s) útil(eis)", f("diferencaEntreDatas")("01/01/2026", "01/02/2026"))
        self.assertEqual(f("somarDias")("31/12/2026", 1), "01/01/2027 (sexta-feira)")
        self.assertEqual(f("somarDias")("10/01/2026", -10), "31/12/2025 (quarta-feira)")
        self.assertIn("Erro", f("diaDaSemana")("31/02/2026"))

    def test_idade(self):
        self.assertTrue(f("calcularIdade")("15/06/2000", "14/06/2026").startswith("25 ano"))
        self.assertTrue(f("calcularIdade")("15/06/2000", "15/06/2026").startswith("26 ano"))
        self.assertIn("Erro", f("calcularIdade")("01/01/2030", "01/01/2026"))


class TestConversor(Base):
    def test_conversoes(self):
        c = f("converterUnidade")
        self.assertEqual(c(1, "km", "m"), "1 km = 1000 m")
        self.assertEqual(c(100, "°C", "°F"), "100 °C = 212 °F")
        self.assertEqual(c(0, "kelvin", "celsius"), "0 kelvin = -273,15 celsius")
        self.assertEqual(c(1, "xícara", "ml"), "1 xícara = 240 ml")
        self.assertEqual(c(1, "GiB", "MiB"), "1 GiB = 1024 MiB")
        self.assertEqual(c(1, "milha", "km"), "1 milha = 1,60934 km")
        self.assertEqual(c(1, "alqueire paulista", "ha"), "1 alqueire paulista = 2,42 ha")

    def test_erros(self):
        c = f("converterUnidade")
        self.assertIn("não dá para converter", c(1, "kg", "m"))
        self.assertIn("não conheço", c(1, "parsec", "m"))
        self.assertIn("zero absoluto", c(-500, "C", "K"))


class TestTexto(Base):
    def test_contar(self):
        r = f("contarTexto")("Olá mundo. Tudo bem? Sim!", "o")
        self.assertIn("5 palavras", r)
        self.assertIn("3 frase(s)", r)
        self.assertIn("'o' aparece 3 vez(es)", r)

    def test_transformar(self):
        t = f("transformarTexto")
        self.assertEqual(t("Ação Rápida", "sem_acentos"), "Acao Rapida")
        self.assertEqual(t("Ação Rápida!", "slug"), "acao-rapida")
        self.assertEqual(t("abc", "inverter"), "cba")
        self.assertIn("Erro", t("x", "voar"))
        self.assertIn("Sim", f("ehPalindromo")("Socorram-me, subi no ônibus em Marrocos"))
        self.assertIn("Não", f("ehPalindromo")("agente"))


class TestUtilidades(Base):
    def test_sorteios(self):
        nums = [int(x) for x in f("sortearNumero")(1, 10, 10).split(", ")]
        self.assertEqual(sorted(nums), list(range(1, 11)))
        self.assertIn("Erro", f("sortearNumero")(1, 3, 5))
        self.assertIn("total", f("rolarDados")(3, 6))
        self.assertIn(f("caraOuCoroa")(), ("Cara", "Coroa"))
        self.assertIn(f("escolherOpcao")(["pizza", "sushi"]).split(": ")[1], ("pizza", "sushi"))

    def test_senha_e_id(self):
        s = f("gerarSenha")(20).removeprefix("Senha: ")
        self.assertEqual(len(s), 20)
        self.assertTrue(any(c.isupper() for c in s) and any(c.islower() for c in s) and any(c.isdigit() for c in s))
        self.assertTrue(f("gerarSenha")(12, False).removeprefix("Senha: ").isalnum())
        self.assertIn("Erro", f("gerarSenha")(4))
        self.assertEqual(len(f("gerarId")()), 36)


class TestAnotacoes(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))

    def test_quem_fala_pelo_servidor_nao_usa(self):
        f("salvarNota")("senha do cofre")
        arquivo = inspect.unwrap(f("salvarNota")).__globals__["ARQUIVO"]
        antes = arquivo.read_bytes()
        contexto_agente.local.set(False)
        for nome, args in (("salvarNota", ("x",)), ("criarLembrete", ("x", "25/12/2030")), ("listarAnotacoes", ()), ("lembretesVencidos", ()), ("apagarAnotacao", (1,))):
            self.assertEqual(f(nome)(*args), "Não fiz: as anotações só podem ser usadas por quem está neste PC.", nome)
        self.assertEqual(arquivo.read_bytes(), antes)

    def test_notas_e_lembretes(self):
        self.assertEqual(f("salvarNota")("comprar café"), "Nota 1 salva.")
        passado = (datetime.now() - timedelta(hours=1)).strftime("%d/%m/%Y %H:%M")
        futuro = (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y %H:%M")
        self.assertIn("Lembrete 2", f("criarLembrete")("reunião", passado))
        self.assertIn("Lembrete 3", f("criarLembrete")("dentista", futuro))
        tudo = f("listarAnotacoes")()
        self.assertIn("#1 nota", tudo)
        self.assertIn("(VENCIDO): reunião", tudo)
        vencidos = f("lembretesVencidos")()
        self.assertIn("reunião", vencidos)
        self.assertNotIn("dentista", vencidos)
        self.assertIn("café", f("listarAnotacoes")("nota", "CAFÉ"))
        self.assertEqual(f("apagarAnotacao")(1), "Anotação #1 apagada.")
        self.assertIn("Não existe", f("apagarAnotacao")(1))
        self.assertIn("Erro", f("criarLembrete")("x", "amanhã cedo"))
        self.assertIn("Erro", f("salvarNota")("  "))

    def test_persistencia_no_arquivo(self):
        f("salvarNota")("persistente")
        arquivo = inspect.unwrap(f("salvarNota")).__globals__["ARQUIVO"]
        self.assertTrue(arquivo.exists())
        self.assertIn("persistente", arquivo.read_text(encoding="utf-8"))


class TestRegressoes(unittest.TestCase):
    def test_funcao_sem_valor_vira_mensagem(self):
        self.assertIn("Erro: expressão inválida", f("calcular")("fatorial()"))

    def test_nao_usar_o_claude_nao_manda_para_o_claude(self):
        router = mock.Mock(**{"reconhecer.side_effect": lambda d: d, "problema.return_value": "", "destinos.return_value": []})
        for frase, destino in (("resume isso sem usar o claude", ""), ("não usa o Claude nisso", ""), ("pede pro claude resumir", "claude"),
                               ("não tenho pressa, usa o Claude", "claude")):
            with mock.patch.object(contexto_agente, "pilha", mock.Mock()), mock.patch.object(contexto_agente, "router", router), \
                    mock.patch.object(f("criarTarefa").__globals__["dispensa"], "criarTarefa", return_value={"id": 1}) as criar:
                fichas = [(v, v.set(x)) for v, x in ((contexto_agente.local, True), (contexto_agente.pedido, frase), (contexto_agente.nuvem, True))]
                f("criarTarefa")("Resumo", "Resumir o texto", "media")
                for v, ficha in fichas:
                    v.reset(ficha)
            self.assertEqual(criar.call_args.args[5], destino, frase)


if __name__ == "__main__":
    unittest.main()
