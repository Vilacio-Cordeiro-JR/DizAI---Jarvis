import QtQuick

// Cartão de um pedido: permissão (Negar / Permitir) ou pergunta do Claude (opções).
Column {
    id: cartao
    property var pedido: null
    property int total: 1
    property real alturaTexto: 190       // até onde a descrição cresce antes de rolar
    property real agora: 0
    property bool armado: false          // ignora cliques logo que o cartão aparece
    property int indice: 0               // pergunta atual
    property var respostas: ({})
    property var marcadas: []
    readonly property bool ehPergunta: !!pedido && pedido.tipo === "pergunta"
    readonly property var pergunta: ehPergunta ? (pedido?.perguntas[indice] ?? null) : null
    readonly property color cor: pedido && pedido.origem === "claude" ? "#e0956a" : "#5aa9ff"
    readonly property real resta: pedido ? Math.max(0, pedido.expiraEm - agora) : 0
    signal responder(var dados)

    spacing: 10
    readonly property string pedidoId: pedido ? String(pedido.id) : ""
    onPedidoIdChanged: {                 // só com outro pedido: a fila que cresce atrás dele não apaga as respostas já dadas
        indice = 0; respostas = ({}); marcadas = []; armado = false; armar.restart(); rolagem.contentY = 0
    }
    Timer { id: armar; interval: 700; onTriggered: cartao.armado = true }

    function escolher(rotulo) {
        var r = respostas; r[pergunta.question] = rotulo; respostas = r
        if (indice + 1 < pedido.perguntas.length) { indice++; marcadas = []; armado = false; armar.restart() }
        else responder({decisao: "respondido", respostas: respostas})
    }

    Item {
        width: parent.width
        height: 20
        Rectangle { id: ponto; width: 8; height: 8; radius: 4; color: cartao.cor; anchors.verticalCenter: parent.verticalCenter }
        Text {
            anchors { left: ponto.right; leftMargin: 8; right: contagem.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            text: cartao.pedido ? cartao.pedido.titulo : ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#e8ebf0"
            font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
        }
        Text {
            id: contagem
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            text: (cartao.total > 1 ? "1 de " + cartao.total + "   " : "") + Math.ceil(cartao.resta) + " s"
            color: "#8a90a0"
            font { family: "Segoe UI"; pixelSize: 12 }
        }
    }
    Text {
        visible: text !== ""
        width: parent.width
        text: !cartao.pedido ? "" : cartao.ehPergunta ? (cartao.pergunta?.question ?? "")
            : (cartao.pedido.autor ? cartao.pedido.autor + " pediu. Alerta: " : "") + (cartao.pedido.motivo || "")
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        color: cartao.ehPergunta ? "#e8ebf0" : "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: cartao.ehPergunta ? 14 : 13 }
    }

    // o que será feito, inteiro: nunca cortado com "..."
    Rectangle {
        visible: !cartao.ehPergunta
        width: parent.width
        height: Math.min(descricao.implicitHeight, cartao.alturaTexto) + 20
        radius: 10
        color: "#14161b"
        border { width: 1; color: "#2a2e38" }
        Flickable {
            id: rolagem
            anchors { fill: parent; margins: 10 }
            contentHeight: descricao.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            TextEdit {
                id: descricao
                width: rolagem.width - 8
                text: cartao.pedido && !cartao.ehPergunta ? cartao.pedido.descricao : ""
                textFormat: TextEdit.PlainText
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                color: "#d8dbe2"
                font { family: "Consolas"; pixelSize: 13 }
            }
        }
        Rectangle {
            visible: rolagem.contentHeight > rolagem.height + 1
            anchors { right: parent.right; rightMargin: 5 }
            width: 4; radius: 2; color: "#5b6273"
            y: 10 + rolagem.visibleArea.yPosition * rolagem.height
            height: Math.max(20, rolagem.visibleArea.heightRatio * rolagem.height)
        }
    }
    Text {
        visible: !cartao.ehPergunta && rolagem.contentHeight > rolagem.height + 1 && !rolagem.atYEnd
        text: "Há mais texto. Role para ler tudo antes de permitir."
        color: "#e5a93b"
        font { family: "Segoe UI"; pixelSize: 12 }
    }

    // opções da pergunta
    Repeater {
        model: cartao.pergunta ? cartao.pergunta.options : []
        delegate: Rectangle {
            id: opcao
            required property var modelData
            readonly property bool marcada: cartao.marcadas.indexOf(modelData.label) >= 0
            width: cartao.width
            height: textos.implicitHeight + 16
            radius: 10
            color: areaOpcao.containsMouse ? "#2a2f3a" : "#1c1f26"
            border { width: 1; color: marcada ? cartao.cor : "#2a2e38" }
            Accessible.role: Accessible.Button
            Accessible.name: modelData.label
            Column {
                id: textos
                anchors { left: parent.left; right: parent.right; margins: 12; verticalCenter: parent.verticalCenter }
                Text {
                    width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: (opcao.marcada ? "✓  " : "") + opcao.modelData.label
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
                }
                Text {
                    visible: text !== ""
                    width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                    maximumLineCount: 2; elide: Text.ElideRight
                    text: opcao.modelData.description || ""
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
            MouseArea {
                id: areaOpcao
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                    if (!cartao.armado) return
                    if (!cartao.pergunta.multiSelect) return cartao.escolher(opcao.modelData.label)
                    var m = cartao.marcadas.slice(), i = m.indexOf(opcao.modelData.label)
                    if (i >= 0) m.splice(i, 1); else m.push(opcao.modelData.label)
                    cartao.marcadas = m
                }
            }
        }
    }

    Item {
        width: parent.width
        height: 34
        Botao {
            visible: !!cartao.pedido && cartao.pedido.origem === "claude" && !cartao.pedido.agente      // os do Escritório não têm outra janela
            tipo: "discreto"
            texto: "Responder no Claude"
            onAcionado: cartao.responder({decisao: "la"})
        }
        Row {
            anchors.right: parent.right
            spacing: 8
            Botao {
                visible: !cartao.ehPergunta
                texto: "Negar"
                width: 104
                onAcionado: if (cartao.armado) cartao.responder({decisao: "negar"})
            }
            Botao {
                visible: !cartao.ehPergunta
                texto: "Permitir"
                width: 104
                tipo: "principal"
                destaque: cartao.cor
                ativo: cartao.armado
                onAcionado: cartao.responder({decisao: "permitir"})
            }
            Botao {
                visible: cartao.ehPergunta && !!cartao.pergunta?.multiSelect
                texto: "Confirmar"
                tipo: "principal"
                destaque: cartao.cor
                ativo: cartao.armado && cartao.marcadas.length > 0
                onAcionado: cartao.escolher(cartao.marcadas.join(", "))
            }
        }
    }
    Rectangle {   // tempo que falta
        width: parent.width; height: 2; radius: 1; color: "#1c1f26"
        Rectangle {
            height: 2; radius: 1; color: cartao.cor
            width: cartao.pedido ? parent.width * Math.min(1, cartao.resta / cartao.pedido.espera) : 0
        }
    }
}
