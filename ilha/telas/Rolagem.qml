import QtQuick

// Área que rola, com uma barra fina à direita.
Flickable {
    id: rolagem
    contentWidth: width
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    Rectangle {
        parent: rolagem
        z: 5
        visible: rolagem.contentHeight > rolagem.height + 1
        x: rolagem.width - 5
        y: rolagem.visibleArea.yPosition * rolagem.height
        width: 4; radius: 2
        height: Math.max(24, rolagem.visibleArea.heightRatio * rolagem.height)
        color: "#454c5b"
    }
}
