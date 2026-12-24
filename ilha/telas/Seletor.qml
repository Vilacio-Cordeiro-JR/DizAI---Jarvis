import QtQuick
import QtQuick.Window

// Lista suspensa. opcoes: [{id, nome, detalhe, problema}]. Quem usa guarda o valor em "atual" e muda em resposta a escolher(id).
Item {
    id: seletor
    property var opcoes: []
    property string atual: ""
    property bool aberto: false
    property string rotulo: "Modelo da conversa"
    property bool direita: false             // a lista se alinha pela direita
    property real alturaMaxima: 264          // da lista aberta
    property bool acima: false               // abre para cima, quando não cabe embaixo
    property int marcada: 0                  // a opção destacada pelo teclado
    readonly property var escolhida: opcoes.find(o => o.id === atual) || ({nome: "", detalhe: ""})
    signal escolher(string id)
    readonly property real alturaAberto: quadro.height + 8

    function abrir() {
        marcada = Math.max(0, opcoes.findIndex(o => o.id === atual))
        acima = mapToItem(null, 0, 0).y + height + 4 + quadro.height > Window.height - 12
        aberto = true
        mostrarMarcada()
    }
    function mostrarMarcada() { corrida.contentY = Math.max(Math.min(corrida.contentY, marcada * 48), marcada * 48 + 48 - corrida.height, 0) }
    function usar(i) { aberto = false; if (opcoes[i] && opcoes[i].id !== atual) escolher(opcoes[i].id) }
    property var cores: null                 // {id: cor}, para listas que não são de modelos
    function cor(id) { if (cores && cores[id]) return cores[id]; return id === "claude" ? "#e0956a" : id === "groq" || id.startsWith("nuvem") ? "#f0c24b" : id === "mesmo" || id === "auto" ? "#8a90a0" : "#5aa9ff" }

    implicitWidth: 220
    implicitHeight: 34
    z: aberto ? 100 : 1
    activeFocusOnTab: true
    onActiveFocusChanged: if (!activeFocus) aberto = false
    onVisibleChanged: if (!visible) aberto = false
    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_Space || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (aberto) usar(marcada); else abrir() }
        else if (e.key === Qt.Key_Down) { if (aberto) { marcada = Math.min(opcoes.length - 1, marcada + 1); mostrarMarcada() } else abrir() }
        else if (e.key === Qt.Key_Up && aberto) { marcada = Math.max(0, marcada - 1); mostrarMarcada() }
        else if (e.key === Qt.Key_Escape && aberto) aberto = false
        else return
        e.accepted = true
    }
    Accessible.role: Accessible.ComboBox
    Accessible.name: rotulo + ": " + escolhida.nome

    Rectangle {
        anchors.fill: parent
        radius: 10
        color: areaSeletor.containsMouse || seletor.aberto ? "#343a47" : "#252932"
        border.width: seletor.activeFocus ? 2 : 0
        border.color: "#d8dbe2"
        Rectangle {
            id: bolinha
            x: 12; width: 8; height: 8; radius: 4
            anchors.verticalCenter: parent.verticalCenter
            color: seletor.cor(seletor.atual)
        }
        Text {
            id: nomeAtual
            anchors { left: bolinha.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
            text: seletor.escolhida.nome
            textFormat: Text.PlainText
            color: "#e8ebf0"
            font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
        }
        Text {
            anchors { left: nomeAtual.right; leftMargin: 8; right: seta.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: seletor.escolhida.detalhe || ""
            textFormat: Text.PlainText
            color: "#a3a9b8"
            font { family: "Segoe UI"; pixelSize: 12 }
        }
        Text {
            id: seta
            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            text: seletor.aberto ? "▴" : "▾"
            color: "#a3a9b8"
            font.pixelSize: 12
        }
        MouseArea {
            id: areaSeletor
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { if (seletor.aberto) seletor.aberto = false; else { seletor.forceActiveFocus(); seletor.abrir() } }
        }
    }

    Rectangle {
        id: quadro
        visible: seletor.aberto
        x: seletor.direita ? parent.width - width : 0
        y: seletor.acima ? -height - 4 : parent.height + 4
        width: 330
        height: Math.min(lista.implicitHeight, seletor.alturaMaxima) + 8
        radius: 12
        color: "#1c1f26"
        border { width: 1; color: "#343a47" }
        Rolagem {
            id: corrida
            anchors { fill: parent; margins: 4 }
            contentHeight: lista.implicitHeight
            Column {
                id: lista
                width: corrida.width
                Repeater {
                    model: seletor.opcoes
                    delegate: Rectangle {
                        id: opcao
                        required property var modelData
                        required property int index
                        width: lista.width; height: 48; radius: 9
                        color: seletor.marcada === index ? "#2a2f3a" : "transparent"
                        Accessible.role: Accessible.ListItem
                        Accessible.name: modelData.nome
                        Rectangle { x: 12; y: 13; width: 8; height: 8; radius: 4; color: seletor.cor(opcao.modelData.id) }
                        Text {
                            x: 30; y: 7
                            text: opcao.modelData.nome + (opcao.modelData.id === seletor.atual ? "  ✓" : "")
                            textFormat: Text.PlainText
                            color: "#e8ebf0"
                            font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
                        }
                        Text {
                            x: 30; y: 26; width: parent.width - 40
                            elide: Text.ElideRight
                            text: opcao.modelData.problema || opcao.modelData.resumo
                            textFormat: Text.PlainText
                            color: opcao.modelData.problema ? "#f08a92" : "#a3a9b8"
                            font { family: "Segoe UI"; pixelSize: 12 }
                        }
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: seletor.marcada = opcao.index
                            onClicked: seletor.usar(opcao.index)
                        }
                    }
                }
            }
        }
    }
}
