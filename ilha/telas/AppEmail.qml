import QtQuick
import QtQuick.Window

// O app E-mail, numa janela comum do Windows (app_janela.py): contas à esquerda, a lista no meio, o e-mail à direita.
// Dentro da ilha a janela é estreita: aparece um painel por vez, e a coluna das contas vira um menu no alto. Os objetos são os mesmos, só mudam de lugar.
// Quem fala com os serviços é o agente (controller/caixa_email.py). Os textos são sempre simples: nada de HTML nem imagens de fora.
Window {
    id: raiz
    title: "E-mail"
    color: "#0b0c0f"
    width: Math.min(1080, Screen.desktopAvailableWidth - 40)
    height: Math.min(700, Screen.desktopAvailableHeight - 60)
    minimumWidth: encaixada ? 360 : 820
    minimumHeight: encaixada ? 260 : 480
    visible: false

    property bool encaixada: false             // a janela está dentro da ilha (quem encaixa é que liga)
    readonly property bool estreita: width < 640                      // um painel por vez
    readonly property bool compacta: width < 820                      // a coluna das contas não cabe, e vira um menu
    readonly property bool ocupada: escrita.digitado || escrita.ocupado || nova.digitado || nova.ocupado      // fechar agora perderia algo
    readonly property bool noPainel: visao === "limpeza" || tela !== "vazia"
    property bool menuAberto: false
    readonly property int folga: estreita ? 8 : 12
    readonly property int alto: !compacta ? 12 : barra.y + barra.height + folga + (continuar.visible ? continuar.height + folga : 0)

    property var contas: []
    property bool chegou: false                // as contas já vieram do agente
    property var rascunhos: []
    property string visao: "todas"             // "todas", "rascunhos", "limpeza" ou o id de uma conta
    property string pasta: ""                  // a pasta aberta na conta. Vazio = caixa de entrada
    property var pastas: ({})                  // {conta: [{id, papel, nome}]}
    property var numeros: ({})                 // {conta: {pasta: não lidos}}
    property string tela: "vazia"              // vazia, ler, escrever, adicionar, ajustes
    property var listas: ({})                  // {conta: {itens, mais, erro, carregando}}
    property int pedido: 0
    property string busca: ""
    property bool soNaoLidos: false
    property int aberto: 0                     // o número do e-mail aberto
    property var email: null
    readonly property var cores: ["#5aa9ff", "#4cc38a", "#f0c24b", "#e0956a", "#a78bfa", "#f08a92"]
    readonly property var itens: {
        var tudo = []
        for (var c of daVisao()) if (listas[c]) tudo = tudo.concat(listas[c].itens)
        return visao === "todas" ? tudo.sort((a, b) => b.data - a.data) : tudo
    }
    readonly property bool carregando: daVisao().some(c => listas[c] && listas[c].carregando)
    readonly property bool temMais: daVisao().some(c => listas[c] && listas[c].mais)

    function daVisao() { return visao === "todas" ? contas.map(c => c.id) : contas.some(c => c.id === visao) ? [visao] : [] }
    function conta(id) { return contas.find(c => c.id === id) || ({id: "", nome: "", endereco: "", tipo: "", jarvis: false, nuvem: false}) }
    function cor(id) { return cores[Math.max(0, contas.findIndex(c => c.id === id)) % cores.length] }
    function naoLidos(id, p) { return numeros[id] ? numeros[id][p || ""] || 0 : 0 }
    function contar(id, p, n) { var t = Object.assign({}, numeros); t[id] = Object.assign({}, t[id]); t[id][p] = Math.max(0, n); numeros = t }
    function daPasta(id, p) { return (pastas[id] || []).find(x => x.id === p) || ({id: p, papel: p === "" ? "entrada" : "", nome: p === "" ? "Caixa de entrada" : ""}) }
    readonly property string nomeDaVisao: visao === "todas" ? "Todas as entradas" : visao === "rascunhos" ? "Rascunhos do Jarvis" : visao === "limpeza" ? "Limpeza"
                                        : pasta ? daPasta(visao, pasta).nome : conta(visao).nome || conta(visao).endereco
    readonly property string papel: visao === "todas" ? "entrada" : daPasta(visao, pasta).papel
    readonly property bool deSaida: ["enviados", "rascunhos", "saida"].includes(papel)       // interessa para quem foi, e não de quem veio
    // as pastas aparecem embaixo da conta aberta, como no menu do serviço
    readonly property var linhasDoLado: {
        var l = [{id: "todas", nome: "Todas as entradas", pasta: ""}]
        for (var c of contas) {
            l.push({id: c.id, nome: c.nome || c.endereco, conta: true, pasta: ""})
            if (visao === c.id) for (var p of pastas[c.id] || []) l.push({id: c.id, nome: p.nome, pasta: p.id, dentro: true, chave: p.papel || p.nome})
        }
        return l.concat([{id: "rascunhos", nome: "Rascunhos do Jarvis", pasta: ""}], contas.length ? [{id: "limpeza", nome: "Limpeza", pasta: ""}] : [])
    }
    function mudarLista(c, campos) { var l = Object.assign({}, listas); l[c] = Object.assign({itens: [], mais: "", erro: "", carregando: false}, l[c], campos); listas = l }
    function quando(ms) {
        if (!ms) return ""
        var d = new Date(ms), hoje = new Date()
        return d.toDateString() === hoje.toDateString() ? Qt.formatTime(d, "hh:mm") : Qt.formatDate(d, d.getFullYear() === hoje.getFullYear() ? "dd/MM" : "dd/MM/yy")
    }
    function carregar(limpar) {
        var quais = {}
        pedido++
        for (var c of daVisao()) { quais[c] = ""; mudarLista(c, limpar ? {itens: [], mais: "", erro: "", carregando: true} : {carregando: true}) }
        if (Object.keys(quais).length) ponte.enviar("EMAIL_LISTAR", {contas: quais, pasta: visao === "todas" ? "" : pasta, busca: busca, soNaoLidos: soNaoLidos, pedido: pedido, limpar: limpar})
    }
    function carregarMais() {
        var quais = {}
        for (var c of daVisao()) if (listas[c] && listas[c].mais && !listas[c].carregando) { quais[c] = listas[c].mais; mudarLista(c, {carregando: true}) }
        if (Object.keys(quais).length) ponte.enviar("EMAIL_LISTAR", {contas: quais, pasta: visao === "todas" ? "" : pasta, busca: busca, soNaoLidos: soNaoLidos, pedido: pedido})
    }
    function pedirPastas(atualizar) { if (contas.some(c => c.id === visao)) ponte.enviar("EMAIL_PASTAS", {conta: visao, atualizar: !!atualizar}) }
    function verVisao(v, p) {
        var mudou = v !== visao
        fecharMenu()
        visao = v; pasta = p || ""
        if (tela !== "escrever" || estreita) tela = "vazia"
        if (v === "rascunhos" || v === "limpeza") return
        lista.guardado = 0
        carregar(true)
        if (mudou || !pastas[v]) pedirPastas()
    }
    function abrir(n) {
        // o que a lista já sabe aparece na hora; o texto vem depois
        var item = null
        for (var c in listas) item = item || listas[c].itens.find(i => i.n === n)
        aberto = n; tela = "ler"
        email = item ? Object.assign({}, item, {abrindo: true, papel: papel, para: item.para || "", responderPara: "", texto: "", anexos: []}) : null
        ponte.enviar("EMAIL_LER", {n: n})
    }
    function escrever(dados) {
        // o que já foi digitado nunca é trocado por outro e-mail sem a pessoa decidir
        if (escrita.digitado) aviso.mostrar({texto: "Você já começou este e-mail. Envie, salve ou descarte antes de abrir outro para escrever.", nivel: "info"})
        else escrita.preparar(dados)
        tela = "escrever"
    }
    function novoEmail() { var de = contas.some(c => c.id === visao) ? visao : contas[0].id; if (visao === "limpeza") verVisao("todas"); fecharMenu(); escrever({conta: de}) }
    // O e-mail começado não se perde ao voltar: a faixa "Continuar" fica na lista
    function voltar() { if (visao === "limpeza") verVisao("todas"); else tela = "vazia" }
    function focoDentro(pai) { var i = activeFocusItem; while (i && i !== pai) i = i.parent; return !!i }
    function fecharMenu() {
        var peloTeclado = menuAberto && focoDentro(lado)
        menuAberto = false
        if (peloTeclado) botaoMenu.forceActiveFocus()
    }
    onCompactaChanged: {
        menuAberto = false
        if (!compacta && tela === "vazia" && visao !== "limpeza" && escrita.digitado) tela = "escrever"      // na janela larga não há a faixa "Continuar"
    }
    Shortcut {
        sequence: "Escape"
        // com uma lista suspensa aberta, o Esc é dela
        enabled: raiz.compacta && (raiz.menuAberto || raiz.estreita && raiz.noPainel) && !(raiz.activeFocusItem && raiz.activeFocusItem.aberto === true)
        onActivated: if (raiz.menuAberto) raiz.fecharMenu(); else { raiz.voltar(); botaoMenu.forceActiveFocus() }
    }

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "EMAIL_CONTAS") {
                var antes = raiz.contas.map(c => c.id).join(), primeira = !raiz.chegou
                raiz.contas = d.lista; raiz.chegou = true
                if (raiz.visao !== "todas" && raiz.visao !== "rascunhos" && (raiz.visao !== "limpeza" || !raiz.contas.length) && !raiz.contas.some(c => c.id === raiz.visao)) { raiz.visao = "todas"; raiz.pasta = ""; raiz.tela = "vazia" }
                if (!raiz.contas.length) raiz.tela = "adicionar"
                if (primeira || antes !== raiz.contas.map(c => c.id).join()) raiz.carregar(true)
            } else if (acao === "EMAIL_LISTA") {
                if (d.pedido !== raiz.pedido) return
                if (d.erro) raiz.mudarLista(d.conta, {erro: d.erro, carregando: false})
                else {
                    var velhos = d.continuacao && raiz.listas[d.conta] ? raiz.listas[d.conta].itens : []
                    raiz.mudarLista(d.conta, {itens: velhos.concat(d.itens), mais: d.mais, erro: "", carregando: !!d.guardado})
                    if (raiz.papel !== "rascunhos" && d.naoLidos !== null) raiz.contar(d.conta, raiz.pasta, d.naoLidos)
                }
            } else if (acao === "EMAIL_NUMERO") {
                raiz.contar(d.conta, d.pasta, d.naoLidos)
            } else if (acao === "EMAIL_PASTAS") {
                var ps = Object.assign({}, raiz.pastas), ns = Object.assign({}, raiz.numeros), n = Object.assign({}, ns[d.conta])
                ps[d.conta] = d.lista
                for (var p of d.lista) if (p.naoLidos !== null) n[p.id] = p.naoLidos
                ns[d.conta] = n
                raiz.numeros = ns; raiz.pastas = ps
            } else if (acao === "EMAIL_LIDO") {
                if (d.n !== raiz.aberto) return
                raiz.email = d
                var item = raiz.listas[d.conta] ? raiz.listas[d.conta].itens.find(i => i.n === d.n) : null
                if (item && !item.lido && d.papel !== "rascunhos") ponte.enviar("EMAIL_MARCAR", {n: d.n, lido: true})
            } else if (acao === "EMAIL_MUDOU") {
                for (var c in raiz.listas) {
                    var i = raiz.listas[c].itens.find(x => x.n === d.n)
                    if (!i) continue
                    var fica = raiz.listas[c].itens.filter(x => !d.fora || x.n !== d.n).map(x => x.n === d.n ? Object.assign({}, x, {lido: d.lido}) : x)
                    var passo = d.fora ? (i.lido ? 0 : -1) : (i.lido ? 1 : 0) - (d.lido ? 1 : 0)
                    raiz.mudarLista(c, {itens: fica})
                    if (passo && raiz.papel !== "rascunhos") raiz.contar(c, raiz.pasta, raiz.naoLidos(c, raiz.pasta) + passo)
                }
                if (d.fora && d.n === raiz.aberto && raiz.tela === "ler") raiz.tela = "vazia"
            }
            else if (acao === "EMAIL_RECARREGAR") { if (raiz.daVisao().includes(d.conta)) { raiz.carregar(false); raiz.pedirPastas(true) } }
            else if (acao === "EMAIL_LIMPEZA") limpeza.receber(d)
            else if (acao === "EMAIL_LIMPEZA_MAIS") limpeza.juntar(d)
            else if (acao === "EMAIL_LIMPEZA_ANDA") limpeza.andamento = d.texto
            else if (acao === "EMAIL_LIMPEZA_FIM") { limpeza.ocupado = ""; limpeza.andamento = "" }
            else if (acao === "EMAIL_LIMPEZA_SALVA") limpeza.editando = ""
            else if (acao === "EMAIL_RASCUNHOS") raiz.rascunhos = d.lista
            else if (acao === "EMAIL_GUARDADO") escrita.guardado(d.id)
            else if (acao === "EMAIL_ENVIADO") { if (escrita.rascunho === d.id) { escrita.encerrar(); if (raiz.tela === "escrever") raiz.tela = "vazia" } escrita.ocupado = false }
            else if (acao === "EMAIL_FALHOU") {
                if (d.acao === "EMAIL_ENVIAR" || d.acao === "EMAIL_REDIGIR") { escrita.ocupado = false; escrita.salvando = false }
                else if (/^EMAIL_(LIMPEZA_(SIMULAR|LIMPAR|DESFAZER)|CATEGORIAS_SUGERIR)$/.test(d.acao)) { limpeza.ocupado = ""; limpeza.andamento = "" }
                else if (d.acao === "EMAIL_ADICIONAR" || d.acao === "EMAIL_MICROSOFT") { nova.ocupado = false; nova.codigo = "" }
                else if (d.acao === "EMAIL_LER" && (!raiz.email || raiz.email.abrindo)) raiz.tela = "vazia"
            }
            else if (acao === "EMAIL_CODIGO") { nova.paginaDoCodigo = d.pagina; nova.codigo = d.codigo }
            else if (acao === "EMAIL_ADICIONADA") { nova.limpar(); if (raiz.tela === "adicionar") raiz.tela = "vazia" }
            else if (acao === "EMAIL_ABRIR") { if (d.n) { if (raiz.visao === "limpeza") raiz.verVisao("todas"); raiz.abrir(d.n) } }
            else if (acao === "EMAIL_AVISO") aviso.mostrar(d)
            else if (acao === "FRENTE" && d.app === "email") { if (raiz.visibility === Window.Minimized) raiz.showNormal(); raiz.raise(); raiz.requestActivate() }
        }
    }
    Timer { interval: 120000; repeat: true; running: raiz.visible && raiz.visao !== "rascunhos" && raiz.visao !== "limpeza" && raiz.busca === ""; onTriggered: if (!raiz.carregando && lista.contentY < 40) raiz.carregar(false) }

    // ---- barra do alto, quando a coluna das contas não cabe ----
    Item {
        id: barra
        visible: raiz.compacta
        x: raiz.folga; y: raiz.folga
        width: parent.width - 2 * raiz.folga; height: 34
        Botao {
            id: botaoVoltar
            objectName: "voltarParaLista"
            visible: raiz.estreita && raiz.noPainel
            texto: "‹ Lista"
            Accessible.name: "Voltar à lista"
            onAcionado: { var peloTeclado = activeFocus; raiz.voltar(); if (peloTeclado) botaoMenu.forceActiveFocus() }
        }
        Botao {
            id: botaoMenu
            objectName: "menuContas"
            visible: !botaoVoltar.visible
            width: Math.min(implicitWidth, parent.width - (escreverNaBarra.visible ? escreverNaBarra.width + 8 : 0))
            texto: "☰  " + raiz.nomeDaVisao
            Accessible.name: "Contas e pastas, aberta: " + raiz.nomeDaVisao
            onAcionado: if (raiz.menuAberto) raiz.fecharMenu(); else raiz.menuAberto = true
        }
        Botao {
            id: escreverNaBarra
            objectName: "escreverNaBarra"
            anchors.right: parent.right
            visible: raiz.contas.length > 0 && !(raiz.estreita && raiz.tela === "escrever")
            tipo: "principal"; texto: "Escrever"
            onAcionado: raiz.novoEmail()
        }
    }
    Botao {
        id: continuar
        objectName: "continuarEmail"
        visible: raiz.compacta && escrita.digitado && raiz.tela !== "escrever" && raiz.visao !== "limpeza" && !(raiz.estreita && raiz.noPainel)
        x: raiz.folga; y: barra.y + barra.height + raiz.folga
        width: parent.width - 2 * raiz.folga
        texto: "Continuar o e-mail começado" + (escrita.assuntoAtual ? ": " + escrita.assuntoAtual : "")
        onAcionado: raiz.tela = "escrever"
    }
    MouseArea {
        z: 40
        visible: raiz.menuAberto
        anchors { fill: parent; topMargin: barra.y + barra.height }
        hoverEnabled: true
        onClicked: raiz.fecharMenu()
        onWheel: (w) => w.accepted = true
        Rectangle { anchors { fill: parent; topMargin: raiz.folga / 2 } color: "#0b0c0f"; opacity: 0.6 }
    }

    // ---- contas ----
    Rectangle {
        z: 41
        visible: raiz.menuAberto
        anchors { fill: lado; margins: -8 }
        radius: 14; color: "#14161b"
        border { width: 1; color: "#343a47" }
        MouseArea { anchors.fill: parent }          // o clique entre as linhas não fecha o menu
    }
    Item {
        id: lado
        objectName: "colunaDasContas"
        z: raiz.compacta ? 42 : 0
        visible: !raiz.compacta || raiz.menuAberto
        x: raiz.compacta ? raiz.folga + 8 : 12
        y: raiz.compacta ? barra.y + barra.height + 14 : 12
        width: raiz.compacta ? Math.min(300, parent.width - 2 * x) : 210
        height: raiz.compacta ? Math.min(linhas.implicitHeight + 42, parent.height - y - raiz.folga - 8) : parent.height - 24
        Botao {
            id: novo
            objectName: "novoEmail"
            visible: !raiz.compacta            // na barra do alto já há um
            width: parent.width
            tipo: "principal"
            texto: "Escrever"
            ativo: raiz.contas.length > 0
            onAcionado: raiz.novoEmail()
        }
        EmailRolagem {
            anchors { top: parent.top; topMargin: raiz.compacta ? 0 : novo.height + 12; left: parent.left; right: parent.right; bottom: adicionar.top; bottomMargin: 8 }
            contentHeight: linhas.implicitHeight
            Column {
                id: linhas
                width: parent.width
                spacing: 2
                Repeater {
                    model: raiz.linhasDoLado
                    delegate: Rectangle {
                        id: linha
                        required property var modelData
                        readonly property int numero: modelData.id === "limpeza" ? 0 : modelData.id === "rascunhos" ? raiz.rascunhos.length : modelData.conta || modelData.dentro ? raiz.naoLidos(modelData.id, modelData.pasta) : raiz.contas.reduce((s, c) => s + raiz.naoLidos(c.id), 0)
                        readonly property bool aberta: raiz.visao === modelData.id && (modelData.dentro ? raiz.pasta === modelData.pasta : !modelData.conta || !raiz.pastas[modelData.id])
                        objectName: modelData.dentro ? "pasta_" + modelData.chave : "visao_" + modelData.id
                        width: linhas.width; height: modelData.dentro ? 30 : 36; radius: 10
                        color: aberta ? "#252932" : areaLinha.containsMouse ? "#14161b" : "transparent"
                        activeFocusOnTab: true
                        border { width: activeFocus ? 2 : 0; color: "#d8dbe2" }
                        Keys.onReturnPressed: raiz.verVisao(modelData.id, modelData.pasta)
                        Keys.onSpacePressed: raiz.verVisao(modelData.id, modelData.pasta)
                        Accessible.role: Accessible.Button
                        Accessible.name: modelData.nome + (numero ? ", " + numero : "")
                        Rectangle {
                            visible: !linha.modelData.dentro
                            x: 12; width: 8; height: 8; radius: 4
                            anchors.verticalCenter: parent.verticalCenter
                            color: linha.modelData.conta ? raiz.cor(linha.modelData.id) : "#454c5b"
                        }
                        Text {
                            anchors { left: parent.left; leftMargin: 30; right: conta.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                            elide: Text.ElideMiddle
                            text: linha.modelData.nome; textFormat: Text.PlainText
                            color: linha.modelData.dentro && !linha.aberta && !linha.numero ? "#a3a9b8" : "#e8ebf0"
                            font { family: "Segoe UI"; pixelSize: 13; weight: linha.modelData.dentro && linha.numero ? Font.DemiBold : Font.Normal }
                        }
                        Text {
                            id: conta
                            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            text: linha.numero || ""
                            color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                        }
                        MouseArea { id: areaLinha; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: raiz.verVisao(linha.modelData.id, linha.modelData.pasta) }
                    }
                }
            }
        }
        Botao {
            id: adicionar
            objectName: "adicionarConta"
            anchors.bottom: parent.bottom
            width: parent.width
            texto: "Adicionar conta"
            onAcionado: { if (raiz.visao === "limpeza") raiz.verVisao("todas"); raiz.fecharMenu(); raiz.tela = "adicionar" }
        }
    }

    // ---- lista ----
    Rectangle {
        id: meio
        visible: raiz.visao !== "limpeza" && !(raiz.estreita && raiz.noPainel)
        enabled: !raiz.menuAberto
        x: raiz.compacta ? raiz.folga : 234
        y: raiz.alto
        width: raiz.estreita ? parent.width - 2 * raiz.folga : Math.max(270, Math.min(360, raiz.width * 0.32))
        height: parent.height - y - raiz.folga
        radius: 14
        color: "#14161b"
        Item {
            id: cabeca
            x: 14; y: 12
            width: parent.width - 28
            height: raiz.estreita ? (raiz.visao === "rascunhos" ? 0 : 72) : raiz.visao === "rascunhos" ? 24 : 98
            Text {
                visible: !raiz.estreita            // o nome já está no botão do menu
                anchors { left: parent.left; right: topo.left; rightMargin: 6 }
                height: 28; verticalAlignment: Text.AlignVCenter
                elide: raiz.pasta ? Text.ElideRight : Text.ElideMiddle
                text: raiz.nomeDaVisao
                textFormat: Text.PlainText
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
            }
            Row {
                id: topo
                anchors.right: parent.right
                y: raiz.estreita ? 44 : 0
                Botao {
                    objectName: "ajustesDaConta"
                    visible: raiz.visao !== "todas" && raiz.visao !== "rascunhos"
                    height: 28; tipo: "discreto"; texto: "Ajustes"
                    onAcionado: raiz.tela = "ajustes"
                }
                Botao {
                    visible: raiz.visao !== "rascunhos"
                    height: 28; tipo: "discreto"; texto: raiz.carregando ? "..." : "Atualizar"
                    onAcionado: { raiz.carregar(false); raiz.pedirPastas(true) }
                }
            }
            CampoLinha {
                objectName: "buscaEmail"
                visible: raiz.visao !== "rascunhos"
                y: raiz.estreita ? 0 : 34; width: parent.width
                dica: "Buscar e apertar Enter"
                onEnviado: (t) => { raiz.busca = t; raiz.carregar(true) }
                onTextoChanged: if (texto === "" && raiz.busca !== "") { raiz.busca = ""; raiz.carregar(true) }
            }
            Chave {
                visible: raiz.visao !== "rascunhos"
                y: raiz.estreita ? 46 : 74; width: raiz.estreita ? topo.x - 8 : parent.width
                rotulo: "Só não lidos"; destaque: "#5aa9ff"
                ligada: raiz.soNaoLidos
                onMudar: (sim) => { raiz.soNaoLidos = sim; raiz.carregar(true) }
            }
        }
        ListView {
            id: lista
            objectName: "listaDeEmails"
            anchors { top: cabeca.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom; margins: 6 }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            property real guardado: 0
            readonly property bool deRascunhos: raiz.visao === "rascunhos"
            model: deRascunhos ? raiz.rascunhos : raiz.itens
            onModelChanged: contentY = Math.min(guardado, Math.max(0, contentHeight - height))      // trocar a lista não volta ao topo
            onMovementEnded: guardado = contentY
            header: Column {
                width: lista.width
                Repeater {
                    model: lista.deRascunhos ? [] : raiz.daVisao().filter(c => raiz.listas[c] && raiz.listas[c].erro)
                    delegate: Text {
                        required property var modelData
                        x: 10; width: lista.width - 20; bottomPadding: 8
                        wrapMode: Text.Wrap
                        text: raiz.conta(modelData).endereco + ": " + (raiz.listas[modelData] ? raiz.listas[modelData].erro : "")
                        textFormat: Text.PlainText
                        color: "#f08a92"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                }
            }
            delegate: Rectangle {
                id: item
                required property var modelData
                readonly property bool novo: !lista.deRascunhos && !modelData.lido
                function usar() { if (lista.deRascunhos) raiz.escrever(modelData); else raiz.abrir(modelData.n) }
                width: lista.width; height: 58; radius: 10
                color: !lista.deRascunhos && raiz.tela === "ler" && raiz.aberto === modelData.n ? "#2b3a52" : areaItem.containsMouse ? "#1c1f26" : "transparent"
                activeFocusOnTab: true
                border { width: activeFocus ? 2 : 0; color: "#d8dbe2" }
                Keys.onReturnPressed: { usar(); if (raiz.estreita) botaoVoltar.forceActiveFocus() }
                Accessible.role: Accessible.ListItem
                Accessible.name: (novo ? "Não lido, " : "") + quem.text + ", " + sobre.text
                Rectangle { x: 8; y: 15; width: 8; height: 8; radius: 4; color: item.novo ? "#5aa9ff" : "transparent" }
                Text {
                    id: quem
                    anchors { left: parent.left; leftMargin: 24; right: hora.left; rightMargin: 8 }
                    y: 9; elide: Text.ElideRight
                    text: lista.deRascunhos ? "Para " + (item.modelData.para.join(", ") || "(sem destinatário)") : raiz.deSaida ? "Para " + (item.modelData.para || "(sem destinatário)") : item.modelData.deNome || item.modelData.de
                    textFormat: Text.PlainText
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13; weight: item.novo ? Font.DemiBold : Font.Normal }
                }
                Text {
                    id: hora
                    anchors { right: parent.right; rightMargin: 10 }
                    y: 10
                    text: lista.deRascunhos ? "" : raiz.quando(item.modelData.data)
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 11 }
                }
                Text {
                    id: sobre
                    anchors { left: quem.left; right: daConta.left; rightMargin: 8 }
                    y: 31; elide: Text.ElideRight
                    text: (lista.deRascunhos && item.modelData.aviso ? "[!] " : "") + (item.modelData.assunto || "(sem assunto)")
                    textFormat: Text.PlainText
                    color: item.novo ? "#c4c9d4" : "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Rectangle {
                    id: daConta
                    visible: lista.deRascunhos || raiz.visao === "todas"
                    anchors { right: parent.right; rightMargin: 12 }
                    y: 36; width: 7; height: 7; radius: 4
                    color: raiz.cor(item.modelData.conta)
                }
                MouseArea { id: areaItem; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: item.usar() }
            }
            footer: Item {
                width: lista.width; height: raiz.temMais && !lista.deRascunhos ? 46 : 0
                Botao { visible: parent.height > 0; anchors.centerIn: parent; tipo: "discreto"; texto: raiz.carregando ? "Carregando..." : "Mais antigos"; onAcionado: { lista.guardado = lista.contentY; raiz.carregarMais() } }
            }
            Text {
                visible: lista.count === 0
                anchors.centerIn: parent
                width: parent.width - 40; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: lista.deRascunhos ? "Nenhum rascunho." : !raiz.contas.length ? "Nenhuma conta ligada." : raiz.carregando ? "Carregando..." : "Nada por aqui."
                color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
            }
        }
    }

    // ---- limpeza, no lugar da lista e do e-mail ----
    Rectangle {
        visible: raiz.visao === "limpeza"
        enabled: !raiz.menuAberto
        x: raiz.compacta ? raiz.folga : 234
        y: raiz.alto
        width: parent.width - x - raiz.folga
        height: parent.height - y - raiz.folga
        radius: 14
        color: "#14161b"
        EmailLimpeza {
            id: limpeza
            objectName: "limpeza"
            visible: raiz.visao === "limpeza"
            anchors { fill: parent; margins: painel.borda }
            estreita: raiz.estreita
            contas: raiz.contas
        }
    }

    // ---- à direita ----
    Rectangle {
        id: painel
        readonly property int borda: raiz.estreita ? 12 : 16
        visible: raiz.visao !== "limpeza" && !(raiz.estreita && !raiz.noPainel)
        enabled: !raiz.menuAberto
        x: raiz.estreita ? raiz.folga : meio.x + meio.width + 12
        y: raiz.alto
        width: parent.width - x - raiz.folga
        height: parent.height - y - raiz.folga
        radius: 14
        color: "#14161b"
        Text {
            visible: raiz.tela === "vazia"
            anchors.centerIn: parent
            text: "Escolha um e-mail para ler."
            color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
        }
        EmailLeitura {
            objectName: "leitura"
            visible: raiz.tela === "ler"
            anchors { fill: parent; margins: painel.borda }
            estreita: raiz.estreita
            email: raiz.email
            endereco: raiz.email ? raiz.conta(raiz.email.conta).endereco : ""
            onResponder: raiz.escrever({conta: raiz.email.conta, respondeA: raiz.email.n, para: [raiz.email.responderPara || raiz.email.de],
                                        assunto: /^(re|res):/i.test(raiz.email.assunto) ? raiz.email.assunto : "Re: " + raiz.email.assunto})
        }
        EmailEscrever {
            id: escrita
            objectName: "escrita"
            visible: raiz.tela === "escrever"
            anchors { fill: parent; margins: painel.borda }
            estreita: raiz.estreita
            contas: raiz.contas
            onSair: raiz.tela = "vazia"
        }
        EmailNovaConta {
            id: nova
            objectName: "novaConta"
            visible: raiz.tela === "adicionar"
            anchors { fill: parent; margins: painel.borda }
            estreita: raiz.estreita
        }
        EmailAjustes {
            objectName: "ajustes"
            visible: raiz.tela === "ajustes"
            anchors { fill: parent; margins: painel.borda }
            conta: raiz.conta(raiz.visao)
        }
    }
    Aviso { id: aviso; z: 200 }
}
