import QtQuick

// Lista de mensagens. Itens do modelo: {autor, texto, meu, tipo, cartao, aberto} (tipo: "fala" ou "ferramenta").
// cartao: o que ficou pronto, em JSON ("" = sem cartão). aberto: o "Ver tudo" dele, guardado aqui porque a lista recria os itens.
ListView {
    id: lista
    property string vazio: ""
    property bool noFim: true
    signal acionado(string acao, var dados)    // um botão do cartão
    clip: true
    spacing: 8
    boundsBehavior: Flickable.StopAtBounds
    onMovementEnded: noFim = atYEnd
    onCountChanged: if (noFim) Qt.callLater(positionViewAtEnd)
    onHeightChanged: if (noFim) Qt.callLater(positionViewAtEnd)
    onContentHeightChanged: {                  // um texto que abre, uma imagem que some
        if (assentando.running) Qt.callLater(assentar)
        else if (noFim && !moving) Qt.callLater(positionViewAtEnd)
    }

    function abrirCartao(i, sim) {
        noFim = false                          // abrir no fim da lista não pode empurrar o que a pessoa está lendo
        assentando.fechado = sim ? -1 : i
        assentando.restart()
        model.setProperty(i, "aberto", sim)
    }
    function assentar() {                      // as alturas novas só valem no quadro seguinte
        if (moving) return
        var dono = assentando.fechado < 0 ? null : itemAtIndex(assentando.fechado)
        if (dono && dono.y < contentY) positionViewAtIndex(assentando.fechado, ListView.Beginning)
        rolarAte(contentY)
    }
    Timer { id: assentando; property int fechado: -1; interval: 120; onTriggered: lista.assentar() }
    function rolarAte(y) {
        contentY = Math.max(originY, Math.min(y, originY + contentHeight - height))
        noFim = atYEnd
    }
    function revelar(quem) {
        var y = quem.mapToItem(contentItem, 0, 0).y
        if (y < contentY) rolarAte(y - 8)
        else if (y + quem.height > contentY + height) rolarAte(y + quem.height + 8 - height)
    }

    delegate: Column {
        id: item
        required property string autor
        required property string texto
        required property bool meu
        required property string tipo
        required property int index
        required property string cartao
        required property bool aberto
        readonly property bool soCartao: cartao !== "" && texto === ""
        width: ListView.view.width
        spacing: 3

        Text {
            visible: item.tipo === "fala" && !item.soCartao
            anchors.right: item.meu ? parent.right : undefined
            text: item.autor
            textFormat: Text.PlainText
            color: "#8a90a0"
            font { family: "Segoe UI"; pixelSize: 11 }
        }
        Text {
            visible: item.tipo === "ferramenta"
            width: parent.width
            text: item.texto
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            color: "#8a90a0"
            font { family: "Consolas"; pixelSize: 12 }
        }
        Rectangle {
            visible: item.tipo === "fala" && !item.soCartao
            anchors.right: item.meu ? parent.right : undefined
            width: Math.min(corpo.implicitWidth + 24, parent.width * 0.88)
            height: corpo.implicitHeight + 16
            radius: 12
            color: item.meu ? "#2b5d93" : "#1c1f26"
            TextEdit {
                id: corpo
                x: 12; y: 8
                width: parent.width - 24
                text: item.texto
                textFormat: TextEdit.PlainText   // o texto vem de fora: nunca interpretar como HTML
                wrapMode: TextEdit.Wrap
                readOnly: true
                selectByMouse: true
                selectionColor: "#5aa9ff"
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 14 }
            }
        }
        Loader {
            id: porta
            readonly property Column fala: item       // dentro do cartão, "item" é o do Loader
            active: item.cartao !== ""
            visible: active
            width: parent.width - 8            // a barra de rolagem fica fora do cartão
            sourceComponent: CartaoResultado {
                objectName: "cartaoResultado"
                json: porta.fala.cartao
                aberto: porta.fala.aberto
                alturaImagem: Math.max(90, Math.min(170, lista.height * 0.5))
                onAcionado: (acao, dados) => lista.acionado(acao, dados)
                onAbrir: (sim) => lista.abrirCartao(porta.fala.index, sim)
                onFocou: (quem) => lista.revelar(quem)
            }
        }
    }

    Text {
        visible: lista.count === 0 && lista.vazio !== ""
        anchors.centerIn: parent
        width: parent.width - 40
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: lista.vazio
        color: "#8a90a0"
        font { family: "Segoe UI"; pixelSize: 13 }
    }
    Rectangle {   // barra de rolagem
        visible: lista.contentHeight > lista.height
        anchors.right: parent.right
        width: 3; radius: 2
        color: "#3a4050"
        y: lista.visibleArea.yPosition * lista.height
        height: Math.max(24, lista.visibleArea.heightRatio * lista.height)
    }
}
