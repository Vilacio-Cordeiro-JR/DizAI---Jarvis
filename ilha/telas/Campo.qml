import QtQuick

// Campo de texto de uma linha que cresce até 4. Enter envia, Shift+Enter quebra a linha.
Rectangle {
    id: campo
    property alias texto: entrada.text
    property string dica: ""
    signal enviado(string texto)
    function focar() { entrada.forceActiveFocus() }

    implicitHeight: Math.min(entrada.implicitHeight, 84) + 16
    radius: 12
    color: "#1c1f26"
    border.width: 1
    border.color: entrada.activeFocus ? "#5aa9ff" : "#2a2e38"

    Flickable {
        id: rolagem
        anchors { fill: parent; margins: 8; leftMargin: 12; rightMargin: 12 }
        contentHeight: entrada.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        TextEdit {
            id: entrada
            width: rolagem.width
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            color: "#e8ebf0"
            selectionColor: "#2b5d93"
            selectByMouse: true
            font { family: "Segoe UI"; pixelSize: 14 }
            Accessible.role: Accessible.EditableText
            Accessible.name: campo.dica
            onCursorRectangleChanged: {
                if (cursorRectangle.y < rolagem.contentY) rolagem.contentY = cursorRectangle.y
                else if (cursorRectangle.y + cursorRectangle.height > rolagem.contentY + rolagem.height)
                    rolagem.contentY = cursorRectangle.y + cursorRectangle.height - rolagem.height
            }
            Keys.onPressed: (e) => {
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    e.accepted = true
                    if (text.trim() !== "") { campo.enviado(text.trim()); text = "" }
                }
            }
        }
    }
    Text {
        visible: entrada.text === "" && entrada.preeditText === ""
        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
        text: campo.dica
        color: "#8a90a0"
        font: entrada.font
    }
}
