import QtQuick
import QtQuick.Window

// O app WhatsApp (janela_whatsapp.py): a página oficial, como num navegador, e os ajustes.
// Quem fala com o agente é controller/caixa_whatsapp.py. Nada nesta janela escreve ou envia mensagem: isso é só com a pessoa, na página.
Window {
    id: raiz
    title: "WhatsApp"
    color: "#0b0c0f"
    width: Math.min(1100, Screen.desktopAvailableWidth - 40)
    height: Math.min(760, Screen.desktopAvailableHeight - 60)
    minimumWidth: encaixada ? 360 : 760
    minimumHeight: encaixada ? 260 : 520
    visible: false

    property var estado: ({avisos: true, voz: true, esconderAoFechar: true, iniciarJunto: false, proteger: true, silencio: false, importantes: [], soImportantes: false, recentes: []})
    property bool encaixada: false             // por cima do painel da ilha (app_janela.py)
    property bool ajustes: false
    property bool protegida: false

    function frente() {
        if (visibility === Window.Hidden) show()
        else if (visibility === Window.Minimized) showNormal()
        raise(); requestActivate()
    }
    function contar() {                        // o agente não captura a tela se a janela está nela sem proteção
        protegida = ponte.proteger(estado.proteger)
        ponte.enviar("WHATSAPP_JANELA", {visivel: visible, protegida: protegida, naFrente: active})
    }
    onVisibleChanged: contar()
    onActiveChanged: ponte.enviar("WHATSAPP_JANELA", {visivel: visible, protegida: protegida, naFrente: active})
    onClosing: (e) => {
        if (ponte.temWebEngine && estado.avisos && estado.esconderAoFechar) {
            e.accepted = false
            ponte.enviar("WHATSAPP_ESCONDEU", {})
            hide()
        } else ponte.encerrar()
    }

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "WHATSAPP_ESTADO") { raiz.estado = d; raiz.contar() }
            else if (acao === "WHATSAPP_AVISO") aviso.mostrar(d)
            else if (acao === "WHATSAPP_ENCERRAR") ponte.encerrar()
            else if (acao === "FRENTE" && d.app === "whatsapp") raiz.frente()
        }
        function onAvisar(texto, nivel) { aviso.mostrar({texto: texto, nivel: nivel}) }
    }

    Item {
        id: barra
        width: parent.width; height: 48
        Text {
            anchors { left: parent.left; leftMargin: 16; right: acoes.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: raiz.ajustes ? "WhatsApp" : raiz.width < 640 && raiz.estado.avisos && !raiz.estado.silencio && ponte.temWebEngine ? (raiz.estado.soImportantes ? "Avisa das importantes" : "Avisos ligados") : !ponte.temWebEngine ? "" : raiz.estado.silencio ? "Avisos silenciados" : !raiz.estado.avisos ? "Avisos desligados" : raiz.estado.soImportantes ? "O Jarvis só avisa das pessoas importantes" : "O Jarvis avisa quando chegar mensagem"
            color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
        }
        Row {
            id: acoes
            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 8
            Botao {
                objectName: "silenciar"
                visible: raiz.estado.avisos && ponte.temWebEngine
                texto: raiz.estado.silencio ? "Voltar a avisar" : "Silenciar avisos"
                onAcionado: ponte.enviar("WHATSAPP_SILENCIO", {sim: !raiz.estado.silencio})
            }
            Botao { objectName: "ajustes"; texto: raiz.ajustes ? "Voltar à conversa" : "Ajustes"; onAcionado: raiz.ajustes = !raiz.ajustes }
        }
    }

    Loader {
        id: pagina
        objectName: "pagina"
        anchors { left: parent.left; right: parent.right; top: barra.bottom; bottom: parent.bottom }
        visible: !raiz.ajustes
        active: ponte.temWebEngine
        source: ponte.temWebEngine ? "WhatsappPagina.qml" : ""
    }

    Column {
        objectName: "semWebEngine"
        visible: !ponte.temWebEngine && !raiz.ajustes
        anchors.centerIn: pagina
        width: Math.min(520, parent.width - 80)
        spacing: 12
        Text {
            width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            text: "Falta uma peça para abrir o WhatsApp aqui"
            color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
        }
        Text {
            width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; lineHeight: 1.25
            text: "É o PySide6-WebEngine, o navegador que mostra a página oficial. Para instalar, feche o agente e abra de novo pelo ABRIR_AGENTE.bat. "
                  + "O download tem uns 175 MB, ou até 260 MB se o PySide6 daqui também precisar ser atualizado. O resto do Jarvis funciona sem ele."
            color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
        }
    }

    WhatsappAjustes {
        objectName: "paginaAjustes"
        visible: raiz.ajustes
        anchors { left: parent.left; right: parent.right; top: barra.bottom; bottom: parent.bottom; margins: 16; topMargin: 4 }
        estado: raiz.estado
    }

    Aviso { id: aviso; z: 200 }
}
