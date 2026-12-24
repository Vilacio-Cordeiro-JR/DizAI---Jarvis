import QtQuick

// Interruptor liga/desliga com rótulo. Quem usa guarda o estado em "ligada" e muda em resposta a mudar(sim).
Item {
    id: chave
    property string rotulo: ""
    property bool ligada: false
    property bool ativa: true
    property color destaque: "#a78bfa"
    signal mudar(bool sim)

    implicitHeight: 24
    height: implicitHeight
    opacity: ativa ? 1 : 0.4
    activeFocusOnTab: ativa
    Keys.onSpacePressed: if (ativa) mudar(!ligada)
    Keys.onReturnPressed: if (ativa) mudar(!ligada)
    Accessible.role: Accessible.CheckBox
    Accessible.name: rotulo
    Accessible.checked: ligada

    Rectangle {
        id: trilho
        width: 36; height: 20; radius: 10
        anchors.verticalCenter: parent.verticalCenter
        color: chave.ligada ? chave.destaque : "#343a47"
        border.width: chave.activeFocus ? 2 : 0
        border.color: "#d8dbe2"
        Behavior on color { ColorAnimation { duration: 120 } }
        Rectangle {
            width: 14; height: 14; radius: 7
            anchors.verticalCenter: parent.verticalCenter
            x: chave.ligada ? 19 : 3
            color: "#f4f5f8"
            Behavior on x { NumberAnimation { duration: 120 } }
        }
    }
    Text {
        id: textoChave
        anchors { left: trilho.right; leftMargin: 10; right: parent.right; verticalCenter: parent.verticalCenter }
        elide: Text.ElideRight
        text: chave.rotulo
        textFormat: Text.PlainText
        color: "#d8dbe2"
        font { family: "Segoe UI"; pixelSize: 13 }
    }
    MouseArea {
        width: trilho.width + 10 + textoChave.contentWidth; height: parent.height
        enabled: chave.ativa
        cursorShape: Qt.PointingHandCursor
        onClicked: chave.mudar(!chave.ligada)
    }
}
