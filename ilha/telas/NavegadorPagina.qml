import QtQuick
import QtWebEngine

// Uma aba do navegador da ilha. Nada aqui lê a página nem põe JavaScript nela.
Item {
    id: pagina
    property bool vazia: true
    property string problema: ""
    property var pedido: null                  // a permissão (microfone, câmera...) que a página pediu e espera a pessoa
    readonly property string titulo: vazia ? "" : web.title || endereco
    readonly property string endereco: web.url.toString()
    readonly property bool carregando: web.loading
    readonly property int andamento: web.loadProgress
    readonly property bool podeVoltar: web.canGoBack
    readonly property bool podeAvancar: web.canGoForward
    signal pediuJanela(var pedido)
    signal pediuFechar()
    signal recado(string texto)

    function ir(url) {
        if (!ponte.daWeb(url)) return recado("Este navegador só abre páginas da internet.")
        vazia = false; problema = ""; web.url = url
    }
    function receber(p) { vazia = false; p.openIn(web) }
    function voltar() { problema = ""; web.goBack() }
    function avancar() { problema = ""; web.goForward() }
    function recarregar() { problema = ""; if (web.loading) web.stop(); else web.reload() }
    function focar() { web.forceActiveFocus() }
    function responder(sim) {
        if (!pedido) return
        if (sim) pedido.grant()
        else { pedido.deny(); pedido.reset() }
        pedido = null
    }
    readonly property var oQue: {
        var t = {}
        t[WebEnginePermission.PermissionType.MediaAudioCapture] = "o microfone"
        t[WebEnginePermission.PermissionType.MediaVideoCapture] = "a câmera"
        t[WebEnginePermission.PermissionType.MediaAudioVideoCapture] = "a câmera e o microfone"
        t[WebEnginePermission.PermissionType.Geolocation] = "a sua localização"
        t[WebEnginePermission.PermissionType.ClipboardReadWrite] = "o que você copiou (área de transferência)"
        return t
    }

    WebEngineView {
        id: web
        objectName: "web"
        anchors.fill: parent
        visible: !pagina.vazia && pagina.problema === ""
        profile: ponte.perfilDaPagina
        backgroundColor: "#ffffff"
        settings.pluginsEnabled: true          // só para ler PDF
        settings.pdfViewerEnabled: true
        settings.screenCaptureEnabled: false
        settings.localContentCanAccessFileUrls: false
        onJavaScriptConsoleMessage: {}         // pode citar o que a pessoa vê: não vai para lugar nenhum
        onLoadingChanged: (info) => {
            if (info.status === WebEngineView.LoadStartedStatus) pagina.problema = ""
            else if (info.status === WebEngineView.LoadFailedStatus && info.errorCode !== -3) pagina.problema = "Não consegui abrir esta página. Confira o endereço e a internet."
        }
        onRenderProcessTerminated: (status) => { if (status !== WebEngineView.NormalTerminationStatus) pagina.problema = "Esta página parou de funcionar." }
        onNavigationRequested: (r) => {
            if (!r.isMainFrame || ponte.daWeb(r.url)) return r.accept()
            r.reject()
            if (r.url.toString().startsWith("mailto:")) ponte.abrirFora(r.url)
            else pagina.recado("Este navegador só abre páginas da internet.")
        }
        onNewWindowRequested: (r) => { if (r.userInitiated) pagina.pediuJanela(r); else pagina.recado("A página tentou abrir outra janela sozinha, e eu bloqueei.") }
        onWindowCloseRequested: pagina.pediuFechar()
        onPermissionRequested: (p) => { if (!pagina.oQue[p.permissionType] || pagina.pedido) p.deny(); else pagina.pedido = p }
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
        height: colunaPedido.implicitHeight + 20
        color: "#252932"
        Column {
            id: colunaPedido
            x: 14; y: 10; width: parent.width - 28; spacing: 8
            Text {
                width: parent.width; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText
                text: pagina.pedido ? pagina.pedido.origin.toString() + " quer usar " + pagina.oQue[pagina.pedido.permissionType] + "." : ""
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13 }
            }
            Row {
                spacing: 8
                Botao { texto: "Não"; Accessible.name: "Não permitir"; onAcionado: pagina.responder(false) }
                Botao { objectName: "permitirPedido"; tipo: "principal"; texto: "Permitir agora"; onAcionado: pagina.responder(true) }
            }
        }
    }
}
