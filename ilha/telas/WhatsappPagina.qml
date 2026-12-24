import QtQuick
import QtWebEngine

// A página oficial do WhatsApp Web. Só é carregada (Loader, em AppWhatsapp.qml) se o PySide6-WebEngine estiver instalado.
// Nada aqui lê a página, escreve nela ou põe JavaScript nela.
Item {
    id: pagina
    property var pedido: null                  // a permissão (microfone, câmera...) que a página pediu e espera a pessoa
    property string problema: ""
    property bool carregando: true

    readonly property var oQue: {
        var t = {}
        t[WebEnginePermission.PermissionType.MediaAudioCapture] = "o microfone"
        t[WebEnginePermission.PermissionType.MediaVideoCapture] = "a câmera"
        t[WebEnginePermission.PermissionType.MediaAudioVideoCapture] = "a câmera e o microfone"
        t[WebEnginePermission.PermissionType.DesktopVideoCapture] = "a imagem da sua tela"
        t[WebEnginePermission.PermissionType.DesktopAudioVideoCapture] = "a imagem e o som da sua tela"
        t[WebEnginePermission.PermissionType.Geolocation] = "a sua localização"
        t[WebEnginePermission.PermissionType.ClipboardReadWrite] = "o que você copiou (área de transferência)"
        return t
    }
    function responder(sim) {
        if (!pedido) return
        if (sim) pedido.grant()
        else { pedido.deny(); pedido.reset() }              // sem o reset, um "não" valeria até fechar a janela
        pedido = null
    }
    function recarregar() { problema = ""; carregando = true; web.url = ponte.endereco; web.reload() }

    WebEngineView {
        id: web
        objectName: "web"
        anchors.fill: parent
        visible: pagina.problema === ""
        profile: ponte.perfilDaPagina
        url: ponte.endereco
        backgroundColor: "#111b21"
        zoomFactor: Math.max(0.6, Math.min(1, width / 760))        // a página mostra a lista e a conversa lado a lado: dentro da ilha, ela encolhe
        settings.playbackRequiresUserGesture: false       // o som de mensagem nova é da própria página
        settings.screenCaptureEnabled: false
        settings.pluginsEnabled: false
        // o console da página pode citar conversas: não vai para lugar nenhum
        onJavaScriptConsoleMessage: {}
        onLoadingChanged: (info) => {
            pagina.carregando = info.status === WebEngineView.LoadStartedStatus
            if (info.status === WebEngineView.LoadFailedStatus) pagina.problema = "Não consegui abrir o WhatsApp Web. Confira a internet."
        }
        onRenderProcessTerminated: (status) => { if (status !== WebEngineView.NormalTerminationStatus) pagina.problema = "A página do WhatsApp parou de funcionar." }
        // nesta janela só entra o WhatsApp Web. Os links das conversas pedem uma janela nova: vão para o navegador da pessoa, com o clique dela
        onNavigationRequested: (r) => {
            if (!r.isMainFrame || ponte.daPagina(r.url)) return r.accept()
            r.reject()
            ponte.avisar("Só o WhatsApp abre nesta janela. A página tentou ir para outro lugar.", "erro")
        }
        onNewWindowRequested: (r) => { if (r.userInitiated) ponte.abrirFora(r.requestedUrl) }
        onPermissionRequested: (p) => {
            if (!ponte.daPagina(p.origin)) p.deny()
            else if (p.permissionType === WebEnginePermission.PermissionType.Notifications) p.grant()
            else if (!pagina.oQue[p.permissionType] || pagina.pedido) p.deny()
            else pagina.pedido = p
        }
    }

    Column {
        anchors.centerIn: parent
        width: Math.min(420, parent.width - 60)
        spacing: 14
        visible: pagina.problema !== ""
        Text {
            objectName: "problema"
            width: parent.width; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
            text: pagina.problema; textFormat: Text.PlainText
            color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14 }
        }
        Botao { anchors.horizontalCenter: parent.horizontalCenter; texto: "Tentar de novo"; onAcionado: pagina.recarregar() }
    }

    Rectangle {
        objectName: "pedidoDaPagina"
        visible: !!pagina.pedido
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 52
        color: "#252932"
        Text {
            anchors { left: parent.left; leftMargin: 16; right: respostas.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: pagina.pedido ? "O WhatsApp quer usar " + pagina.oQue[pagina.pedido.permissionType] + "." : ""
            color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13 }
        }
        Row {
            id: respostas
            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 8
            Botao { texto: "Não"; Accessible.name: "Não permitir"; onAcionado: pagina.responder(false) }
            Botao { objectName: "permitirPedido"; tipo: "principal"; texto: "Permitir agora"; onAcionado: pagina.responder(true) }
        }
    }
}
