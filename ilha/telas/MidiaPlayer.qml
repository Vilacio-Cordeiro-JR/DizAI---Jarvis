import QtQuick

// A criação de mídia, à direita da ilha aberta e na metade de baixo da tela: etapas, gasto, prévia e escolhas.
// Só mostra o que controller/midia.py manda. O vídeo aparece como quadros numa imagem só (tira), porque o PySide6 Essentials não toca vídeo;
// "Abrir" usa o programa padrão do Windows.
Rectangle {
    id: player
    property var midia: ({visivel: false})
    readonly property string estado: midia.estado || ""
    readonly property bool trabalhando: estado === "criando" || estado === "desenhando"
    readonly property color cor: "#e0956a"
    readonly property var tira: midia.tira || null
    readonly property bool temFigura: !!tira || !!midia.imagem
    property bool certeza: false                         // o primeiro clique em Cancelar só pergunta
    signal pedir(string acao)

    onEstadoChanged: certeza = false
    onTiraChanged: quadro.n = 0
    radius: 20
    color: "#0b0c0f"
    border { width: 1; color: "#24262b" }
    clip: true
    Accessible.role: Accessible.Pane
    Accessible.name: "Mídia: " + (midia.titulo || "")

    function mil(n) { return !n ? "0" : n < 1000 ? "" + Math.round(n) : n < 10000 ? (n / 1000).toFixed(1).replace(".", ",").replace(",0", "") + " mil" : Math.round(n / 1000) + " mil" }
    readonly property string situacao: estado === "aprovar" ? "Esperando o seu sim, no cartão da ilha"
        : estado === "criando" ? (midia.externa ? "A ferramenta está gerando a imagem" : midia.acabando ? "Acabando logo, só com o essencial"
                                  : midia.fase === "previa" ? "O Claude está fazendo a prévia" : "O Claude está fazendo a versão final")
        : estado === "desenhando" ? "Desenhando neste PC" + (midia.porcento ? ", " + midia.porcento + "%" : "")
        : estado === "previa" ? "A prévia está pronta. A final custa uns " + midia.custoFinal + " tokens a mais"
        : estado === "pausada" ? "Parada, sem gastar mais nada"
        : estado === "pronta" ? "Pronta" + (midia.arquivo ? ": " + midia.arquivo : "") : ""

    component Rotulo: Text {
        textFormat: Text.PlainText
        color: "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: 12 }
    }

    // ---------- em cima: nome, situação e etapas ----------
    Item {
        id: topo
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16; topMargin: 12 }
        height: 78
        Rectangle {
            id: luz
            width: 8; height: 8; radius: 4
            y: 10
            color: player.estado === "pronta" ? "#4cc38a" : player.estado === "pausada" || player.estado === "aprovar" ? "#e5a93b" : player.cor
            SequentialAnimation on opacity {
                running: player.trabalhando && player.visible
                loops: Animation.Infinite
                onStopped: luz.opacity = 1
                NumberAnimation { to: 0.25; duration: 600 }
                NumberAnimation { to: 1; duration: 600 }
            }
        }
        Text {
            id: titulo
            objectName: "midiaTitulo"
            anchors { left: luz.right; leftMargin: 8; right: chefia.visible ? chefia.left : fechar.left; rightMargin: 8 }
            y: 3
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: player.midia.titulo || ""
            color: "#e8ebf0"
            font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
        }
        Rectangle {
            id: chefia
            objectName: "midiaSupervisor"
            visible: !!player.midia.supervisor
            anchors { right: fechar.left; rightMargin: 4 }
            y: 3
            width: textoChefia.implicitWidth + 16; height: 22; radius: 11
            color: "#3a2c14"
            Text { id: textoChefia; anchors.centerIn: parent; text: "Modo supervisor"; color: "#f0cd8a"; font { family: "Segoe UI"; pixelSize: 11; weight: Font.DemiBold } }
        }
        Botao {
            id: fechar
            objectName: "midiaFechar"
            anchors { right: parent.right; rightMargin: -8 }
            y: -2
            height: 30
            tipo: "discreto"
            texto: "Fechar"
            onAcionado: player.pedir("FECHAR")
        }
        Rotulo {
            objectName: "midiaSituacao"
            y: 28
            width: parent.width
            elide: Text.ElideRight
            text: player.situacao
            color: player.estado === "pausada" || player.estado === "aprovar" ? "#e5a93b" : player.estado === "pronta" ? "#4cc38a" : "#d8dbe2"
        }
        Row {
            y: 54
            width: parent.width
            Repeater {
                model: player.midia.etapas || []
                delegate: Item {
                    id: etapa
                    required property int index
                    required property string modelData
                    readonly property int passo: player.midia.passo || 0
                    readonly property color tom: index < passo ? "#4cc38a" : index === passo ? player.cor : "#3a3f4b"
                    width: topo.width / Math.max(1, (player.midia.etapas || []).length)
                    height: 22
                    Rectangle { width: parent.width - 6; height: 3; radius: 2; color: etapa.tom }
                    Rotulo {
                        y: 6
                        width: parent.width - 6
                        elide: Text.ElideRight
                        text: etapa.modelData
                        color: etapa.index === etapa.passo ? "#e8ebf0" : "#8a90a0"
                        font.pixelSize: 11
                    }
                }
            }
        }
    }

    // ---------- no meio: a figura, ou o briefing enquanto não há uma ----------
    Rectangle {
        id: palco
        objectName: "midiaPalco"
        anchors { left: parent.left; right: parent.right; top: topo.bottom; bottom: base.top; leftMargin: 16; rightMargin: 16; topMargin: 6; bottomMargin: 10 }
        radius: 12
        color: "#14161b"
        clip: true
        Item {
            id: quadro
            objectName: "midiaQuadro"
            property int n: 0
            visible: !!player.tira
            readonly property real fator: player.tira ? Math.min((palco.width - 12) / player.tira.largura, (palco.height - 12) / player.tira.altura) : 0
            anchors.centerIn: parent
            width: player.tira ? Math.floor(player.tira.largura * fator) : 0
            height: player.tira ? Math.floor(player.tira.altura * fator) : 0
            clip: true
            opacity: player.trabalhando ? 0.4 : 1
            Image {
                objectName: "midiaTira"
                source: player.tira ? player.tira.arquivo : ""
                asynchronous: true
                cache: false
                smooth: true
                width: player.tira ? quadro.width * player.tira.colunas : 0
                height: player.tira ? quadro.height * player.tira.linhas : 0
                x: player.tira ? -(quadro.n % player.tira.colunas) * quadro.width : 0
                y: player.tira ? -Math.floor(quadro.n / player.tira.colunas) * quadro.height : 0
            }
            Timer {
                interval: player.tira ? Math.max(40, 1000 / player.tira.fps) : 1000
                repeat: true
                running: !!player.tira && player.tira.quadros > 1 && player.visible && !player.trabalhando
                onTriggered: if (player.tira) quadro.n = (quadro.n + 1) % player.tira.quadros
            }
        }
        Image {
            objectName: "midiaImagem"
            visible: !player.tira
            anchors { fill: parent; margins: 6 }
            source: player.tira ? "" : (player.midia.imagem || "")
            sourceSize { width: 1024; height: 1024 }
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            cache: false
            opacity: player.trabalhando ? 0.4 : 1
        }
        Rolagem {
            objectName: "midiaBriefing"
            visible: !player.temFigura
            anchors { fill: parent; margins: 14 }
            contentHeight: textos.implicitHeight
            Column {
                id: textos
                width: parent.width - 10
                spacing: 8
                Rotulo { width: parent.width; elide: Text.ElideRight; text: player.midia.linha || "" }
                Rotulo { width: parent.width; wrapMode: Text.Wrap; text: player.midia.pedido || ""; color: "#e8ebf0"; font.pixelSize: 14 }
                Rotulo { width: parent.width; wrapMode: Text.Wrap; text: "Estilo: " + (player.midia.estilo || "") }
                Rotulo { visible: !player.midia.externa; width: parent.width; wrapMode: Text.Wrap; text: (player.midia.estimativa || "") + " É uma estimativa, e usa a cota do seu plano do Claude." }
                Rotulo { visible: !!player.midia.externa; width: parent.width; wrapMode: Text.Wrap; text: "Custo: " + (player.midia.estimativa || "") }
            }
        }
    }

    // ---------- embaixo: o gasto, o motivo e os botões ----------
    Column {
        id: base
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 16; bottomMargin: 14 }
        spacing: 8
        Rotulo {
            objectName: "midiaMotivo"
            visible: text !== ""
            width: parent.width
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            text: player.midia.nota || player.midia.motivo || (player.trabalhando ? player.midia.resumo : "") || (player.estado === "pronta" ? player.midia.aviso : "") || ""
            color: "#f0cd8a"
            Accessible.role: Accessible.AlertMessage
            Accessible.name: text
        }
        Column {
            visible: !player.midia.externa && player.estado !== "aprovar"
            width: parent.width
            spacing: 5
            Rectangle {
                objectName: "midiaBarra"
                width: parent.width; height: 6; radius: 3
                color: "#252932"
                readonly property real parte: player.midia.supervisor || !player.midia.limite ? 1 : Math.min(1, player.midia.gasto / player.midia.limite)
                Accessible.role: Accessible.ProgressBar
                Accessible.name: gasto.text
                Rectangle {
                    height: 6; radius: 3
                    width: parent.width * parent.parte
                    color: player.estado === "pronta" ? "#4cc38a" : player.midia.supervisor ? "#e5a93b" : parent.parte >= 1 ? "#f08a92" : parent.parte > 0.75 ? "#e5a93b" : player.cor
                    Behavior on width { NumberAnimation { duration: 200 } }
                }
            }
            Rotulo {
                id: gasto
                objectName: "midiaGasto"
                width: parent.width
                elide: Text.ElideRight
                text: player.estado === "pronta" ? "Gastou uns " + player.mil(player.midia.gasto) + " tokens da sua cota"
                      : "Uns " + player.mil(player.midia.gasto) + (player.midia.supervisor ? " tokens, sem parar no limite" : " de " + player.mil(player.midia.limite) + " tokens")
                      + (player.midia.lido ? "  ·  " + player.mil(player.midia.lido) + " relidos do cache" : "")
            }
        }
        Flow {
            width: parent.width
            spacing: 8
            Botao {
                objectName: "midiaAprovar"
                visible: player.estado === "previa"
                tipo: "principal"; destaque: player.cor
                texto: "Aprovar e fazer a final"
                onAcionado: player.pedir("APROVAR")
            }
            Botao {
                objectName: "midiaAcabar"
                visible: player.estado === "pausada" && !player.midia.soDesenho
                tipo: "principal"; destaque: player.cor
                texto: "Acabar logo"
                Accessible.name: "Acabar logo, com até " + player.mil(player.midia.teto) + " tokens a mais"
                onAcionado: player.pedir("ACABAR")
            }
            Botao {
                objectName: "midiaContinuar"
                visible: player.estado === "pausada"
                texto: player.midia.soDesenho ? "Tentar de novo" : "Continuar até " + player.mil(player.midia.proximo)
                onAcionado: player.pedir("CONTINUAR")
            }
            Botao {
                objectName: "midiaAceitar"
                visible: !!player.midia.podeAceitar
                texto: player.estado === "previa" ? "Já serve" : "Usar a prévia"
                Accessible.name: "Usar a prévia como final, sem gastar mais"
                onAcionado: player.pedir("ACEITAR")
            }
            Botao { objectName: "midiaParar"; visible: player.trabalhando; texto: "Parar"; onAcionado: player.pedir("PARAR") }
            Botao { objectName: "midiaAbrir"; visible: player.estado === "pronta"; tipo: "principal"; destaque: "#4cc38a"; texto: "Abrir"; onAcionado: player.pedir("ABRIR") }
            Botao { objectName: "midiaPasta"; visible: player.estado === "pronta"; texto: "Abrir pasta"; onAcionado: player.pedir("PASTA") }
            Botao {
                objectName: "midiaCancelar"
                visible: player.trabalhando || player.estado === "previa" || player.estado === "pausada"
                tipo: "discreto"
                texto: player.certeza ? "Apagar mesmo?" : "Cancelar"
                onAcionado: if (player.certeza) player.pedir("CANCELAR"); else { player.certeza = true; desistir.restart() }
                Timer { id: desistir; interval: 4000; onTriggered: player.certeza = false }
            }
        }
    }
}
