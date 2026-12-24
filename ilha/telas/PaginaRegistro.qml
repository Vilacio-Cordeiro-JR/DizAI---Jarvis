import QtQuick

// O que o agente fez, com hora.
Item {
    id: pagina
    property var linhas
    property bool detalhes: false
    readonly property var cores: ({ok: "#4cc38a", erro: "#f08a92", debug: "#8a90a0", entrada: "#f0cd8a", saida: "#8cc4ff"})

    Item {
        id: topo
        width: parent.width - 12; height: 34
        Chave {
            width: parent.width - 120
            anchors.verticalCenter: parent.verticalCenter
            rotulo: "Mostrar detalhes"
            ligada: pagina.detalhes
            destaque: "#5aa9ff"
            onMudar: (sim) => { pagina.detalhes = sim; Qt.callLater(lista.positionViewAtEnd) }
        }
        Botao {
            anchors.right: parent.right
            texto: "Limpar"; tipo: "discreto"
            onAcionado: { pagina.linhas.clear(); ponte.enviar("LOG_LIMPAR", {}) }
        }
    }
    Rectangle {
        anchors { top: topo.bottom; topMargin: 12; bottom: parent.bottom; left: parent.left; right: parent.right; rightMargin: 12 }
        radius: 14
        color: "#14161b"
        ListView {
            id: lista
            objectName: "registro"
            property bool noFim: true
            anchors { fill: parent; margins: 14 }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: pagina.linhas
            onMovementEnded: noFim = atYEnd
            onCountChanged: if (noFim) Qt.callLater(positionViewAtEnd)
            onVisibleChanged: if (visible && noFim) Qt.callLater(positionViewAtEnd)
            delegate: Item {
                id: linha
                required property string hora
                required property string nivel
                required property string texto
                readonly property bool some: nivel === "debug" && !pagina.detalhes
                visible: !some
                width: lista.width - 8; height: some ? 0 : conteudo.implicitHeight + 6
                Text { text: linha.hora; color: "#7d8494"; font { family: "Consolas"; pixelSize: 12 } }
                TextEdit {
                    id: conteudo
                    x: 72; width: parent.width - x
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    text: linha.texto
                    color: pagina.cores[linha.nivel] || "#d8dbe2"
                    selectionColor: "#2b5d93"
                    font { family: "Consolas"; pixelSize: 12 }
                }
            }
        }
        Text {
            visible: lista.count === 0
            anchors.centerIn: parent
            text: "Nada registrado ainda."
            color: "#a3a9b8"
            font { family: "Segoe UI"; pixelSize: 13 }
        }
    }
}
