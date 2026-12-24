import QtQuick

// Botão de texto. tipo: "normal", "principal" ou "discreto".
Rectangle {
    id: botao
    property string texto: ""
    property string tipo: "normal"
    property bool ativo: true
    property color destaque: "#5aa9ff"
    signal acionado()

    implicitWidth: rotulo.implicitWidth + 28
    implicitHeight: 34
    radius: 10
    opacity: ativo ? 1 : 0.4
    color: tipo === "principal" ? (area.containsMouse ? Qt.lighter(destaque, 1.12) : destaque)
         : tipo === "discreto" ? (area.containsMouse ? "#1c1f26" : "transparent")
         : (area.containsMouse ? "#343a47" : "#252932")
    Behavior on color { ColorAnimation { duration: 120 } }

    activeFocusOnTab: ativo
    border.width: activeFocus ? 2 : 0
    border.color: "#d8dbe2"
    Keys.onReturnPressed: if (ativo) acionado()
    Keys.onSpacePressed: if (ativo) acionado()
    Accessible.role: Accessible.Button
    Accessible.name: texto

    Text {
        id: rotulo
        anchors.centerIn: parent
        width: Math.min(implicitWidth, botao.width - 16)
        elide: Text.ElideRight
        text: botao.texto
        textFormat: Text.PlainText
        color: botao.tipo === "principal" ? "#0b0c0f" : botao.tipo === "discreto" ? "#a3a9b8" : "#d8dbe2"
        font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        enabled: botao.ativo
        cursorShape: Qt.PointingHandCursor
        onClicked: botao.acionado()
    }
}
