import QtQuick

// Bloco de uma página do painel: título, uma linha de explicação e o conteúdo, um embaixo do outro.
Rectangle {
    id: cartao
    property string titulo: ""
    property string texto: ""
    property alias espaco: dentro.spacing
    default property alias conteudo: dentro.data

    implicitHeight: coluna.implicitHeight + 32
    radius: 14
    color: "#14161b"

    Column {
        id: coluna
        x: 16; y: 16
        width: parent.width - 32
        spacing: 12
        Column {
            visible: cartao.titulo !== ""
            width: parent.width
            spacing: 2
            Text {
                text: cartao.titulo
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
            }
            Text {
                visible: cartao.texto !== ""
                width: parent.width
                wrapMode: Text.Wrap
                text: cartao.texto
                textFormat: Text.PlainText
                color: "#a3a9b8"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
        Column {
            id: dentro
            width: parent.width
            spacing: 12
        }
    }
}
