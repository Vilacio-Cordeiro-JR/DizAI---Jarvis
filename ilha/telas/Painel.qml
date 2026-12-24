import QtQuick
import QtQuick.Window

// Painel do agente: configuração e registro, com o visual da ilha.
Window {
    id: raiz
    title: "Agente DizAI"
    color: "#0b0c0f"
    width: Math.min(1000, Screen.desktopAvailableWidth - 40)
    height: Math.min(660, Screen.desktopAvailableHeight - 60)
    minimumWidth: 820
    minimumHeight: 480
    visible: false

    property string aba: "geral"
    property var geral: ({estado: "desconectado", detalhe: "", textoEstado: "", cerebro: "", repouso: "", programa: "", recebidas: 0, respondidas: 0,
                          host: "", porta: "", nome: "", temChave: false, grupo: "mencao", ilha: false, chats: []})
    property var modelos: ({papeis: [], modo: "local", local: {url: "", modelo: "", modeloVisao: "", temChave: false},
                            nuvem: {url: "", modelo: "", modeloVisao: "", temChave: false}, instalados: [], erroLocal: "", erroNuvem: "", minutos: "10", eco: false})
    property var skills: ({lista: []})
    property var memoria: ({itens: [], ligacoes: [], modelo: "", erro: "", erroDev: "", aprender: true, base: []})
    property var apps: ({lista: []})
    property var monitor: ({ativo: false, ligado: false, tamanho: "medio", canto: "superior-esquerdo", intervalo: "1", lhm: "",
                            tamanhos: [], cantos: [], intervalos: [], grupos: [], fontes: []})
    property var relogio: ({ativo: false, ligado: false, estilo: "", tamanho: "M", segundos: true, marcar: true, posicao: "esquerda", estilos: [], tamanhos: [], posicoes: []})
    property var achados: ({texto: "", ids: []})
    property var permissoes: ({ativo: false, confirmarPerigosas: true, visaoAtiva: false, usuariosPermitidos: [], pastasPermitidas: []})
    property var pergunta: null                // {titulo, texto, sim, acao, dados}

    property var guia: ({grupos: [], estados: {}, prontos: 0, total: 0, resumo: "", cerebro: false, novo: false})
    property bool escolheu: false              // a pessoa já trocou de aba: a janela não troca mais sozinha

    onAbaChanged: { escolheu = true; if (aba === "modelos") ponte.enviar("MODELOS_VER", {}); else if (aba === "guia") ponte.enviar("GUIA_VER", {}) }
    onActiveChanged: if (active && aba === "guia") ponte.enviar("GUIA_VER", {})      // a pessoa voltou de um site ou de um instalador
    onGuiaChanged: if (guia.novo && !escolheu) aba = "guia"
    function configurar(servico) {
        var d = servico.destino
        if (!d.aba) return ponte.enviar("GUIA_CONFIGURAR", {id: servico.id})
        aba = d.aba
        if (d.pagina) paginaApps.aberto = d.pagina
        if (d.aba === "modelos") paginaModelos.contentY = d.fim ? Math.max(0, paginaModelos.contentHeight - paginaModelos.height) : 0
    }
    ListModel { id: registro }

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "GERAL") raiz.geral = d
            else if (acao === "MODELOS") raiz.modelos = d
            else if (acao === "SKILLS") raiz.skills = d
            else if (acao === "MEMORIA") raiz.memoria = d
            else if (acao === "APPS") raiz.apps = d
            else if (acao === "MONITOR") raiz.monitor = d
            else if (acao === "RELOGIO") raiz.relogio = d
            else if (acao === "GUIA") raiz.guia = d
            else if (acao === "MEMORIA_ACHADOS") raiz.achados = d
            else if (acao === "PERMISSOES") raiz.permissoes = d
            else if (acao === "LOG") { registro.clear(); d.linhas.forEach(l => registro.append(l)) }
            else if (acao === "LOG_LINHA") { registro.append(d); if (registro.count > 400) registro.remove(0) }
            else if (acao === "AVISO") aviso.mostrar(d)
            else if (acao === "PERGUNTA") { raiz.pergunta = d; nao.forceActiveFocus() }
            else if (acao === "FRENTE") { if (raiz.visibility === Window.Minimized) raiz.showNormal(); raiz.raise(); raiz.requestActivate() }
        }
    }

    // um clique no vazio fecha as listas e tira o foco dos campos
    MouseArea { anchors.fill: parent; onClicked: fundo.forceActiveFocus() }
    Item { id: fundo }

    Item {
        id: topo
        x: 20; y: 12
        width: parent.width - 40; height: 34
        Row {
            id: abas
            spacing: 4
            Repeater {
                model: [["guia", "Guia"], ["geral", "Geral"], ["modelos", "Modelos"], ["skills", "Skills"], ["memoria", "Memória"], ["apps", "Apps"], ["permissoes", "Permissões"], ["registro", "Registro"]]
                delegate: Rectangle {
                    id: item
                    required property var modelData
                    readonly property bool atual: raiz.aba === modelData[0]
                    objectName: "aba_" + modelData[0]
                    width: rotulo.implicitWidth + 28; height: 34; radius: 10
                    color: atual ? "#252932" : area.containsMouse ? "#1c1f26" : "transparent"
                    border { width: item.activeFocus ? 2 : 0; color: "#d8dbe2" }
                    activeFocusOnTab: true
                    Keys.onReturnPressed: raiz.aba = modelData[0]
                    Keys.onSpacePressed: raiz.aba = modelData[0]
                    Accessible.role: Accessible.PageTab
                    Accessible.name: modelData[1]
                    Text {
                        id: rotulo
                        anchors.centerIn: parent
                        text: item.modelData[1]
                        color: item.atual ? "#e8ebf0" : "#a3a9b8"
                        font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                    }
                    MouseArea {
                        id: area
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: { fundo.forceActiveFocus(); raiz.aba = item.modelData[0] }
                    }
                }
            }
        }
        Row {
            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 8
            Rectangle {
                width: 8; height: 8; radius: 4
                anchors.verticalCenter: parent.verticalCenter
                color: raiz.geral.estado === "conectado" ? "#4cc38a" : raiz.geral.estado === "conectando" ? "#e5a93b"
                     : raiz.geral.estado === "pensando" ? "#5aa9ff" : "#8a90a0"
            }
            Text {
                text: raiz.geral.textoEstado + (raiz.geral.repouso === "pausado" ? ", modelo em pausa por " + raiz.geral.programa : "")
                textFormat: Text.PlainText
                width: Math.min(implicitWidth, topo.width - abas.width - 44)
                elide: Text.ElideRight
                color: "#a3a9b8"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
        }
    }

    Item {
        anchors { top: topo.bottom; topMargin: 14; left: parent.left; leftMargin: 20; right: parent.right; rightMargin: 8; bottom: parent.bottom; bottomMargin: 16 }
        PaginaGuia { objectName: "paginaGuia"; anchors.fill: parent; visible: raiz.aba === "guia"; guia: raiz.guia; onConfigurar: (servico) => raiz.configurar(servico) }
        PaginaGeral { anchors.fill: parent; visible: raiz.aba === "geral"; geral: raiz.geral }
        PaginaModelos { id: paginaModelos; objectName: "paginaModelos"; anchors.fill: parent; visible: raiz.aba === "modelos"; modelos: raiz.modelos }
        PaginaSkills { objectName: "paginaSkills"; anchors.fill: parent; visible: raiz.aba === "skills"; skills: raiz.skills }
        PaginaMemoria { objectName: "paginaMemoria"; anchors.fill: parent; visible: raiz.aba === "memoria"; memoria: raiz.memoria; achados: raiz.achados }
        PaginaApps { id: paginaApps; objectName: "paginaApps"; anchors.fill: parent; visible: raiz.aba === "apps"; apps: raiz.apps; monitor: raiz.monitor; relogio: raiz.relogio }
        PaginaPermissoes { anchors.fill: parent; visible: raiz.aba === "permissoes"; dados: raiz.permissoes }
        PaginaRegistro { anchors.fill: parent; visible: raiz.aba === "registro"; linhas: registro }
    }

    Aviso { id: aviso }

    // pergunta do agente sobre o que a pessoa pediu
    Rectangle {
        visible: raiz.pergunta !== null
        anchors.fill: parent
        color: "#b3060709"
        MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: (e) => e.accepted = true }
        Cartao {
            anchors.centerIn: parent
            width: 440
            color: "#1c1f26"
            titulo: raiz.pergunta ? raiz.pergunta.titulo : ""
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: raiz.pergunta ? raiz.pergunta.texto : ""
                textFormat: Text.PlainText
                color: "#d8dbe2"
                font { family: "Segoe UI"; pixelSize: 14 }
            }
            Row {
                anchors.right: parent.right
                spacing: 8
                Botao { id: nao; texto: "Cancelar"; Keys.onEscapePressed: acionado(); onAcionado: raiz.pergunta = null }
                Botao {
                    objectName: "perguntaSim"
                    texto: raiz.pergunta ? raiz.pergunta.sim : ""
                    tipo: "principal"
                    Keys.onEscapePressed: raiz.pergunta = null
                    onAcionado: { var p = raiz.pergunta; raiz.pergunta = null; ponte.enviar(p.acao, p.dados) }
                }
            }
        }
    }
}
