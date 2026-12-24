"""Agenda e calendário: datas faladas, marcar/ver/mudar/apagar, conflito, aviso na hora e a janela do calendário."""
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ), str(RAIZ / "skills")]
from model.apps import agenda  # noqa: E402
import contexto_agente  # noqa: E402
from calendario import skill  # noqa: E402

QUI = date(2026, 12, 17)        # uma quinta-feira


class TesteDatas(unittest.TestCase):
    def test_dias(self):
        casos = {"hoje": QUI, "amanhã": date(2026, 12, 18), "depois de amanhã": date(2026, 12, 19),
                 "sexta": date(2026, 12, 18), "sexta-feira": date(2026, 12, 18), "quinta": QUI,
                 "próxima quinta": date(2026, 12, 24), "segunda": date(2026, 12, 21), "sábado": date(2026, 12, 19),
                 "25/12": date(2026, 12, 25), "25/12/2026": date(2026, 12, 25), "2027-01-05": date(2027, 1, 5),
                 "10/03": date(2027, 3, 10), "dia 5": date(2027, 1, 5), "dia 20": date(2026, 12, 20),
                 "25 de dezembro": date(2026, 12, 25), "3 de março": date(2027, 3, 3)}
        for texto, esperado in casos.items():
            self.assertEqual(agenda.lerDia(texto, QUI), esperado, texto)
        self.assertEqual([agenda.lerDia(t, date(2027, 2, 10)) for t in ("dia 31", "29/02", "1º", "1º de março")],
                         [date(2027, 3, 31), date(2028, 2, 29), date(2027, 3, 1), date(2027, 3, 1)])
        for ruim in ("quando der", "31/02", "dia 32", "29/02/2027"):
            with self.assertRaises(ValueError):
                agenda.lerDia(ruim, QUI)

    def test_horas(self):
        casos = {"15:30": time(15, 30), "15h": time(15), "15h30": time(15, 30), "3 da tarde": time(15),
                 "9 da manhã": time(9), "8 da noite": time(20), "às 10": time(10), "meio-dia": time(12), "": None,
                 "14 horas": time(14), "12 da noite": time(0), "12 da tarde": time(12)}
        for texto, esperado in casos.items():
            self.assertEqual(agenda.lerHora(texto), esperado, texto)
        with self.assertRaises(ValueError):
            agenda.lerHora("25:00")


class TesteAgenda(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        for nome, valor in (("ARQUIVO", Path(tmp.name) / "agenda.json"), ("ANOTACOES", Path(tmp.name) / "anotacoes.json")):
            p = mock.patch.object(agenda, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.mostrados = []
        contexto_agente.calendario = lambda dia, destaque=None: self.mostrados.append((dia, destaque))
        self.addCleanup(setattr, contexto_agente, "calendario", None)
        self.addCleanup(contexto_agente.local.reset, contexto_agente.local.set(True))

    def test_quem_fala_pelo_servidor_nao_usa(self):
        skill.marcarEvento("Dentista", "amanhã", "15h")
        antes, self.mostrados[:] = agenda.ARQUIVO.read_bytes(), []
        contexto_agente.local.set(False)
        for r in (skill.verAgenda("amanhã"), skill.marcarEvento("x", "amanhã"), skill.mudarEvento(1, titulo="x"), skill.apagarEvento(1), skill.fecharCalendario()):
            self.assertEqual(r, "Não fiz: a agenda só pode ser usada por quem está neste PC.")
        self.assertEqual((agenda.ARQUIVO.read_bytes(), self.mostrados), (antes, []))           # nem a tela da pessoa abre

    def test_conflito_que_atravessa_a_meia_noite(self):
        skill.marcarEvento("Festa", "31/12/2030", "23:30")
        self.assertEqual([e["titulo"] for e in agenda.conflitos(date(2031, 1, 1), time(0, 10), 30)], ["Festa"])
        self.assertEqual(agenda.conflitos(date(2031, 1, 1), time(0, 30), 30), [])

    def test_marcar_ver_mudar_apagar(self):
        amanha = date.today() + timedelta(days=1)
        r = skill.marcarEvento("Dentista", "amanhã", "3 da tarde", local="Centro")
        self.assertIn("Marcado: #1", r)
        self.assertIn("15:00–16:00: Dentista (Centro)", r)
        self.assertEqual(self.mostrados[-1], (amanha, 1))
        r = skill.marcarEvento("Reunião", "amanhã", "15:30")
        self.assertIn("bate com", r)
        skill.marcarEvento("Aniversário da Maria", "amanhã")
        r = skill.verAgenda("amanhã")
        self.assertEqual(self.mostrados[-1], (amanha, None))
        linhas = r.splitlines()
        self.assertTrue(linhas[1].startswith("#3 o dia todo: Aniversário"))
        self.assertIn("calendário está aberto", r)
        self.assertIn("Mudado", skill.mudarEvento(2, hora="17h"))
        self.assertIn("17:00–18:00: Reunião", skill.verAgenda("amanhã"))
        self.assertIn("Apagado", skill.apagarEvento(1))
        self.assertNotIn("Dentista", skill.verAgenda("amanhã"))
        self.assertIn("Erro", skill.apagarEvento(99))
        self.assertIn("já passou", skill.marcarEvento("x", "01/01/2020"))
        self.assertIn("Nada marcado", skill.verAgenda("hoje"))

    def test_lembretes_aparecem_e_o_mes(self):
        agenda.ANOTACOES.write_text('{"itens": [{"id": 4, "tipo": "lembrete", "texto": "pagar a luz", "quando": "20/12/2026 09:00"}]}', encoding="utf-8")
        agenda.criar("Ceia", date(2026, 12, 24), time(20))
        m = agenda.mes(2026, 12)
        self.assertEqual([(e["titulo"], e.get("lembrete", False)) for e in m["eventos"]], [("pagar a luz", True), ("Ceia", False)])
        self.assertEqual(agenda.mes(2027, 1)["eventos"], [])

    def test_aviso_uma_vez_e_nao_atrasado(self):
        agora = datetime(2026, 12, 17, 14, 50)
        agenda.criar("Dentista", date(2026, 12, 17), time(15), aviso=15)
        agenda.criar("Antigo", date(2026, 12, 17), time(9))
        agenda.criar("Dia todo", date(2026, 12, 17))
        self.assertEqual(agenda.vencendo(agora - timedelta(minutes=10)), [])
        self.assertEqual([e["titulo"] for e in agenda.vencendo(agora)], ["Dentista"])
        self.assertEqual(agenda.vencendo(agora + timedelta(minutes=1)), [])
        agenda.mudar(1, hora=time(16))                   # remarcou: avisa de novo
        self.assertEqual([e["titulo"] for e in agenda.vencendo(datetime(2026, 12, 17, 15, 50))], ["Dentista"])


class TesteJanela(unittest.TestCase):
    def montar(self, criar, *argumentos):
        import PySide6.QtQuick  # noqa: F401
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.motor, ponte, janela = criar(Path(tmp.name) / "ponte.json", *argumentos)
        self.addCleanup(delattr, self, "motor")
        self.enviados = []
        ponte.enviar = lambda acao, dados: self.enviados.append((acao, dados.toVariant()))
        return ponte, janela

    def test_o_calendario_abre_no_dia(self):
        from PySide6.QtCore import QObject
        sys.path.insert(0, str(RAIZ / "ilha"))
        import app_janela
        ponte, janela = self.montar(app_janela.criar, "calendario")
        janela.show()
        aba = janela.findChild(QObject, "abaCalendario")
        self.assertEqual(janela.title(), "Calendário")
        self.assertFalse(aba.property("visible"))           # nada a mostrar até o agente mandar o mês
        ponte.recebido.emit("CALENDARIO", {"ano": 2026, "mes": 12, "dia": "2026-12-18", "destaque": 1, "hoje": "2026-12-17", "eventos": [
            {"id": 1, "titulo": "Dentista", "dia": "2026-12-18", "hora": "15:00", "duracao": 60, "local": ""},
            {"id": "l2", "titulo": "pagar a luz", "dia": "2026-12-18", "hora": "09:00", "duracao": 0, "local": "", "lembrete": True},
            {"id": 3, "titulo": "Ceia", "dia": "2026-12-24", "hora": "20:00", "duracao": 60, "local": ""}]})
        self.app.processEvents()
        self.assertTrue(aba.property("visible"))
        self.assertEqual(janela.findChild(QObject, "mesDoCalendario").property("text"), "Dezembro 2026")
        self.assertEqual(janela.findChild(QObject, "listaDoDia").property("count"), 2)
        ponte.recebido.emit("AVISO", {"texto": "Não apaguei: travado", "nivel": "erro"})
        self.assertEqual(janela.findChild(QObject, "textoAviso").property("text"), "Não apaguei: travado")

    def test_a_pagina_apps_abre_o_calendario(self):
        from PySide6.QtCore import QMetaObject
        sys.path.insert(0, str(RAIZ / "ilha"))
        import painel_janela
        ponte, janela = self.montar(painel_janela.criar)
        ponte.recebido.emit("APPS", {"lista": [{"id": "calendario", "nome": "Calendário", "descricao": "x"}]})
        janela.setProperty("aba", "apps")
        self.app.processEvents()
        pilha, botao = [janela.contentItem()], None         # o que nasce num Repeater não aparece no findChild
        while pilha and not botao:
            i = pilha.pop()
            botao = i if i.objectName() == "abrir_calendario" else None
            pilha += i.childItems()
        self.assertTrue(botao.property("activeFocusOnTab"))
        QMetaObject.invokeMethod(botao, "acionado")
        self.assertEqual(self.enviados, [("APP_ABRIR", {"app": "calendario"})])


if __name__ == "__main__":
    unittest.main()
