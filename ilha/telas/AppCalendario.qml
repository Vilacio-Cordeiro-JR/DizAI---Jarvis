import QtQuick
import QtQuick.Window

// O app Calendário, numa janela comum do Windows (app_janela.py).
Window {
    id: raiz
    title: "Calendário"
    color: "#0b0c0f"
    width: 380
    height: Math.min(560, Screen.desktopAvailableHeight - 60)
    minimumWidth: 300
    minimumHeight: encaixada ? 260 : 440
    visible: false

    property bool encaixada: false             // por cima do painel da ilha (app_janela.py)
    readonly property bool ocupada: calendario.mexido       // um compromisso pela metade: a janela escondida não se encerra

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "CALENDARIO") calendario.dados = d
            else if (acao === "CALENDARIO_GRAVADO") { if (calendario.respondido(d) && d.certo) aviso.mostrar({texto: d.texto, nivel: "ok"}) }
            else if (acao === "AVISO") aviso.mostrar(d)
            else if (acao === "FRENTE" && d.app === "calendario") { if (raiz.visibility === Window.Minimized) raiz.showNormal(); raiz.raise(); raiz.requestActivate() }
        }
    }
    AbaCalendario {
        id: calendario
        objectName: "abaCalendario"
        anchors { fill: parent; margins: 14 }
        visible: dados.dia !== ""              // vazio até o agente mandar o mês
    }
    Aviso { id: aviso }
}
