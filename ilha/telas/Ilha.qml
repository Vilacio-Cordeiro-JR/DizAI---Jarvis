import QtQuick
import QtQuick.Window

Window {
    id: raiz
    title: "Ilha do agente"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint
    color: "transparent"
    visible: false
    width: aberta ? conjunto.width : Math.min(600, Screen.width)
    height: aberta ? conjunto.height : Math.min(640, Screen.height - 60)

    // ---------- estado ----------
    property bool aberta: false
    property bool fixada: false
    readonly property var abas: [["agente", "Conversa"], ["tarefas", "Tarefas"], ["servidor", "Servidor"], ["voz", "Voz"]]
    property string aba: "agente"
    property var estado: ({estado: "desconectado", detalhe: "", agente: "agente", noServidor: false, cerebro: "", repouso: "", programa: "", modelo: "local", modelos: []})
    property var servidor: ({estado: "desconectado", detalhe: "", nome: "", chats: []})
    property string erroServidor: ""
    property var tarefas: ({tarefas: [], trabalhando: 0, destinos: []})
    property var voz: ({ligada: false, conversando: false, fase: "dormindo", nome: "", microfone: "", erro: "", baixando: null, instalada: false, tamanho: 0, faltam: []})
    property var claude: ({instalado: true, logado: null, ocupado: false, limites: [], erro: "", pasta: "", conversa: ""})
    property var recentes: []                       // conversas do Claude para continuar (null = carregando)
    property bool escolhendo: false
    property int chatAtual: 0                  // 0 = lista de chats
    property var pedidos: []
    property var aviso: null                   // {origem, titulo, texto, aba, chatId}
    property var novas: ({agente: 0, servidor: 0})
    property real agora: Date.now() / 1000
    readonly property int totalNovas: novas.agente + novas.servidor
    readonly property bool comClaude: estado.modelo === "claude"
    readonly property bool pensando: estado.estado === "pensando" || (comClaude && claude.ocupado)
    readonly property bool conversando: voz.conversando      // pode conversar e pensar ao mesmo tempo
    readonly property string modo: pedidos.length > 0 ? "pedido" : aberta ? "aberta" : aviso ? "aviso" : "compacta"
    readonly property var chat: (servidor.chats || []).find(c => c.id === chatAtual) || null

    // ---------- um app por cima do painel: a janela é a dele (app_janela.py), encaixada na moldura que a ilha desenha ----------
    property var app: ({app: "", nome: "", largo: false})      // app "" = o painel à vista. Fechar a ilha não esquece o app: ela reabre nele
    property bool appPronto: false             // a janela dele já está no lugar
    property int appPid: 0
    property string appErro: ""
    property bool appAtivar: false             // a próxima vez que ele aparecer, o teclado vai para ele
    property bool teveFoco: false              // a ilha ou o app já foram a janela em uso desde que abriram
    readonly property bool comApp: aberta && app.app !== ""
    readonly property rect moldura: Qt.rect(area.x + painel.x + 8, area.y + painel.y + 46, painel.width - 16, painel.height - 56)
    readonly property bool appVisivel: comApp && pedidos.length === 0 && !appErro && forma.height === forma.alvoAltura && forma.width === forma.alvoLargura
    readonly property var encaixe: ({app: app.app, visivel: appVisivel, x: moldura.x, y: moldura.y, largura: moldura.width, altura: moldura.height})
    property string encaixeMandado: ""
    onEncaixeChanged: Qt.callLater(encaixar)
    onComAppChanged: { ponte.enviar("ILHA_APP", {largura: comApp ? painel.width + 56 : 0}); Qt.callLater(recortar) }
    onAppProntoChanged: Qt.callLater(recortar)
    onAppVisivelChanged: Qt.callLater(recortar)
    function encaixar() {
        var e = encaixe, novo = JSON.stringify(e)
        if (!e.app || novo === encaixeMandado && !(appAtivar && appVisivel)) return
        encaixeMandado = novo
        ponte.enviar("APP_ENCAIXE", Object.assign({ativar: appVisivel && (appAtivar || active)}, e))
        if (appVisivel) appAtivar = false
    }
    function mostrarApp(d) {
        if (app.app !== d.app) { appPronto = false; appPid = 0 }
        appErro = ""; aviso = null; appAtivar = true; encaixeMandado = ""
        app = d
        if (!aberta) abrir()
        Qt.callLater(encaixar)
    }
    function voltar() {                        // o app se esconde como está, e volta assim
        if (!app.app) return
        if (aberta && !appErro) ponte.enviar("APP_ENCAIXE", Object.assign({}, encaixe, {visivel: false}))
        app = {app: "", nome: "", largo: false}
        appErro = ""; encaixeMandado = ""
        if (aberta) { ponte.aceitarTeclado(true); entrarNaAba() }
    }
    function soltar() {                        // o app vai para uma janela dele, e a ilha sai da frente
        ponte.enviar("APP_SOLTAR", {app: app.app})
        app = {app: "", nome: "", largo: false}
        appErro = ""; encaixeMandado = ""
        fechar()
    }
    function alargar() {
        ponte.enviar("APP_LARGO", {app: app.app, sim: !app.largo})
        appAtivar = true
        app = Object.assign({}, app, {largo: !app.largo})
    }
    Timer {                                    // clicar fora fecha, mas ir da ilha para o app não é sair
        property int fora: 0
        running: raiz.comApp
        repeat: true
        interval: 250
        onRunningChanged: { fora = 0; raiz.teveFoco = false }
        onTriggered: {
            if (ponte.naFrente(raiz.appPid)) { raiz.teveFoco = true; fora = 0 }
            else if (raiz.teveFoco && !raiz.fixada && raiz.pedidos.length === 0 && ++fora >= 2) raiz.fechar()
        }
    }

    // ---------- o conjunto aberto: o painel no alto, o calendário embaixo (quem desenha é overlay_relogio.py) e os apps ao lado dele ----------
    property var layout: ({posicao: "esquerda", largura: 0, altura: 0, faixa: 132, apps: []})     // o último que o agente mandou. altura 0 = sem calendário
    property rect area: Qt.rect(0, 0, 1360, 768)                                     // a tela sem a barra de tarefas
    readonly property int margem: 14                                                 // o FORA do relógio
    readonly property real lado: layout.posicao === "centro" ? 0.5 : layout.posicao === "direita" ? 1 : 0
    readonly property bool comCalendario: layout.altura > 0
    readonly property int alturaApps: comApp ? (layout.faixa || 132) : comCalendario ? layout.altura : Math.max(180, Math.min(354, area.height - margem - 14 - 276))
    function encostar(largura) { return margem + Math.floor((area.width - 2 * margem - largura) * lado) }
    readonly property rect painel: {
        var l = Math.min(comApp && app.largo ? 820 : 490, area.width - 2 * margem - (comApp ? 42 : 0))
        var livre = area.height - margem - alturaApps - 8 - 6
        return Qt.rect(encostar(l), 6, l, Math.max(276, comCalendario || comApp ? livre : Math.min(520, livre)))
    }
    readonly property rect coluna: {
        if (!comCalendario) return Qt.rect(painel.x + Math.floor((painel.width - 182) * lado), painel.y + painel.height + 8, 182, alturaApps)
        var x = layout.posicao === "direita" ? painel.x : encostar(layout.largura) + layout.largura + 8
        return Qt.rect(x, area.height - margem - alturaApps, 182, alturaApps)
    }
    readonly property rect abaVoltar: {        // do lado de fora do app
        var a = Math.min(200, painel.height - 80), y = painel.y + Math.floor((painel.height - a) / 2)
        return Qt.rect(layout.posicao === "direita" ? painel.x - 40 : painel.x + painel.width + 4, y, 36, a)
    }
    readonly property int esquerdaDoConjunto: Math.min(painel.x, coluna.x, comApp ? abaVoltar.x : painel.x)
    readonly property int direitaDoConjunto: Math.max(painel.x + painel.width, coluna.x + coluna.width, comApp ? abaVoltar.x + abaVoltar.width : 0)
    // a mídia sendo criada (MidiaPlayer.qml): ao lado do conjunto, na metade de baixo, abaixo do Escritório. Só com algo para mostrar
    property var midia: ({visivel: false})
    readonly property bool comMidia: aberta && !!midia.visivel
    readonly property rect areaMidia: {
        var direita = direitaDoConjunto + 8, esquerda = esquerdaDoConjunto - 8
        var livre = layout.posicao === "direita" ? esquerda - margem : area.width - margem - direita
        var l = Math.max(240, Math.min(482, livre)), y = Math.floor(area.height / 2) + 6
        return Qt.rect(layout.posicao === "direita" ? Math.max(0, esquerda - l) : Math.min(direita, area.width - l), y, l, area.height - margem - y)
    }
    readonly property rect conjunto: {
        var x = Math.min(esquerdaDoConjunto, comMidia ? areaMidia.x : esquerdaDoConjunto)
        return Qt.rect(x, 0, Math.max(direitaDoConjunto, comMidia ? areaMidia.x + areaMidia.width : 0) - x,
                       Math.max(coluna.y + coluna.height, comMidia ? areaMidia.y + areaMidia.height : 0))
    }

    function corDe(origem) { return origem === "claude" ? "#e0956a" : origem === "servidor" ? "#4cc38a" : "#5aa9ff" }
    function hora(iso) {
        var d = new Date(iso)
        if (!iso || isNaN(d)) return ""
        return d.toDateString() === new Date().toDateString() ? Qt.formatTime(d, "HH:mm") : Qt.formatDateTime(d, "dd/MM HH:mm")
    }
    function nomeDoChat(c) {
        if (!c) return ""
        if (c.nome) return c.nome
        var outros = c.membros.filter(m => m.toLowerCase() !== (servidor.nome || "").toLowerCase())
        return outros.join(", ") || "Só você"
    }

    // ---------- janela ----------
    property real desvio: 0
    function posicionar() {
        area = ponte.areaLivre()
        if (aberta) {
            x = area.x + conjunto.x
            y = area.y
            return
        }
        var livre = (Screen.width - forma.alvoLargura) / 2
        var d = Math.max(-livre, Math.min(livre, desvio))
        x = Math.round(Screen.virtualX + (Screen.width - width) / 2 + d)
        y = Screen.virtualY
    }
    function preparar() { desvio = ponte.lerDesvio(); posicionar(); visible = true; ponte.aceitarTeclado(false); recortar() }
    Screen.onWidthChanged: posicionar()
    Screen.onHeightChanged: posicionar()
    onConjuntoChanged: if (aberta) { posicionar(); Qt.callLater(recortar) }
    onAbertaChanged: {                       // depois: a largura da janela e a da forma ainda são as de antes
        Qt.callLater(posicionar)
        Qt.callLater(recortar)
        ponte.enviar("ILHA_ABERTA", {aberta: aberta})
    }

    // A máscara cobre o tamanho atual e o de destino enquanto anima, e só o de destino depois.
    function recortar() {
        var l = animando.running ? Math.max(forma.width, forma.alvoLargura) : forma.alvoLargura
        var a = animando.running ? Math.max(forma.height, forma.alvoAltura) : forma.alvoAltura
        if (!aberta) return ponte.recortar([[Math.floor((width - l) / 2) - 1, 0, Math.ceil(l) + 2, Math.ceil(a) + 1]])
        var px = Math.floor(forma.canto(l)), quadro = [[px, painel.y, Math.ceil(l), Math.ceil(a)]]
        if (appVisivel && appPronto) {         // um buraco onde está a janela do app, 1 px menor que ela para não sobrar fresta
            var bx = moldura.x - area.x - conjunto.x + 1, by = moldura.y - area.y + 1, bl = moldura.width - 2, ba = moldura.height - 2
            quadro = [[px, painel.y, painel.width, by - painel.y], [px, by, bx - px, ba], [bx + bl, by, px + painel.width - bx - bl, ba],
                      [px, by + ba, painel.width, painel.y + painel.height - by - ba]]
        }
        ponte.recortar([...quadro,
                        ...(comApp ? [[abaVoltar.x - conjunto.x, abaVoltar.y, abaVoltar.width, abaVoltar.height]] : []),
                        [coluna.x - conjunto.x, coluna.y, coluna.width, coluna.height],
                        ...(comMidia ? [[areaMidia.x - conjunto.x, areaMidia.y, areaMidia.width, areaMidia.height]] : [])])
    }

    function abrir(qual) {
        if (qual) { voltar(); aba = qual }
        aviso = null
        aberta = true
        ponte.aceitarTeclado(true)
        if (app.app) appAtivar = true
        else entrarNaAba()
    }
    function entrarNaAba() {
        zerarNovas()
        if (aba === "agente") ponte.enviar("CONVERSA_VER", {})
        if (aba === "tarefas") ponte.enviar("TAREFAS_VER", {})
        Qt.callLater(focarCampo)
    }
    function fechar() { if (aberta) { aberta = false; fixada = false; ponte.aceitarTeclado(false) } }
    function focarCampo() {
        if (comApp) return
        if (aba === "agente") campoAgente.focar()
        else if (aba === "servidor" && chatAtual) campoChat.focar()
    }
    function zerarNovas() { var n = Object.assign({}, novas); if (aba in n) n[aba] = 0; novas = n }
    function contar(qual) { var n = Object.assign({}, novas); n[qual]++; novas = n }
    onAbaChanged: if (aberta && !comApp) entrarNaAba()
    onActiveChanged: if (!active && aberta && !comApp && !fixada && pedidos.length === 0) fechar()

    function avisar(a) {
        var vendo = aberta && !comApp && aba === a.aba && (a.aba !== "servidor" || chatAtual === a.chatId)
        if (vendo) return
        contar(a.aba)
        if (!aberta) { aviso = a; somir.restart() }
    }
    Timer { id: somir; interval: 8000; onTriggered: if (areaForma.containsMouse) restart(); else raiz.aviso = null }
    Timer { running: raiz.pedidos.length > 0; interval: 250; repeat: true; triggeredOnStart: true; onTriggered: raiz.agora = Date.now() / 1000 }

    function responder(dados) {
        if (!pedidos.length) return
        var id = pedidos[0].id
        ponte.enviar("RESPONDER", Object.assign({id: id}, dados))
        pedidos = pedidos.filter(p => p.id !== id)
    }

    // ---------- o que chega do agente ----------
    ListModel { id: falas }
    ListModel { id: mensagens }
    function acrescentar(modelo, autor, texto, meu, tipo, cartao) {      // cartao: o que ficou pronto (CartaoResultado.qml), guardado como texto
        modelo.append({autor: autor, texto: texto, meu: meu, tipo: tipo || "fala", cartao: cartao ? JSON.stringify(cartao) : "", aberto: false})
        if (modelo.count > 200) modelo.remove(0)
    }
    function mostrarFala(f, antiga) {
        if (f.local) {
            var c = f.cartao && Object.keys(f.cartao).length ? f.cartao : null, texto = f.texto || ""
            acrescentar(falas, f.quem === "usuario" ? "Você" : f.autor, texto, f.quem === "usuario", "fala", c)
            if (f.quem === "agente" && !antiga)
                avisar({origem: f.autor === "Claude" ? "claude" : "agente", titulo: !texto && c && c.titulo ? c.titulo : f.autor,
                        texto: texto || (c && c.linha) || "", aba: "agente", chatId: 0})
        } else if (f.autor.toLowerCase() !== (servidor.nome || "").toLowerCase())
            acrescentar(falas, "", f.autor + " no chat " + f.chatId + ": " + f.texto.replace(/\s+/g, " "), false, "ferramenta")
    }
    function abrirChat(id) {
        erroServidor = ""
        chatAtual = id
        mensagens.clear()
        conversaChat.noFim = true
        ponte.enviar("CHAT_ABRIR", {chatId: id})
        Qt.callLater(focarCampo)
    }
    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "ESTADO") raiz.estado = d
            else if (acao === "LAYOUT") raiz.layout = d
            else if (acao === "MIDIA") raiz.midia = d
            else if (acao === "VOZ") raiz.voz = d
            else if (acao === "TAREFAS") raiz.tarefas = d
            else if (acao === "CLAUDE") raiz.claude = d
            else if (acao === "CLAUDE_RECENTES") raiz.recentes = d.lista
            else if (acao === "HISTORICO") { falas.clear(); d.falas.forEach(f => raiz.mostrarFala(f, true)) }
            else if (acao === "FALA") raiz.mostrarFala(d, false)
            else if (acao === "FERRAMENTA")
                raiz.acrescentar(falas, "", d.nome + ": " + d.resultado.replace(/\s+/g, " "), false, "ferramenta")
            else if (acao === "PEDIDO") raiz.pedidos = raiz.pedidos.concat([d])
            else if (acao === "PEDIDO_VEZ") raiz.pedidos = raiz.pedidos.map(p => p.id === d.id ? d : p)      // o prazo dele conta de agora
            else if (acao === "PEDIDO_FECHADO") {
                if (raiz.pedidos.some(p => p.id === d.id)) raiz.pedidos = raiz.pedidos.filter(p => p.id !== d.id)
            }
            else if (acao === "ABRIR") raiz.abrir(raiz.abas.some(a => a[0] === d.aba) ? d.aba : "")      // sem aba: na que estava
            else if (acao === "APP_DENTRO") raiz.mostrarApp(d)
            else if (acao === "APP_PRONTO") { if (d.app === raiz.app.app) { raiz.appPid = d.pid; raiz.appPronto = true } }
            else if (acao === "APP_ESCONDEU") { if (d.app === raiz.app.app) raiz.voltar() }
            else if (acao === "APP_SAIU") {
                if (d.app !== raiz.app.app) return
                if (raiz.comApp && !raiz.appPronto) raiz.appErro = raiz.app.nome + " não abriu. O motivo está no registro do agente."
                else raiz.voltar()
                raiz.appPronto = false
            }
            else if (acao === "AVISO") {
                if (d.origem === "claude") raiz.acrescentar(falas, d.titulo, d.texto, false)
                raiz.avisar({origem: d.origem, titulo: d.titulo, texto: d.texto, chatId: 0, aba: "agente"})
            }
            else if (acao === "SERVIDOR") {
                var voltou = d.estado === "conectado" && raiz.servidor.estado !== "conectado"
                raiz.servidor = d
                if (d.estado === "conectado") raiz.erroServidor = ""
                if (d.estado === "desconectado") raiz.chatAtual = 0
                if (voltou && raiz.chatAtual) raiz.abrirChat(raiz.chatAtual)
            }
            else if (acao === "SERVIDOR_ERRO") raiz.erroServidor = d.texto
            else if (acao === "SERVIDOR_CHAT_CRIADO") raiz.abrirChat(d.chatId)
            else if (acao === "SERVIDOR_HISTORICO" && d.chatId === raiz.chatAtual) {
                mensagens.clear()
                d.mensagens.forEach(m => raiz.acrescentar(mensagens, m.autor, m.texto, m.meu))
            }
            else if (acao === "SERVIDOR_MENSAGEM") {
                if (d.chatId === raiz.chatAtual) raiz.acrescentar(mensagens, d.autor, d.texto, d.meu)
                if (!d.meu) raiz.avisar({origem: "servidor", titulo: d.autor, texto: d.texto, aba: "servidor", chatId: d.chatId})
            }
        }
    }

    // ---------- a forma ----------
    Rectangle {
        id: forma
        objectName: "forma"
        readonly property real alvoLargura: raiz.modo === "compacta" ? Math.max(132, linhaCompacta.implicitWidth + 32) + (areaForma.containsMouse ? 12 : 0)
            : raiz.modo === "aviso" ? Math.min(400, raiz.width) : raiz.aberta ? raiz.painel.width : Math.min(480, raiz.width)
        readonly property real alvoAltura: raiz.modo === "compacta" ? (areaForma.containsMouse ? 34 : 28)
            : raiz.modo === "aviso" ? colunaAviso.implicitHeight + 26
            : raiz.modo === "pedido" ? Math.min(cartao.implicitHeight + 30, raiz.aberta ? raiz.painel.height : raiz.height)
            : raiz.painel.height
        readonly property bool baixa: raiz.aberta && alvoAltura < 360       // pouco espaço em cima do calendário
        function canto(largura) { return raiz.aberta ? raiz.painel.x - raiz.conjunto.x + (raiz.painel.width - largura) * raiz.lado : (raiz.width - largura) / 2 }
        x: canto(width)
        y: raiz.aberta ? raiz.painel.y : 0
        width: alvoLargura
        height: alvoAltura
        color: "#0b0c0f"
        bottomLeftRadius: raiz.modo === "compacta" ? 14 : 22
        bottomRightRadius: bottomLeftRadius
        topLeftRadius: raiz.aberta ? bottomLeftRadius : 0        // solto do alto da tela
        topRightRadius: topLeftRadius
        clip: true
        onAlvoLarguraChanged: Qt.callLater(raiz.recortar)
        onAlvoAlturaChanged: Qt.callLater(raiz.recortar)
        Behavior on width { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }
        Behavior on height { NumberAnimation { id: animando; duration: 240; easing.type: Easing.OutCubic; onRunningChanged: raiz.recortar() } }

        MouseArea {
            id: areaForma
            property real inicio: 0
            property bool arrastou: false
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: raiz.modo === "compacta" || raiz.modo === "aviso" ? Qt.PointingHandCursor : Qt.ArrowCursor
            onPressed: (m) => { inicio = m.x; arrastou = false }
            onPositionChanged: (m) => {
                if (!pressed || raiz.modo !== "compacta" || (!arrastou && Math.abs(m.x - inicio) < 6)) return
                arrastou = true
                raiz.desvio += m.x - inicio
                raiz.posicionar()
            }
            onReleased: if (arrastou) ponte.guardarDesvio(raiz.desvio)
            onClicked: {
                if (arrastou) return
                if (raiz.modo === "aviso") {
                    var a = raiz.aviso
                    if (a.chatId) raiz.abrirChat(a.chatId)
                    raiz.abrir(a.aba)
                } else if (raiz.modo === "compacta") raiz.abrir()
            }
        }

        // compacta
        Row {
            id: linhaCompacta
            visible: raiz.modo === "compacta"
            anchors.centerIn: parent
            spacing: 8
            Rectangle {
                id: luz
                visible: !raiz.conversando || raiz.pensando
                width: 8; height: 8; radius: 4
                anchors.verticalCenter: parent.verticalCenter
                color: raiz.pensando ? "#5aa9ff" : raiz.estado.estado === "conectando" ? "#e5a93b"
                     : raiz.estado.noServidor ? "#4cc38a" : "#8a90a0"
                SequentialAnimation on opacity {
                    running: raiz.pensando && raiz.modo === "compacta"
                    loops: Animation.Infinite
                    onStopped: luz.opacity = 1
                    NumberAnimation { to: 0.25; duration: 500 }
                    NumberAnimation { to: 1; duration: 500 }
                }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                visible: !raiz.conversando || raiz.pensando
                text: raiz.pensando ? (raiz.estado.repouso === "acordando" ? "Acordando" : "Pensando") : raiz.totalNovas > 0
                      ? raiz.totalNovas + (raiz.totalNovas === 1 ? " nova" : " novas") : raiz.estado.agente
                textFormat: Text.PlainText
                color: "#d8dbe2"
                font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
            }
            Ondas { visible: raiz.conversando; fase: raiz.voz.fase; anchors.verticalCenter: parent.verticalCenter }
            Text {
                objectName: "rotuloConversa"
                visible: raiz.conversando
                anchors.verticalCenter: parent.verticalCenter
                text: "Conversando"
                color: "#c9b6ff"
                font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
            }
            Rectangle {
                visible: raiz.tarefas.trabalhando > 0
                width: 8; height: 8; radius: 4; color: "#e5a93b"
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                visible: raiz.tarefas.trabalhando > 0
                anchors.verticalCenter: parent.verticalCenter
                text: raiz.tarefas.trabalhando > 1 ? "Trabalhando em " + raiz.tarefas.trabalhando : "Trabalhando"
                color: "#f0cd8a"
                font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
            }
        }

        // aviso (resultado chegou com a ilha fechada)
        Column {
            id: colunaAviso
            visible: raiz.modo === "aviso"
            x: 18; y: 12
            width: forma.alvoLargura - 36
            spacing: 4
            Row {
                spacing: 8
                Rectangle {
                    width: 8; height: 8; radius: 4
                    anchors.verticalCenter: parent.verticalCenter
                    color: raiz.corDe(raiz.aviso ? raiz.aviso.origem : "")
                }
                Text {
                    objectName: "tituloDoAviso"
                    width: Math.min(implicitWidth, colunaAviso.width - 16)
                    elide: Text.ElideRight
                    text: raiz.aviso ? raiz.aviso.titulo : ""
                    textFormat: Text.PlainText
                    color: "#a3a9b8"
                    font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                }
            }
            Text {
                objectName: "textoDoAviso"
                visible: text !== ""
                width: parent.width
                text: raiz.aviso ? raiz.aviso.texto : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 4
                elide: Text.ElideRight
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 14 }
            }
        }

        // pedido
        Rolagem {
            objectName: "rolagemPedido"
            visible: raiz.modo === "pedido"
            x: 18; y: 14
            width: forma.alvoLargura - 24
            height: forma.alvoAltura - 28
            contentHeight: cartao.implicitHeight
            readonly property var naVez: cartao.pergunta || cartao.pedido
            onNaVezChanged: contentY = 0
            CartaoPedido {
                id: cartao
                objectName: "cartao"
                width: forma.alvoLargura - 36
                // no lugar do painel, o texto encolhe para os botões ficarem à vista
                alturaTexto: raiz.aberta ? Math.max(40, Math.min(190, raiz.painel.height - 230)) : 190
                pedido: raiz.pedidos.length ? raiz.pedidos[0] : null
                total: raiz.pedidos.length
                agora: raiz.agora
                onResponder: (d) => raiz.responder(d)
            }
        }

        // um app por cima do painel: o alto é da ilha, o resto é a janela dele
        FocusScope {
            objectName: "cabecalhoDoApp"
            visible: raiz.modo === "aberta" && raiz.comApp
            x: 16; y: 10
            width: forma.alvoLargura - 32; height: forma.alvoAltura - 26
            Keys.onEscapePressed: raiz.fechar()
            Text {
                anchors { left: parent.left; right: botoesDoApp.left; rightMargin: 8 }
                height: 30; verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight; textFormat: Text.PlainText
                text: raiz.app.nome
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
            }
            Row {
                id: botoesDoApp
                anchors.right: parent.right
                Botao { objectName: "alargarApp"; height: 30; tipo: "discreto"; texto: raiz.app.largo ? "Estreitar" : "Alargar"; onAcionado: raiz.alargar() }
                Botao { objectName: "soltarApp"; height: 30; tipo: "discreto"; texto: "Abrir em janela"; onAcionado: raiz.soltar() }
                Botao { height: 30; tipo: raiz.fixada ? "normal" : "discreto"; texto: raiz.fixada ? "Fixada" : "Fixar"; onAcionado: raiz.fixada = !raiz.fixada }
            }
            Text {
                objectName: "esperaDoApp"
                visible: raiz.appErro !== "" || !raiz.appPronto
                anchors.centerIn: parent
                width: parent.width - 40
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: raiz.appErro || "Abrindo " + raiz.app.nome + "…"
                color: raiz.appErro ? "#f08a92" : "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
            }
        }

        // aberta
        FocusScope {
            visible: raiz.modo === "aberta" && !raiz.comApp
            focus: true
            x: 16; y: 10
            width: forma.alvoLargura - 32
            height: forma.alvoAltura - 26
            Keys.onEscapePressed: raiz.fechar()

            Row {
                spacing: 4
                Repeater {
                    model: raiz.abas
                    delegate: Rectangle {
                        id: abaItem
                        required property var modelData
                        readonly property bool atual: raiz.aba === modelData[0]
                        width: rotuloAba.implicitWidth + 22; height: 30; radius: 9
                        color: atual ? "#252932" : areaAba.containsMouse ? "#1c1f26" : "transparent"
                        Accessible.role: Accessible.PageTab
                        Accessible.name: modelData[1]
                        Text {
                            id: rotuloAba
                            anchors.centerIn: parent
                            text: abaItem.modelData[1] + (raiz.novas[abaItem.modelData[0]] ? "  " + raiz.novas[abaItem.modelData[0]] : "")
                            color: abaItem.atual ? "#e8ebf0" : "#a3a9b8"
                            font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
                        }
                        MouseArea {
                            id: areaAba
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: raiz.aba = abaItem.modelData[0]
                        }
                    }
                }
            }
            Row {
                anchors.right: parent.right
                Botao { height: 30; tipo: raiz.fixada ? "normal" : "discreto"; texto: raiz.fixada ? "Fixada" : "Fixar"; onAcionado: raiz.fixada = !raiz.fixada }
                Botao { height: 30; tipo: "discreto"; texto: "Painel"; onAcionado: { ponte.enviar("ABRIR_HUD", {}); raiz.fechar() } }
            }

            // --- Conversa ---
            Item {
                visible: raiz.aba === "agente"
                anchors { fill: parent; topMargin: 42 }
                MouseArea {        // clicar fora fecha a lista de modelos
                    anchors.fill: parent
                    z: 50
                    visible: seletorModelo.aberto
                    onClicked: seletorModelo.aberto = false
                }
                Seletor {
                    id: seletorModelo
                    objectName: "seletorModelo"
                    alturaMaxima: forma.alvoAltura - 110
                    opcoes: raiz.estado.modelos
                    atual: raiz.estado.modelo
                    onEscolher: (id) => { ponte.enviar("CONVERSA_MODELO", {modelo: id}); campoAgente.focar() }
                }
                Botao {
                    visible: raiz.voz.ligada
                    anchors.right: parent.right
                    height: 34
                    texto: raiz.conversando ? "Encerrar conversa" : "Conversar por voz"
                    onAcionado: ponte.enviar(raiz.conversando ? "CONVERSA_ENCERRAR" : "CONVERSA_INICIAR", {})
                }
                Item {
                    id: linhaEstado
                    y: 40
                    width: parent.width; height: 28
                    Text {
                        anchors { left: parent.left; right: botoesClaude.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        text: {
                            var e = raiz.estado, c = raiz.claude
                            if (raiz.comClaude && c.erro) return c.erro
                            if (raiz.conversando || raiz.pensando)
                                return [raiz.conversando ? "Conversando: " + raiz.voz.fase : "",
                                        raiz.comClaude && c.ocupado ? "O Claude está trabalhando…"
                                        : e.repouso === "acordando" && e.modelo === "local" ? "Acordando o modelo…"
                                        : raiz.pensando ? "Pensando…" : ""].filter(t => t).join("  ·  ")
                            if (raiz.comClaude)
                                return !c.instalado ? "O Claude Code não está instalado neste PC."
                                     : c.logado === false ? "Entre na sua conta para conversar com o Claude."
                                     : c.logado == null ? "Conferindo a sua conta…"
                                     : c.conversa ? "Continuando: " + c.conversa
                                     : "Trabalha em " + c.pasta.split(/[\\/]/).pop()
                            if (e.modelo === "groq") return "Responde pela nuvem, sem acordar o modelo local."
                            return e.repouso === "dormindo" ? "Em stand-by. Acorda quando você chamar ou escrever."
                                 : e.repouso === "pausado" ? e.programa + " está usando a placa de vídeo. A Groq responde por enquanto."
                                 : e.repouso === "acordando" ? "Acordando o modelo…" : e.repouso === "acordado" ? "Acordado." : e.cerebro
                        }
                        color: raiz.comClaude && raiz.claude.erro ? "#f08a92" : "#8a90a0"
                        font { family: "Segoe UI"; pixelSize: 12 }
                    }
                    Row {
                        id: botoesClaude
                        visible: raiz.comClaude
                        width: visible ? implicitWidth : 0
                        anchors.right: parent.right
                        Botao { height: 28; visible: raiz.claude.logado === false; tipo: "principal"; destaque: "#e0956a"; texto: "Entrar"; onAcionado: ponte.enviar("CLAUDE_ENTRAR", {}) }
                        Botao { height: 28; visible: raiz.claude.ocupado; texto: "Parar"; onAcionado: ponte.enviar("CLAUDE_PARAR", {}) }
                        Botao {
                            objectName: "continuarClaude"
                            height: 28; tipo: "discreto"
                            visible: raiz.claude.instalado && raiz.claude.logado === true && !raiz.claude.ocupado
                            texto: raiz.escolhendo ? "Fechar lista" : "Continuar conversa…"
                            onAcionado: { raiz.escolhendo = !raiz.escolhendo; if (raiz.escolhendo) { raiz.recentes = null; ponte.enviar("CLAUDE_RECENTES", {}) } }
                        }
                        Botao {
                            height: 28; tipo: "discreto"
                            visible: raiz.claude.instalado && raiz.claude.logado === true && !raiz.claude.ocupado
                            texto: raiz.claude.avisos ? "Desligar avisos" : "Ligar avisos"
                            Accessible.name: texto + " de outras sessões"
                            onAcionado: ponte.enviar("CLAUDE_AVISOS", {ligar: !raiz.claude.avisos})
                        }
                    }
                }
                Item {
                    id: linhaAudio
                    anchors { top: linhaEstado.bottom; topMargin: 4 }
                    width: parent.width; height: 28
                    Chave {
                        objectName: "chaveAudio"
                        anchors { left: parent.left; right: botoesConversa.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                        rotulo: raiz.voz.falando ? "Responder em áudio" : "Responder em áudio o que eu escrevo"      // com "Parar de falar" ao lado, o inteiro não cabe
                        ligada: !!raiz.voz.lerEscritas
                        ativa: raiz.voz.instalada && raiz.voz.faltam.length === 0
                        onMudar: (sim) => ponte.enviar("VOZ_LER_ESCRITAS", {ligar: sim})
                    }
                    Row {
                        id: botoesConversa
                        anchors.right: parent.right
                        Botao { height: 28; visible: !!raiz.voz.falando; texto: "Parar de falar"; onAcionado: ponte.enviar("VOZ_CALAR", {}) }
                        Botao { height: 28; visible: falas.count > 0; tipo: "discreto"; texto: "Nova conversa"; onAcionado: ponte.enviar("CONVERSA_NOVA", {}) }
                    }
                }
                Column {
                    id: topoClaude
                    visible: raiz.comClaude && raiz.claude.limites.length > 0
                    height: visible ? implicitHeight : 0
                    anchors { top: linhaAudio.bottom; topMargin: visible ? 6 : 0 }
                    width: parent.width
                    spacing: 4
                    Repeater {
                        // com pouca altura, só o limite mais perto do fim: a conversa precisa do lugar
                        model: forma.baixa ? raiz.claude.limites.slice().sort((a, b) => b.porcento - a.porcento).slice(0, 1) : raiz.claude.limites
                        delegate: Item {
                            id: linhaLimite
                            required property var modelData
                            width: topoClaude.width; height: 18
                            Accessible.role: Accessible.ProgressBar
                            Accessible.name: modelData.rotulo + ": " + Math.round(modelData.porcento) + "% usado"
                            Text {
                                id: rotuloLimite
                                width: 120; elide: Text.ElideRight; textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                text: linhaLimite.modelData.rotulo
                                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                            }
                            Rectangle {
                                anchors { left: rotuloLimite.right; right: valorLimite.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                                height: 6; radius: 3; color: "#252932"
                                Rectangle {
                                    height: 6; radius: 3
                                    width: parent.width * Math.min(1, linhaLimite.modelData.porcento / 100)
                                    color: linhaLimite.modelData.nivel === "critical" ? "#f08a92" : linhaLimite.modelData.nivel === "warning" ? "#e5a93b" : "#e0956a"
                                }
                            }
                            Text {
                                id: valorLimite
                                width: 168; horizontalAlignment: Text.AlignRight
                                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                                text: Math.round(linhaLimite.modelData.porcento) + "% usado" + (raiz.hora(linhaLimite.modelData.volta) ? " · volta " + raiz.hora(linhaLimite.modelData.volta) : "")
                                color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 12 }
                            }
                        }
                    }
                }
                Rectangle {
                    // conversas de código deste PC (app do Claude e terminal) para continuar pela ilha
                    objectName: "listaRecentes"
                    visible: raiz.comClaude && raiz.escolhendo
                    z: 5
                    anchors { top: topoClaude.bottom; topMargin: 8; bottom: campoAgente.top; bottomMargin: 10; left: parent.left; right: parent.right }
                    radius: 12; color: "#14161b"; border { width: 1; color: "#2a2e38" }
                    Text {
                        id: dicaRecentes
                        x: 14; y: 10; width: parent.width - 28
                        wrapMode: Text.Wrap
                        text: raiz.recentes === null ? "Procurando as conversas…"
                            : raiz.recentes.length === 0 ? "Nenhuma conversa de código neste PC."
                            : "Escolha uma para continuar aqui. A ilha continua uma cópia: o que você fizer aqui não aparece na conversa original."
                        color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                    ListView {
                        anchors { top: dicaRecentes.bottom; topMargin: 8; bottom: parent.bottom; bottomMargin: 8; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
                        clip: true
                        spacing: 4
                        model: raiz.recentes || []
                        delegate: Rectangle {
                            id: recente
                            required property var modelData
                            width: ListView.view.width; height: 46; radius: 8
                            color: areaRecente.containsMouse ? "#1f232b" : "transparent"
                            Accessible.role: Accessible.Button
                            Accessible.name: "Continuar " + modelData.titulo
                            Text {
                                x: 10; y: 6; width: parent.width - 20
                                elide: Text.ElideRight; textFormat: Text.PlainText
                                text: recente.modelData.titulo
                                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13 }
                            }
                            Text {
                                x: 10; y: 25; width: parent.width - 20
                                elide: Text.ElideMiddle; textFormat: Text.PlainText
                                text: (recente.modelData.app ? "App do Claude" : "Terminal") + " · " + recente.modelData.pasta.split(/[\\/]/).pop()
                                      + " · " + new Date(recente.modelData.quando).toLocaleString(Qt.locale("pt_BR"), "dd/MM HH:mm")
                                color: "#7d8494"; font { family: "Segoe UI"; pixelSize: 11 }
                            }
                            MouseArea {
                                id: areaRecente
                                anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: { raiz.escolhendo = false; ponte.enviar("CLAUDE_CONTINUAR", {id: recente.modelData.id}) }
                            }
                        }
                    }
                }
                Conversa {
                    id: conversaAgente
                    objectName: "conversaAgente"
                    onAcionado: (acao, dados) => ponte.enviar(acao, dados)
                    anchors { top: topoClaude.bottom; topMargin: 8; bottom: campoAgente.top; bottomMargin: 10; left: parent.left; right: parent.right }
                    model: falas
                    vazio: raiz.comClaude ? "Escreva para o Claude. Ele trabalha na pasta do projeto e pede a sua permissão aqui na ilha."
                         : raiz.estado.modelo === "groq" ? "Escreva para a Groq. O que você disser aqui vai para a nuvem."
                         : "Escreva para o agente. Esta conversa fica neste PC e funciona com o servidor desligado."
                }
                Campo {
                    id: campoAgente
                    enabled: !raiz.comClaude || (raiz.claude.instalado && raiz.claude.logado !== false && !raiz.claude.ocupado)
                    opacity: enabled ? 1 : 0.5
                    anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                    height: implicitHeight
                    dica: raiz.comClaude ? (raiz.claude.ocupado ? "Espere a resposta" : "Mensagem para o Claude")
                        : raiz.estado.modelo === "groq" ? "Mensagem para a Groq" : "Mensagem para o agente"
                    onEnviado: (t) => { conversaAgente.noFim = true; ponte.enviar("MENSAGEM", {texto: t}) }
                }
            }

            // --- Tarefas ---
            AbaTarefas {
                visible: raiz.aba === "tarefas"
                anchors { fill: parent; topMargin: 42 }
                dados: raiz.tarefas
            }

            // --- Servidor ---
            Item {
                visible: raiz.aba === "servidor"
                anchors { fill: parent; topMargin: 42 }

                Column {
                    id: topoServidor
                    visible: !raiz.chatAtual
                    width: parent.width
                    spacing: 8
                    Item {
                        width: parent.width; height: 34
                        Text {
                            anchors { left: parent.left; right: botaoAgente.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                            elide: Text.ElideRight
                            text: raiz.estado.noServidor ? "O agente está no servidor e atende de fora." : "O agente está fora do servidor."
                            color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 }
                        }
                        Botao {
                            id: botaoAgente
                            anchors.right: parent.right
                            texto: raiz.estado.noServidor ? "Desligar agente" : "Ligar agente"
                            ativo: raiz.estado.estado !== "conectando"
                            onAcionado: ponte.enviar(raiz.estado.noServidor ? "AGENTE_DESCONECTAR" : "AGENTE_CONECTAR", {})
                        }
                    }
                    Item {
                        width: parent.width; height: 34
                        Text {
                            anchors { left: parent.left; right: botaoSair.visible ? botaoSair.left : parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                            text: raiz.servidor.estado === "conectado" ? "Você entrou como " + raiz.servidor.nome + "."
                                : raiz.servidor.estado === "conectando" ? "Conectando: " + raiz.servidor.detalhe
                                : "Você está fora do servidor. Entre com o seu nome:"
                            color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 }
                        }
                        Botao {
                            id: botaoSair
                            visible: raiz.servidor.estado !== "desconectado"
                            anchors.right: parent.right
                            texto: raiz.servidor.estado === "conectando" ? "Cancelar" : "Sair"
                            onAcionado: ponte.enviar("SERVIDOR_DESCONECTAR", {})
                        }
                    }
                    Item {
                        id: entrada
                        visible: raiz.servidor.estado === "desconectado"
                        width: parent.width; height: 38
                        function entrar(nome) { if (nome.trim()) ponte.enviar("SERVIDOR_CONECTAR", {nome: nome.trim()}) }
                        Campo {
                            id: campoNome
                            anchors { left: parent.left; right: botaoEntrar.left; rightMargin: 8 }
                            height: 36
                            dica: "Seu nome"
                            texto: raiz.servidor.nome
                            onEnviado: (t) => entrada.entrar(t)
                        }
                        Botao { id: botaoEntrar; anchors.right: parent.right; height: 36; texto: "Entrar"; tipo: "principal"; onAcionado: entrada.entrar(campoNome.texto) }
                    }
                    Text {
                        visible: raiz.erroServidor !== ""
                        width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                        text: raiz.erroServidor
                        color: "#f08a92"; font { family: "Segoe UI"; pixelSize: 13 }
                    }
                }
                ListView {
                    id: listaChats
                    visible: !raiz.chatAtual && raiz.servidor.estado === "conectado"
                    anchors { top: topoServidor.bottom; topMargin: 8; bottom: novaConversa.top; bottomMargin: 10; left: parent.left; right: parent.right }
                    clip: true
                    spacing: 4
                    boundsBehavior: Flickable.StopAtBounds
                    model: raiz.servidor.chats
                    delegate: Rectangle {
                        id: linhaChat
                        required property var modelData
                        width: ListView.view.width; height: 50; radius: 10
                        color: areaChat.containsMouse ? "#252932" : "#14161b"
                        Accessible.role: Accessible.Button
                        Accessible.name: raiz.nomeDoChat(modelData)
                        Column {
                            anchors { left: parent.left; right: parent.right; margins: 12; verticalCenter: parent.verticalCenter }
                            Text {
                                width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                                text: raiz.nomeDoChat(linhaChat.modelData)
                                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                            }
                            Text {
                                width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                                text: linhaChat.modelData.membros.join(", ")
                                color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
                            }
                        }
                        MouseArea {
                            id: areaChat
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: raiz.abrirChat(linhaChat.modelData.id)
                        }
                    }
                    Text {
                        visible: listaChats.count === 0
                        anchors.centerIn: parent
                        text: "Você ainda não tem conversas no servidor."
                        color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
                    }
                }
                Item {
                    id: novaConversa
                    visible: listaChats.visible
                    anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                    height: 36
                    function criar(nomes) { ponte.enviar("CHAT_CRIAR", {membros: nomes.split(",")}); campoMembros.texto = "" }
                    Campo {
                        id: campoMembros
                        anchors { left: parent.left; right: botaoCriar.left; rightMargin: 8 }
                        height: 36
                        dica: "Com quem? Vazio = " + raiz.estado.agente
                        onEnviado: (t) => novaConversa.criar(t)
                    }
                    Botao { id: botaoCriar; anchors.right: parent.right; height: 36; texto: "Nova conversa"; onAcionado: novaConversa.criar(campoMembros.texto) }
                }

                Item {   // um chat aberto
                    visible: raiz.chatAtual > 0
                    anchors.fill: parent
                    Botao { id: botaoVoltar; height: 30; tipo: "discreto"; texto: "‹ Conversas"; onAcionado: raiz.chatAtual = 0 }
                    Text {
                        anchors { left: botaoVoltar.right; leftMargin: 6; right: parent.right; verticalCenter: botaoVoltar.verticalCenter }
                        elide: Text.ElideRight; textFormat: Text.PlainText
                        text: raiz.erroServidor || raiz.nomeDoChat(raiz.chat) + (raiz.servidor.estado === "conectado" ? "" : " (reconectando)")
                        color: raiz.erroServidor ? "#f08a92" : "#e8ebf0"
                        font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                    }
                    Conversa {
                        id: conversaChat
                        anchors { top: botaoVoltar.bottom; topMargin: 8; bottom: campoChat.top; bottomMargin: 10; left: parent.left; right: parent.right }
                        model: mensagens
                        vazio: "Nenhuma mensagem ainda."
                    }
                    Campo {
                        id: campoChat
                        anchors { bottom: parent.bottom; left: parent.left; right: parent.right }
                        height: implicitHeight
                        dica: raiz.chat && raiz.chat.membros.length > 2 ? "Mensagem (use @" + raiz.estado.agente + " para chamar o agente)" : "Mensagem"
                        onEnviado: (t) => { raiz.erroServidor = ""; ponte.enviar("CHAT_ENVIAR", {chatId: raiz.chatAtual, texto: t}) }
                    }
                }
            }

            // --- Voz ---
            Rolagem {
                objectName: "rolagemVoz"
                visible: raiz.aba === "voz"
                anchors { fill: parent; topMargin: 42 }
                contentHeight: abaVoz.implicitHeight
                onContentHeightChanged: if (abaVoz.listaAberta) contentY = contentHeight - height
                AbaVoz {
                    id: abaVoz
                    width: parent.width - 12
                    voz: raiz.voz
                }
            }
        }
    }

    // ---------- a mídia que o Claude está criando ----------
    MidiaPlayer {
        objectName: "midiaPlayer"
        visible: raiz.comMidia
        x: raiz.areaMidia.x - raiz.conjunto.x; y: raiz.areaMidia.y
        width: raiz.areaMidia.width; height: raiz.areaMidia.height
        midia: raiz.midia
        onPedir: (acao) => ponte.enviar("MIDIA_" + acao, {})
        Keys.onEscapePressed: raiz.fechar()
    }

    // ---------- a volta para o painel, ao lado do app ----------
    Rectangle {
        id: voltarAoPainel
        objectName: "voltarAoPainel"
        visible: raiz.comApp
        x: raiz.abaVoltar.x - raiz.conjunto.x; y: raiz.abaVoltar.y
        width: raiz.abaVoltar.width; height: raiz.abaVoltar.height
        radius: 14
        color: areaVoltar.containsMouse ? "#1c1f26" : "#0b0c0f"
        border { width: activeFocus ? 2 : 1; color: activeFocus ? "#d8dbe2" : "#24262b" }
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: "Voltar ao painel" + (raiz.totalNovas ? ", " + raiz.totalNovas + (raiz.totalNovas === 1 ? " nova" : " novas") : "")
        Accessible.onPressAction: raiz.voltar()
        Keys.onSpacePressed: raiz.voltar()
        Keys.onReturnPressed: raiz.voltar()
        Keys.onEscapePressed: raiz.fechar()
        Text {
            anchors.centerIn: parent
            rotation: 90
            text: "Voltar"
            color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
        }
        Rectangle {                            // chegou algo no painel enquanto o app está aberto
            visible: raiz.totalNovas > 0
            anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 14 }
            width: 8; height: 8; radius: 4; color: "#5aa9ff"
        }
        MouseArea { id: areaVoltar; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: raiz.voltar() }
    }

    // ---------- os apps, ao lado do calendário ----------
    Rectangle {
        id: colunaApps
        objectName: "colunaApps"
        visible: raiz.aberta
        x: raiz.coluna.x - raiz.conjunto.x; y: raiz.coluna.y
        width: raiz.coluna.width; height: raiz.coluna.height
        radius: 20
        color: "#0b0c0f"
        border { width: 1; color: "#24262b" }
        Keys.onEscapePressed: raiz.fechar()
        // 3 colunas de 7 quadrados, só o ícone. O nome aparece ao passar o mouse e no foco; as vagas são dos próximos apps, que só
        // precisam entrar em APPS (painel.py). Se um dia passarem de 21, os quadrados encolhem.
        // Com um app por cima do painel, a caixa fica baixa: 4 colunas de 3.
        readonly property int colunas: raiz.comApp ? 4 : 3
        readonly property int linhas: Math.max(raiz.comApp ? 3 : 7, Math.ceil(raiz.layout.apps.length / colunas))
        readonly property int lado: Math.min(44, Math.floor((height - 16 - (linhas - 1) * 4) / linhas), Math.floor((width - 24 - (colunas - 1) * 4) / colunas))
        property Item comNome: null
        Grid {
            id: gradeApps
            objectName: "gradeApps"
            anchors { fill: parent; leftMargin: 12; rightMargin: 12; topMargin: 8; bottomMargin: 8 }
            columns: colunaApps.colunas
            columnSpacing: Math.floor((width - columns * colunaApps.lado) / (columns - 1))
            rowSpacing: Math.floor((height - colunaApps.linhas * colunaApps.lado) / (colunaApps.linhas - 1))
            Repeater {
                model: colunaApps.linhas * colunaApps.colunas
                delegate: Rectangle {
                    id: app
                    required property int index
                    readonly property var dados: raiz.layout.apps[index] || null
                    readonly property bool ligado: !!dados && dados.chave && dados.ligado
                    readonly property bool mostraNome: !!dados && (areaApp.containsMouse || activeFocus)
                    readonly property string nome: !dados ? "" : dados.nome + (!dados.chave ? "" : dados.abre ? (ligado ? "" : ", desligado")
                                                                               : ligado ? ", na tela" : ", desligado")
                    function usar() {
                        if (!dados) return
                        if (dados.chave && !dados.abre) ponte.enviar(dados.id.toUpperCase() + "_LIGAR", {ligar: !dados.ligado})
                        else ponte.enviar("APP_ABRIR", {app: dados.id})
                    }
                    objectName: dados ? "app_" + dados.id : "vaga"
                    width: colunaApps.lado; height: width
                    radius: 12
                    readonly property bool aberto: !!dados && raiz.comApp && raiz.app.app === dados.id
                    color: !dados ? "transparent" : aberto ? "#22344b" : areaApp.containsMouse ? "#252932" : "#171a20"
                    border.width: !dados ? 1 : activeFocus ? 2 : 0
                    border.color: dados ? "#d8dbe2" : "#1c1f26"
                    activeFocusOnTab: !!dados
                    onMostraNomeChanged: if (mostraNome) colunaApps.comNome = app; else if (colunaApps.comNome === app) colunaApps.comNome = null
                    Keys.onSpacePressed: usar()
                    Keys.onReturnPressed: usar()
                    Keys.onEnterPressed: usar()
                    Accessible.ignored: !dados
                    Accessible.role: dados && dados.chave && !dados.abre ? Accessible.CheckBox : Accessible.Button
                    Accessible.name: !dados ? "" : dados.chave && !dados.abre ? dados.nome + " na tela" : "Abrir " + nome
                    Accessible.checked: ligado
                    Text {
                        anchors.centerIn: parent
                        text: app.dados ? app.dados.icone : ""
                        color: app.ligado ? "#4cc38a" : "#5aa9ff"
                        font { family: "Segoe MDL2 Assets"; pixelSize: 20 }
                    }
                    Rectangle {                     // há gente trabalhando no Escritório
                        visible: !!app.dados && !!app.dados.ponto
                        x: parent.width - 12; y: 5
                        width: 7; height: 7; radius: 4; color: "#4cc38a"
                    }
                    MouseArea {
                        id: areaApp
                        anchors.fill: parent
                        enabled: !!app.dados
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: app.usar()
                    }
                }
            }
        }
        Rectangle {                                 // o nome: dentro da coluna, porque a janela só existe até a borda dela
            readonly property Item dono: colunaApps.comNome
            objectName: "nomeDoApp"
            visible: !!dono
            width: Math.min(rotuloApp.implicitWidth + 20, colunaApps.width - 8); height: 26
            radius: 8
            color: "#2a2e37"
            x: !dono ? 0 : Math.max(4, Math.min(colunaApps.width - width - 4, gradeApps.x + dono.x + (dono.width - width) / 2))
            y: !dono ? 0 : dono.index < (colunaApps.linhas - 1) * colunaApps.colunas ? gradeApps.y + dono.y + dono.height + 2 : gradeApps.y + dono.y - height - 2
            Text {
                id: rotuloApp
                anchors.centerIn: parent
                width: Math.min(implicitWidth, parent.width - 12)
                elide: Text.ElideRight
                text: parent.dono ? parent.dono.nome : ""
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
            }
        }
    }
}
