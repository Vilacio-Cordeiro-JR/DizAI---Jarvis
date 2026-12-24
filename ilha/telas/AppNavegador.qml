import QtQuick
import QtQuick.Window

// O navegador da ilha (janela_navegador.py): abas, endereço e a página. As páginas ficam em NavegadorPagina.qml, que só existe com o WebEngine.
Window {
    id: raiz
    title: "Navegador"
    color: "#0b0c0f"
    width: Math.min(1100, Screen.desktopAvailableWidth - 40)
    height: Math.min(760, Screen.desktopAvailableHeight - 60)
    minimumWidth: encaixada ? 360 : 480
    minimumHeight: encaixada ? 260 : 360
    visible: false

    property bool encaixada: false             // por cima do painel da ilha (app_janela.py)
    readonly property bool ocupada: abas.count > 1 || !vazia          // com uma página aberta, a janela escondida não se encerra: perderia o que está nela
    property int atual: 0
    property int proxima: 1
    readonly property Item pagina: { var n = paginas.count; return atual < n ? paginas.itemAt(atual) : null }
    readonly property bool vazia: !pagina || pagina.vazia
    readonly property var atalhos: [["Google", "https://www.google.com/"], ["YouTube", "https://www.youtube.com/"], ["GitHub", "https://github.com/"], ["Maps", "https://www.google.com/maps"]]

    onClosing: ponte.encerrar()
    function novaAba(url) {                    // url "" = vazia, para escrever o endereço. null = quem chamou põe a página
        abas.append({numero: proxima++})
        atual = abas.count - 1
        var p = paginas.itemAt(atual)
        if (url) p.ir(url)
        else if (url === "") barra.focar()
        return p
    }
    function fecharAba(i) {                    // a última fecha o navegador, e a ilha volta ao painel
        if (abas.count === 1) return ponte.encerrar()
        var fica = i < atual || atual === abas.count - 1 ? atual - 1 : atual
        abas.remove(i)
        atual = Math.max(0, i === atual || i < atual ? fica : atual)
    }
    function ir(texto) {
        if (!texto.trim()) return
        if (!pagina) novaAba("")
        pagina.ir(ponte.paraEndereco(texto))
        pagina.focar()
    }
    Component.onCompleted: if (ponte.temWebEngine) novaAba("")

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "NAVEGADOR_ABRIR") {
                if (!ponte.temWebEngine) ponte.enviar("NAVEGADOR_EDGE", {url: d.url})
                else if (raiz.vazia && raiz.pagina) raiz.pagina.ir(d.url)
                else raiz.novaAba(d.url)
            }
            else if (acao === "FRENTE" && d.app === "navegador") { if (raiz.visibility === Window.Minimized) raiz.showNormal(); raiz.raise(); raiz.requestActivate() }
        }
        function onAvisar(texto, nivel) { aviso.mostrar({texto: texto, nivel: nivel}) }
    }
    Shortcut { sequences: ["Ctrl+T"]; onActivated: raiz.novaAba("") }
    Shortcut { sequences: ["Ctrl+W"]; onActivated: raiz.fecharAba(raiz.atual) }
    Shortcut { sequences: ["Ctrl+L", "F6"]; onActivated: barra.focar() }
    Shortcut { sequences: ["Ctrl+R", "F5"]; onActivated: if (raiz.pagina) raiz.pagina.recarregar() }
    Shortcut { sequences: ["Ctrl+Tab"]; onActivated: raiz.atual = (raiz.atual + 1) % Math.max(1, abas.count) }
    Shortcut { sequences: ["Alt+Left"]; onActivated: if (raiz.pagina) raiz.pagina.voltar() }
    Shortcut { sequences: ["Alt+Right"]; onActivated: if (raiz.pagina) raiz.pagina.avancar() }

    ListModel { id: abas }

    // ---- as abas ----
    Row {
        id: linhaAbas
        objectName: "linhaAbas"
        x: 8; y: 4
        width: parent.width - 16; height: 30
        spacing: 4
        readonly property real cada: Math.min(190, (width - 34 - spacing * abas.count) / Math.max(1, abas.count))
        Repeater {
            model: abas
            delegate: Rectangle {
                id: aba
                required property int index
                readonly property Item dela: { var n = paginas.count; return index < n ? paginas.itemAt(index) : null }
                readonly property bool escolhida: raiz.atual === index
                readonly property string nome: dela && dela.titulo || "Nova aba"
                width: linhaAbas.cada; height: 30; radius: 9
                color: escolhida ? "#252932" : areaAba.containsMouse ? "#1c1f26" : "transparent"
                border { width: activeFocus ? 2 : 0; color: "#d8dbe2" }
                activeFocusOnTab: true
                Keys.onReturnPressed: raiz.atual = index
                Keys.onSpacePressed: raiz.atual = index
                Keys.onDeletePressed: raiz.fecharAba(index)
                Accessible.role: Accessible.PageTab
                Accessible.name: nome
                Text {
                    anchors { left: parent.left; leftMargin: 10; right: fechar.visible ? fechar.left : parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: aba.nome
                    color: aba.escolhida ? "#e8ebf0" : "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                MouseArea { id: areaAba; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                    onClicked: (m) => m.button === Qt.MiddleButton ? raiz.fecharAba(aba.index) : raiz.atual = aba.index }
                Rectangle {
                    id: fechar
                    visible: aba.width > 60 && (aba.escolhida || areaAba.containsMouse || areaFechar.containsMouse)
                    anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    width: 22; height: 22; radius: 7
                    color: areaFechar.containsMouse ? "#343a47" : "transparent"
                    Text { anchors.centerIn: parent; text: "×"; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 14 } }
                    MouseArea { id: areaFechar; anchors.fill: parent; hoverEnabled: true; onClicked: raiz.fecharAba(aba.index)
                        Accessible.role: Accessible.Button; Accessible.name: "Fechar " + aba.nome; Accessible.onPressAction: raiz.fecharAba(aba.index) }
                }
            }
        }
        Botao { objectName: "novaAba"; visible: ponte.temWebEngine; width: 30; height: 30; tipo: "discreto"; texto: "+"; Accessible.name: "Nova aba"; onAcionado: raiz.novaAba("") }
    }

    // ---- o endereço ----
    Item {
        id: barra
        anchors { left: parent.left; right: parent.right; top: linhaAbas.bottom; topMargin: 4; leftMargin: 8; rightMargin: 8 }
        height: 36
        function focar() { entrada.forceActiveFocus(); entrada.selectAll() }
        Row {
            id: antes
            anchors.verticalCenter: parent.verticalCenter
            Botao { objectName: "paginaVoltar"; width: 34; height: 32; tipo: "discreto"; texto: "‹"; Accessible.name: "Página anterior"; ativo: !!raiz.pagina && raiz.pagina.podeVoltar; onAcionado: raiz.pagina.voltar() }
            Botao { objectName: "paginaAvancar"; width: 34; height: 32; tipo: "discreto"; texto: "›"; Accessible.name: "Próxima página"; ativo: !!raiz.pagina && raiz.pagina.podeAvancar; onAcionado: raiz.pagina.avancar() }
            Botao { objectName: "paginaRecarregar"; width: 34; height: 32; tipo: "discreto"; texto: raiz.pagina && raiz.pagina.carregando ? "×" : "↻"
                Accessible.name: raiz.pagina && raiz.pagina.carregando ? "Parar de carregar" : "Recarregar"; ativo: !raiz.vazia; onAcionado: raiz.pagina.recarregar() }
        }
        Rectangle {
            anchors { left: antes.right; leftMargin: 4; right: noEdge.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
            height: 34; radius: 10
            color: "#14161b"
            border { width: 1; color: entrada.activeFocus ? "#5aa9ff" : "#2a2e38" }
            TextInput {
                id: entrada
                objectName: "endereco"
                readonly property string daPagina: raiz.vazia ? "" : raiz.pagina.endereco
                onDaPaginaChanged: if (!activeFocus) text = daPagina
                onActiveFocusChanged: if (!activeFocus) { text = daPagina; cursorPosition = 0 }
                anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                verticalAlignment: TextInput.AlignVCenter
                clip: true; selectByMouse: true; activeFocusOnTab: true
                color: "#e8ebf0"; selectionColor: "#2b5d93"
                font { family: "Segoe UI"; pixelSize: 13 }
                onAccepted: raiz.ir(text)
                Keys.onEscapePressed: { text = daPagina; if (raiz.pagina) raiz.pagina.focar() }
                Accessible.role: Accessible.EditableText
                Accessible.name: "Endereço ou busca"
            }
            Text {
                visible: entrada.text === ""
                anchors { left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                elide: Text.ElideRight
                text: "Endereço ou busca"
                color: "#7d8494"; font: entrada.font
            }
        }
        Botao {
            id: noEdge
            objectName: "abrirNoEdge"
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            height: 32; tipo: "discreto"; texto: "Edge"
            Accessible.name: "Abrir esta página no Edge"
            onAcionado: ponte.enviar("NAVEGADOR_EDGE", {url: raiz.vazia ? "" : raiz.pagina.endereco})
        }
    }
    Rectangle {                                // o andamento
        visible: !!raiz.pagina && raiz.pagina.carregando
        anchors.top: barra.bottom; anchors.topMargin: 2
        height: 2; color: "#5aa9ff"
        width: raiz.pagina ? raiz.width * raiz.pagina.andamento / 100 : 0
    }

    // ---- as páginas ----
    Item {
        id: miolo
        anchors { left: parent.left; right: parent.right; top: barra.bottom; topMargin: 6; bottom: parent.bottom }
        Repeater {
            id: paginas
            model: abas
            delegate: Loader {
                id: lugar
                required property int index
                readonly property bool vazia: !item || item.vazia
                readonly property string titulo: item ? item.titulo : ""
                readonly property string endereco: item ? item.endereco : ""
                readonly property bool carregando: !!item && item.carregando
                readonly property int andamento: item ? item.andamento : 0
                readonly property bool podeVoltar: !!item && item.podeVoltar
                readonly property bool podeAvancar: !!item && item.podeAvancar
                function ir(url) { item.ir(url) }
                function voltar() { item.voltar() }
                function avancar() { item.avancar() }
                function recarregar() { item.recarregar() }
                function focar() { item.focar() }
                anchors.fill: parent
                visible: raiz.atual === index
                source: "NavegadorPagina.qml"
                Connections {
                    target: lugar.item
                    function onPediuJanela(pedido) { raiz.novaAba(null).item.receber(pedido) }
                    function onPediuFechar() { raiz.fecharAba(lugar.index) }
                    function onRecado(texto) { aviso.mostrar({texto: texto, nivel: "erro"}) }
                }
            }
        }
        Column {
            objectName: "inicioDoNavegador"
            visible: raiz.vazia && ponte.temWebEngine
            anchors.centerIn: parent
            width: Math.min(420, parent.width - 40)
            spacing: 16
            Text {
                width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: "Escreva um endereço ou o que quer procurar"
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 14 }
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 6
                Repeater {
                    model: raiz.atalhos
                    delegate: Botao { required property var modelData; objectName: "atalho_" + modelData[0]; texto: modelData[0]; onAcionado: raiz.ir(modelData[1]) }
                }
            }
        }
        Column {
            visible: !ponte.temWebEngine
            anchors.centerIn: parent
            width: Math.min(420, parent.width - 40)
            spacing: 14
            Text {
                width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: "Falta o PySide6-WebEngine para navegar aqui dentro. Para instalar, feche o agente e abra de novo pelo ABRIR_AGENTE.bat. Enquanto isso, use o Edge."
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
            }
        }
    }
    Aviso { id: aviso; z: 200 }
}
