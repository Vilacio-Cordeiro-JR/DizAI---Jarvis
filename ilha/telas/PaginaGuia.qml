import QtQuick

// Primeiros passos: o que ligar no Jarvis, por quê e onde. Os textos e os endereços vêm de model/guia.py. Aqui não se preenche nem se
// guarda nada: "Configurar" leva ao lugar certo, e para abrir um site a tela manda só o serviço e o número do link.
EmailRolagem {
    id: pagina
    property var guia
    property var grupos: []                    // só troca quando o texto muda: assim um cartão aberto e o foco não se perdem a cada conferida
    property var abertos: ({})                 // {id: true} dos que mostram os passos
    signal configurar(var servico)
    onGuiaChanged: if (JSON.stringify(guia.grupos) !== JSON.stringify(grupos)) grupos = guia.grupos
    contentHeight: tudo.implicitHeight
    readonly property var cores: ({pronto: "#4cc38a", falta: "#e5a93b", conferindo: "#5aa9ff", opcional: "#8a90a0"})
    readonly property var nomes: ({pronto: "Pronto", falta: "Falta", conferindo: "Conferindo", opcional: "Opcional"})

    component Linha: Column {
        property string rotulo
        property string valor
        width: parent ? parent.width : 0
        spacing: 1
        Text { text: parent.rotulo; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold } }
        Text { width: parent.width; wrapMode: Text.Wrap; text: parent.valor; textFormat: Text.PlainText; color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 } }
    }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Cartao {
            width: parent.width
            titulo: "Primeiros passos"
            texto: pagina.guia.resumo
            Item {
                objectName: "progresso"
                width: parent.width; height: 20
                Accessible.role: Accessible.ProgressBar
                Accessible.name: contagem.text
                Rectangle {
                    anchors { left: parent.left; right: contagem.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    height: 6; radius: 3
                    color: "#252932"
                    Rectangle {
                        width: pagina.guia.total ? parent.width * pagina.guia.prontos / pagina.guia.total : 0
                        height: parent.height; radius: 3
                        color: pagina.guia.cerebro ? pagina.cores.pronto : pagina.cores.falta
                    }
                }
                Text {
                    id: contagem
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    text: pagina.guia.prontos + " de " + pagina.guia.total + " prontos"
                    color: "#d8dbe2"
                    font { family: "Segoe UI"; pixelSize: 13 }
                }
            }
        }

        Repeater {
            model: pagina.grupos
            delegate: Column {
                id: grupo
                required property var modelData
                width: tudo.width
                spacing: 12
                Column {
                    width: parent.width
                    topPadding: 6
                    spacing: 1
                    Text {
                        text: grupo.modelData.nome
                        color: "#e8ebf0"
                        font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
                        Accessible.role: Accessible.Heading
                        Accessible.name: text
                    }
                    Text { width: parent.width; wrapMode: Text.Wrap; text: grupo.modelData.texto; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 } }
                }
                Repeater {
                    model: grupo.modelData.servicos
                    delegate: Cartao {
                        id: cartao
                        required property var modelData
                        readonly property var agora: pagina.guia.estados[modelData.id] || ({estado: "conferindo", detalhe: ""})
                        readonly property bool aberto: !!pagina.abertos[modelData.id]
                        objectName: "guia_" + modelData.id
                        width: grupo.width
                        titulo: modelData.nome
                        texto: modelData.para
                        Accessible.role: Accessible.Grouping
                        Accessible.name: modelData.nome + ": " + pagina.nomes[agora.estado] + ". " + agora.detalhe
                        Row {
                            parent: cartao
                            anchors { right: parent.right; rightMargin: 16; top: parent.top; topMargin: 17 }
                            spacing: 7
                            Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: pagina.cores[cartao.agora.estado] }
                            Text {
                                objectName: "estado_" + cartao.modelData.id
                                text: pagina.nomes[cartao.agora.estado]
                                color: "#d8dbe2"
                                font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                            }
                        }
                        Text {
                            width: parent.width
                            wrapMode: Text.Wrap
                            text: cartao.agora.detalhe
                            textFormat: Text.PlainText
                            color: "#d8dbe2"
                            font { family: "Segoe UI"; pixelSize: 13 }
                        }
                        Column {
                            visible: cartao.aberto
                            width: parent.width
                            spacing: 10
                            Linha { rotulo: "Como ligar"; valor: cartao.modelData.passos.map((p, i) => (i + 1) + ". " + p).join("\n") }
                            Linha { rotulo: "Sem ele"; valor: cartao.modelData.sem }
                            Linha { rotulo: "Preço"; valor: cartao.modelData.custo }
                            Linha { rotulo: "Onde se preenche"; valor: cartao.modelData.onde }
                            Linha { rotulo: "Onde o segredo fica"; valor: cartao.modelData.segredo }
                            Linha { rotulo: "O que sai do PC"; valor: cartao.modelData.sai }
                            Flow {
                                visible: cartao.modelData.links.length > 1
                                width: parent.width
                                spacing: 8
                                Repeater {
                                    model: cartao.modelData.links.slice(1)
                                    delegate: Botao {
                                        required property var modelData
                                        required property int index
                                        objectName: "link_" + cartao.modelData.id + "_" + (index + 1)
                                        texto: modelData.nome
                                        Accessible.name: modelData.nome + ", em " + modelData.site
                                        onAcionado: ponte.enviar("GUIA_ABRIR", {id: cartao.modelData.id, link: index + 1})
                                    }
                                }
                            }
                        }
                        Flow {
                            width: parent.width
                            spacing: 8
                            Botao {
                                objectName: "site_" + cartao.modelData.id
                                texto: "Abrir site oficial"
                                tipo: cartao.agora.estado === "falta" ? "principal" : "normal"
                                Accessible.name: "Abrir site oficial: " + cartao.modelData.links[0].nome + ", em " + cartao.modelData.links[0].site
                                onAcionado: ponte.enviar("GUIA_ABRIR", {id: cartao.modelData.id, link: 0})
                            }
                            Botao {
                                objectName: "configurar_" + cartao.modelData.id
                                visible: !!cartao.modelData.destino
                                texto: "Configurar"
                                Accessible.name: "Configurar " + cartao.modelData.nome
                                onAcionado: pagina.configurar(cartao.modelData)
                            }
                            Botao {
                                objectName: "passos_" + cartao.modelData.id
                                tipo: "discreto"
                                texto: cartao.aberto ? "Esconder os passos" : "Ver os passos"
                                Accessible.name: texto + ": " + cartao.modelData.nome
                                onAcionado: pagina.abertos = Object.assign({}, pagina.abertos, {[cartao.modelData.id]: !cartao.aberto})
                            }
                            Text {
                                height: 34
                                verticalAlignment: Text.AlignVCenter
                                text: cartao.modelData.links[0].site
                                color: "#8a90a0"
                                font { family: "Segoe UI"; pixelSize: 12 }
                            }
                        }
                    }
                }
            }
        }
    }
}
