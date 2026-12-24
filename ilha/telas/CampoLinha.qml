import QtQuick

// Campo de uma linha com rótulo em cima. "valor" vem do agente, e não apaga o que a pessoa está escrevendo.
Item {
    id: campo
    property string rotulo: ""
    property string valor: ""
    property string dica: ""
    property bool senha: false
    property bool ativo: true
    property alias texto: entrada.text
    readonly property bool mudou: entrada.text !== valor
    property bool tocado: false              // a pessoa escreveu algo (numa senha, vazio também é uma escolha)
    signal enviado(string texto)

    function focar() { entrada.forceActiveFocus() }
    function voltar() { entrada.text = valor; tocado = false }
    onValorChanged: if (!entrada.activeFocus) voltar()
    Component.onCompleted: voltar()
    implicitHeight: rotulo === "" ? 36 : 58
    implicitWidth: 180
    opacity: ativo ? 1 : 0.5

    Text {
        visible: campo.rotulo !== ""
        width: parent.width
        elide: Text.ElideRight
        text: campo.rotulo
        color: "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: 12 }
    }
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 36
        radius: 10
        color: "#0f1115"
        border { width: 1; color: entrada.activeFocus ? "#5aa9ff" : "#2a2e38" }
        TextInput {
            id: entrada
            anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            enabled: campo.ativo
            activeFocusOnTab: true
            echoMode: campo.senha ? TextInput.Password : TextInput.Normal
            color: "#e8ebf0"
            selectionColor: "#2b5d93"
            selectByMouse: true
            font { family: "Segoe UI"; pixelSize: 13 }
            onTextEdited: campo.tocado = true
            onAccepted: campo.enviado(text.trim())
            Accessible.role: Accessible.EditableText
            Accessible.name: campo.rotulo || campo.dica
            Accessible.passwordEdit: campo.senha
        }
        Text {
            visible: entrada.text === "" && entrada.preeditText === ""
            anchors { left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: campo.dica
            color: "#7d8494"
            font: entrada.font
        }
    }
}
