import QtQuick
import QtQuick.Window

// O app GitHub, numa janela comum do Windows (app_janela.py): as notificações, os repositórios e os ajustes.
// Quem fala com o GitHub é o agente (controller/caixa_github.py). Os textos são sempre simples: nada de HTML nem imagens de fora.
// Estreita (dentro da ilha), a coluna da esquerda vira uma linha de abas no alto. São os mesmos objetos: mudar de tamanho não perde nada.
Window {
    id: raiz
    title: "GitHub"
    color: "#0b0c0f"
    width: Math.min(960, Screen.desktopAvailableWidth - 40)
    height: Math.min(660, Screen.desktopAvailableHeight - 60)
    minimumWidth: encaixada ? 360 : 700
    minimumHeight: encaixada ? 260 : 460
    visible: false

    property bool encaixada: false             // a janela está dentro da ilha: quem a encaixa é que liga
    readonly property bool estreita: width < 640
    readonly property bool ocupada: ajustes.temToken       // há um token digitado e ainda não enviado: não é hora de encerrar
    readonly property int margem: estreita ? 8 : 12
    readonly property int recuo: estreita ? 10 : 16
    property var estado: ({contas: {repos: "", notificacoes: ""}, acessos: {}, notificacoes: false, nuvem: false})
    property bool chegou: false                // o estado já veio do agente
    property string aba: "notificacoes"        // notificacoes, repos ou ajustes
    property var avisos: []                    // as notificações
    property var repos: []
    property bool soNovas: false
    property bool maisAvisos: false
    property bool cortado: false
    property int numero: 1                     // a página das notificações
    property int pedido: 0
    property bool carregandoAvisos: false
    property bool carregandoRepos: false
    readonly property var nomes: ({notificacoes: "Notificações", repos: "Repositórios", ajustes: "Ajustes"})
    readonly property bool ligado: aba !== "ajustes" && estado.contas[aba] !== ""
    readonly property bool carregando: aba === "repos" ? carregandoRepos : carregandoAvisos

    function quando(iso) {
        var d = new Date(iso), hoje = new Date()
        if (isNaN(d)) return ""
        return d.toDateString() === hoje.toDateString() ? Qt.formatTime(d, "hh:mm") : Qt.formatDate(d, d.getFullYear() === hoje.getFullYear() ? "dd/MM" : "dd/MM/yy")
    }
    function abrir(pagina) { ponte.enviar("GITHUB_ABRIR", {pagina: pagina}) }       // no navegador do Jarvis
    function pedirAvisos(n) { pedido++; carregandoAvisos = true; ponte.enviar("GITHUB_NOTIFICACOES", {soNovas: soNovas, numero: n, pedido: pedido}) }
    function pedirRepos() { carregandoRepos = true; ponte.enviar("GITHUB_REPOS", {}) }
    function acesso(nome) { return estado.acessos[nome.toLowerCase()] || "fechado" }
    // Estreita, quase tudo rola: o que recebe o teclado aparece.
    function mostrarFoco() {
        var rolagem = estreita && activeFocusItem ? activeFocusItem.parent : null
        while (rolagem && rolagem.contentY === undefined) rolagem = rolagem.parent
        if (!rolagem) return
        var y = activeFocusItem.mapToItem(rolagem, 0, 0).y, sobra = y + activeFocusItem.height + 10 - rolagem.height
        if (y >= 0 && sobra <= 0) return
        var antes = rolagem.contentY, topo = rolagem.originY
        rolagem.contentY = Math.max(topo, Math.min(antes + (y < 0 ? y - 10 : sobra), topo + rolagem.contentHeight - rolagem.height))
        if (rolagem === listaAvisos) listaAvisos.guardado = listaAvisos.contentY
        if (Math.abs(rolagem.contentY - antes) > 1) Qt.callLater(mostrarFoco)       // a lista só sabe a altura certa do que já mostrou
    }
    onActiveFocusItemChanged: mostrarFoco()

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "GITHUB_ESTADO") {
                var antes = raiz.chegou ? raiz.estado.contas : {repos: "", notificacoes: ""}
                raiz.estado = d
                if (!d.contas.notificacoes) { raiz.avisos = []; raiz.maisAvisos = false } else if (antes.notificacoes !== d.contas.notificacoes) raiz.pedirAvisos(1)
                if (!d.contas.repos) raiz.repos = []; else if (antes.repos !== d.contas.repos) raiz.pedirRepos()
                if (!raiz.chegou && !d.contas.notificacoes) raiz.aba = d.contas.repos ? "repos" : "ajustes"
                raiz.chegou = true
            } else if (acao === "GITHUB_NOTIFICACOES") {
                if (d.pedido !== raiz.pedido || !raiz.estado.contas.notificacoes) return
                raiz.avisos = d.numero > 1 ? raiz.avisos.concat(d.itens) : d.itens
                raiz.numero = d.numero; raiz.maisAvisos = d.mais; raiz.carregandoAvisos = false
            } else if (acao === "GITHUB_REPOS") {
                raiz.carregandoRepos = false
                if (raiz.estado.contas.repos) { raiz.repos = d.lista; raiz.cortado = d.cortado }
            } else if (acao === "GITHUB_LIDA") raiz.avisos = raiz.avisos.map(n => n.id === d.id ? Object.assign({}, n, {nova: false}) : n)
            else if (acao === "GITHUB_LIGADO") {
                ajustes.ligou(d.tipo)
                if (d.tipo === "repos") raiz.pedirRepos(); else raiz.pedirAvisos(1)      // um token novo da mesma conta pode alcançar outros
            }
            else if (acao === "GITHUB_FALHOU") {
                if (d.acao === "GITHUB_LIGAR") ajustes.ocupado = ""
                else if (d.acao === "GITHUB_NOTIFICACOES") raiz.carregandoAvisos = false
                else if (d.acao === "GITHUB_REPOS") raiz.carregandoRepos = false
            }
            else if (acao === "GITHUB_AVISO") aviso.mostrar(d)
            else if (acao === "FRENTE" && d.app === "github") { if (raiz.visibility === Window.Minimized) raiz.showNormal(); raiz.raise(); raiz.requestActivate() }
        }
    }

    Grid {
        id: lado
        x: raiz.margem; y: raiz.margem
        width: raiz.estreita ? raiz.width - 2 * raiz.margem : 170
        columns: raiz.estreita ? 3 : 1
        spacing: 4
        Repeater {
            model: ["notificacoes", "repos", "ajustes"]
            delegate: Botao {
                required property string modelData
                objectName: "aba_" + modelData
                width: (lado.width - (lado.columns - 1) * lado.spacing) / lado.columns
                tipo: raiz.aba === modelData ? "normal" : "discreto"
                texto: raiz.nomes[modelData]
                onAcionado: raiz.aba = modelData
            }
        }
    }

    Rectangle {
        x: raiz.estreita ? raiz.margem : lado.x + lado.width + raiz.margem
        y: raiz.estreita ? lado.y + lado.height + raiz.margem : raiz.margem
        width: raiz.width - x - raiz.margem
        height: raiz.height - y - raiz.margem
        radius: 14
        color: "#14161b"

        GithubAjustes {
            id: ajustes
            objectName: "ajustes"
            visible: raiz.aba === "ajustes"
            anchors { fill: parent; margins: raiz.recuo }
            estado: raiz.estado
        }

        Item {
            visible: raiz.aba !== "ajustes"
            anchors { fill: parent; margins: raiz.recuo }
            Item {
                id: cabeca
                width: parent.width; height: 34
                Text {
                    visible: !raiz.estreita || !filtro.visible             // estreita, a aba já diz o nome e o lugar é do filtro
                    anchors.verticalCenter: parent.verticalCenter
                    text: raiz.nomes[raiz.aba]
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
                }
                Chave {
                    id: filtro
                    objectName: "soNovas"
                    visible: raiz.aba === "notificacoes" && raiz.ligado
                    x: raiz.estreita ? 0 : atualizar.x - 8 - width
                    width: 140; anchors.verticalCenter: parent.verticalCenter
                    rotulo: "Só não lidas"; destaque: "#5aa9ff"
                    ligada: raiz.soNovas
                    onMudar: (sim) => { raiz.soNovas = sim; raiz.pedirAvisos(1) }
                }
                Botao {
                    id: atualizar
                    objectName: "atualizar"
                    visible: raiz.ligado
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    texto: raiz.carregando ? "Carregando..." : "Atualizar"
                    ativo: !raiz.carregando
                    onAcionado: raiz.aba === "repos" ? raiz.pedirRepos() : raiz.pedirAvisos(1)
                }
            }
            Text {
                id: explica
                visible: raiz.aba === "repos" && raiz.ligado && !raiz.estreita         // estreita, vai no alto da lista e rola com ela
                y: 40; width: parent.width; wrapMode: Text.Wrap
                text: "Todos começam fechados para o Jarvis. Em Ver e mexer ele ainda mostra um cartão e espera o seu sim, toda vez."
                      + (raiz.cortado ? " Aqui estão os 1.000 atualizados por último." : "")
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
            }

            // sem o token, ou sem nada para mostrar
            Column {
                anchors { centerIn: parent; verticalCenterOffset: !raiz.estreita ? 0 : raiz.aba === "repos" && raiz.ligado ? (46 + explica.implicitHeight) / 2 : 20 }
                width: parent.width - (raiz.estreita ? 16 : 80)
                spacing: 12
                visible: !raiz.ligado || (raiz.aba === "repos" ? raiz.repos.length : raiz.avisos.length) === 0
                Text {
                    width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                    text: !raiz.ligado ? (raiz.aba === "repos" ? "Ligue o token de repositórios para ver a lista." : "Ligue o token de notificações para ver a lista.")
                          : raiz.carregando ? "Carregando..." : raiz.aba === "repos" ? "Nenhum repositório para mostrar." : "Nenhuma notificação para mostrar."
                    color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
                }
                Botao { visible: !raiz.ligado; anchors.horizontalCenter: parent.horizontalCenter; texto: "Ir para Ajustes"; onAcionado: raiz.aba = "ajustes" }
            }

            ListView {
                id: listaAvisos
                objectName: "listaDeAvisos"
                visible: raiz.aba === "notificacoes" && raiz.ligado
                anchors { fill: parent; topMargin: 46 }
                clip: true; spacing: 4
                boundsBehavior: Flickable.StopAtBounds
                cacheBuffer: raiz.estreita ? 4000 : 320        // estreita cabe pouco: o Tab só chega ao que já foi criado
                property real guardado: 0
                onMovementEnded: guardado = contentY
                onModelChanged: contentY = Math.min(guardado, Math.max(0, contentHeight - height))      // marcar como lida não volta ao topo
                model: raiz.avisos
                delegate: Rectangle {
                    id: item
                    required property var modelData
                    width: listaAvisos.width; radius: 10
                    height: raiz.estreita ? botoes.y + botoes.height + 10 : larga
                    readonly property real larga: titulo.height + 44       // a altura quando a janela é larga
                    color: "#1a1d24"
                    Accessible.role: Accessible.ListItem
                    Accessible.name: (modelData.nova ? "Não lida, " : "") + titulo.text + ", " + detalhe.text
                    Rectangle { x: 12; y: 17; width: 8; height: 8; radius: 4; color: item.modelData.nova ? "#5aa9ff" : "transparent" }
                    Text {
                        id: titulo
                        x: 30; width: (raiz.estreita ? item.width : botoes.x) - 40
                        y: 11; wrapMode: Text.Wrap; maximumLineCount: raiz.estreita ? 6 : 2; elide: Text.ElideRight
                        text: item.modelData.titulo; textFormat: Text.PlainText
                        color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13; weight: item.modelData.nova ? Font.DemiBold : Font.Normal }
                    }
                    Text {
                        id: detalhe
                        x: 30; width: botoes.x - 40
                        y: titulo.height + 16; wrapMode: raiz.estreita ? Text.Wrap : Text.NoWrap; elide: Text.ElideRight
                        text: raiz.quando(item.modelData.data) + "  ·  " + item.modelData.repo + "  ·  " + item.modelData.tipo + "  ·  " + item.modelData.motivo
                        textFormat: Text.PlainText
                        color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                    Row {
                        id: botoes
                        x: item.width - width - 10
                        y: raiz.estreita ? Math.max(detalhe.y, detalhe.y + detalhe.height - height) : (item.larga - height) / 2       // estreita: ao lado do detalhe
                        height: 30; spacing: 4
                        Botao { objectName: "lida_" + item.modelData.id; visible: item.modelData.nova; height: 30; texto: "Lida"; Accessible.name: "Marcar como lida"; onAcionado: ponte.enviar("GITHUB_LIDA", {id: item.modelData.id}) }
                        Botao { objectName: "abrir_" + item.modelData.id; visible: item.modelData.pagina !== ""; height: 30; texto: "Abrir"; onAcionado: raiz.abrir(item.modelData.pagina) }
                    }
                }
                footer: Item {
                    width: listaAvisos.width; height: raiz.maisAvisos ? 46 : 0
                    Botao {
                        objectName: "maisAntigas"
                        visible: raiz.maisAvisos; anchors.centerIn: parent
                        tipo: "discreto"; ativo: !raiz.carregando; texto: "Mais antigas"
                        activeFocusOnTab: ativo && (!raiz.estreita || listaAvisos.atYEnd)       // o Tab passa aqui antes das linhas: não pula para o fim
                        onAcionado: { listaAvisos.guardado = listaAvisos.contentY; raiz.pedirAvisos(raiz.numero + 1) }
                    }
                }
            }

            ListView {
                id: listaRepos
                objectName: "listaDeRepos"
                visible: raiz.aba === "repos" && raiz.ligado
                anchors { fill: parent; topMargin: raiz.estreita ? 42 : 52 + explica.implicitHeight }
                clip: true; spacing: 6
                boundsBehavior: Flickable.StopAtBounds
                cacheBuffer: raiz.estreita ? 4000 : 320
                model: raiz.repos
                header: Item {
                    property real antes: 0
                    width: listaRepos.width; height: raiz.estreita ? explica.implicitHeight + 10 : 0
                    onHeightChanged: {                     // quem estava no começo da lista continua no começo
                        if (listaRepos.contentY - listaRepos.originY <= Math.abs(height - antes) + 1) Qt.callLater(listaRepos.positionViewAtBeginning)
                        antes = height
                    }
                    Text { visible: raiz.estreita; width: parent.width; wrapMode: Text.Wrap; text: explica.text; color: explica.color; font: explica.font }
                }
                delegate: Rectangle {
                    id: repo
                    required property var modelData
                    readonly property string acesso: raiz.acesso(modelData.nome)
                    width: listaRepos.width; radius: 10
                    height: raiz.estreita ? acessos.y + acessos.height + 10 : larga
                    readonly property real larga: modelData.descricao ? 98 : 78
                    color: "#1a1d24"
                    Text {
                        id: nome
                        x: 14; y: 10; width: (raiz.estreita ? abrirRepo.x : selo.x) - 24
                        elide: raiz.estreita ? Text.ElideNone : Text.ElideMiddle; wrapMode: raiz.estreita ? Text.Wrap : Text.NoWrap
                        text: repo.modelData.nome; textFormat: Text.PlainText
                        color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                    }
                    Text {
                        id: selo
                        x: raiz.estreita ? 14 : repo.width - width - 14
                        y: raiz.estreita ? nome.y + nome.height + 3 : nome.y + nome.baselineOffset - baselineOffset
                        text: (repo.modelData.privado ? "Privado" : "Público") + "  ·  " + raiz.quando(repo.modelData.data)
                        color: repo.modelData.privado ? "#f0c24b" : "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                    Text {
                        id: descricao
                        visible: text !== ""
                        x: 14; width: repo.width - 28
                        y: raiz.estreita ? selo.y + selo.height + 3 : 33; wrapMode: raiz.estreita ? Text.Wrap : Text.NoWrap; elide: Text.ElideRight
                        text: repo.modelData.descricao; textFormat: Text.PlainText
                        color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                    Flow {
                        id: acessos
                        x: 14; width: repo.width - (raiz.estreita ? 28 : 38 + abrirRepo.width)
                        y: raiz.estreita ? (descricao.visible ? descricao.y + descricao.height : selo.y + selo.height) + 10 : repo.larga - height - 10
                        spacing: 4
                        Repeater {
                            model: [["fechado", "Fechado", "#8a90a0"], ["ver", "Só ver", "#5aa9ff"], ["mexer", "Ver e mexer", "#4cc38a"]]
                            delegate: Botao {
                                required property var modelData
                                objectName: modelData[0] + "_" + repo.modelData.nome
                                height: 28
                                texto: modelData[1]; destaque: modelData[2]
                                tipo: repo.acesso === modelData[0] ? "principal" : "normal"
                                Accessible.name: "Jarvis em " + repo.modelData.nome + ": " + modelData[1] + (repo.acesso === modelData[0] ? ", escolhido" : "")
                                onAcionado: ponte.enviar("GITHUB_ACESSO", {repo: repo.modelData.nome, acesso: modelData[0]})
                            }
                        }
                    }
                    Botao { id: abrirRepo; objectName: "abrir_" + repo.modelData.nome; x: repo.width - width - 14; y: raiz.estreita ? 10 : repo.larga - height - 10; height: 28; texto: "Abrir"; onAcionado: raiz.abrir(repo.modelData.pagina) }
                }
            }
        }
    }
    Aviso { id: aviso; z: 200 }
}
