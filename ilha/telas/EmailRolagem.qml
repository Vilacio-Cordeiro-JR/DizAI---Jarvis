import QtQuick

// Rolagem que acompanha o teclado: ao chegar com Tab num campo que está fora da vista, ele aparece.
// Usada pelas telas do app E-mail quando não cabem na altura da janela.
Rolagem {
    id: rolagem
    readonly property Item foco: Window.activeFocusItem
    onFocoChanged: if (foco && foco.visible) mostrar(foco)

    function mostrar(item) {
        var pai = item
        while (pai && pai !== contentItem) pai = pai.parent
        if (!pai || item === contentItem || contentHeight <= height || item.height > height) return
        var y = item.mapToItem(contentItem, 0, 0).y
        if (y < contentY) contentY = Math.max(0, y - 6)
        else if (y + item.height > contentY + height) contentY = Math.min(contentHeight - height, y + item.height - height + 6)
    }
}
