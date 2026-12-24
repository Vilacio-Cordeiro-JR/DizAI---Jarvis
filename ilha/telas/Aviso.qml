import QtQuick

// Resultado do que a pessoa acabou de fazer, embaixo da janela. Some sozinho ou com um clique.
Rectangle {
    id: raiz
    property var aviso: null                   // {texto, nivel}
    function mostrar(d) { aviso = d; somir.restart() }

    visible: aviso !== null
    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 20 }
    width: Math.min(textoAviso.implicitWidth + 52, parent.width - (parent.width < 600 ? 32 : 80))
    height: textoAviso.implicitHeight + 20
    radius: 12
    color: "#252932"
    border { width: 1; color: "#343a47" }
    Timer { id: somir; interval: raiz.aviso && raiz.aviso.nivel === "erro" ? 9000 : 4000; onTriggered: raiz.aviso = null }
    Rectangle {
        x: 16; width: 8; height: 8; radius: 4
        anchors.verticalCenter: parent.verticalCenter
        color: !raiz.aviso ? "transparent" : raiz.aviso.nivel === "erro" ? "#f08a92" : raiz.aviso.nivel === "ok" ? "#4cc38a" : "#5aa9ff"
    }
    Text {
        id: textoAviso
        objectName: "textoAviso"
        anchors { left: parent.left; leftMargin: 34; right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
        wrapMode: Text.Wrap
        maximumLineCount: 4
        elide: Text.ElideRight
        text: raiz.aviso ? raiz.aviso.texto : ""
        textFormat: Text.PlainText
        color: "#e8ebf0"
        font { family: "Segoe UI"; pixelSize: 13 }
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
    }
    MouseArea { anchors.fill: parent; onClicked: raiz.aviso = null }
}
