import QtQuick

// A página do app Relógio (controller/relogio.py): ligar, o estilo do mostrador e a personalidade dele, o tamanho, a posição e o que ele mostra.
Rolagem {
    id: pagina
    property var dados: ({ativo: false, ligado: false, estilo: "", tamanho: "M", segundos: true, marcar: true, posicao: "esquerda", estilos: [], tamanhos: [], posicoes: [],
                          personalidade: "jarvis", personalidades: [], chamada: ""})
    readonly property string nomeDoEstilo: (dados.estilos.find(e => e.id === dados.estilo) || {nome: "relógio"}).nome
    signal voltar()
    contentHeight: tudo.implicitHeight
    function mudar(d) { ponte.enviar("RELOGIO_MUDAR", d) }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Row {
            spacing: 10
            Botao { objectName: "voltarDoRelogio"; texto: "‹ Apps"; tipo: "discreto"; onAcionado: pagina.voltar() }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Relógio"
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
            }
        }

        Cartao {
            width: parent.width
            titulo: "Na tela"
            texto: "Fica fixo embaixo, por cima de tudo, e não recebe cliques. Os orbs em volta mostram o que o agente está fazendo. "
                   + "O calendário se abre com a ilha, quando você pergunta da agenda e 10 minutos antes de um compromisso."
            Chave {
                objectName: "relogioLigado"
                width: parent.width; destaque: "#4cc38a"
                rotulo: !pagina.dados.ligado ? "Desligado" : pagina.dados.ativo ? "Ligado" : "Ligado (abrindo...)"
                ligada: pagina.dados.ligado
                onMudar: (sim) => ponte.enviar("RELOGIO_LIGAR", {ligar: sim})
            }
        }

        Cartao {
            width: parent.width
            titulo: "Estilo"
            Flow {
                width: parent.width
                spacing: 8
                Repeater {
                    model: pagina.dados.estilos
                    delegate: Rectangle {
                        id: estilo
                        required property var modelData
                        readonly property bool escolhido: modelData.id === pagina.dados.estilo
                        function escolher() { if (!escolhido) pagina.mudar({estilo: modelData.id}) }
                        objectName: "estilo_" + modelData.id
                        width: 104; height: 122
                        radius: 12
                        color: escolhido ? "#252932" : areaEstilo.containsMouse ? "#1c1f26" : "transparent"
                        border.width: escolhido || activeFocus ? 2 : 0
                        border.color: activeFocus && !escolhido ? "#d8dbe2" : "#5aa9ff"
                        activeFocusOnTab: true
                        Keys.onSpacePressed: escolher()
                        Keys.onReturnPressed: escolher()
                        Accessible.role: Accessible.RadioButton
                        Accessible.name: modelData.nome
                        Accessible.checked: escolhido
                        Image {
                            objectName: "miniatura_" + estilo.modelData.id
                            anchors { top: parent.top; topMargin: 8; horizontalCenter: parent.horizontalCenter }
                            width: 84; height: 84
                            source: "../relogios/" + estilo.modelData.id + ".svg"
                            sourceSize { width: 168; height: 168 }
                            smooth: true; mipmap: true
                        }
                        Text {
                            anchors { bottom: parent.bottom; bottomMargin: 8; horizontalCenter: parent.horizontalCenter }
                            text: estilo.modelData.nome
                            color: estilo.escolhido ? "#e8ebf0" : "#a3a9b8"
                            font { family: "Segoe UI"; pixelSize: 13; weight: estilo.escolhido ? Font.DemiBold : Font.Normal }
                        }
                        MouseArea {
                            id: areaEstilo
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: estilo.escolher()
                        }
                    }
                }
            }
        }

        Cartao {
            width: parent.width
            titulo: "Personalidade do " + pagina.nomeDoEstilo
            texto: "Quem o agente é com este relógio na tela. Cada estilo guarda a sua. Com o relógio desligado, vale a Jarvis."
            Flow {
                width: parent.width
                spacing: 6
                Repeater {
                    model: pagina.dados.personalidades || []
                    delegate: Botao {
                        required property var modelData
                        objectName: "personalidade_" + modelData[0]
                        texto: modelData[1]
                        tipo: modelData[0] === pagina.dados.personalidade ? "principal" : "normal"
                        Accessible.name: "Personalidade " + modelData[1]
                        onAcionado: if (modelData[0] !== pagina.dados.personalidade) pagina.mudar({personalidade: modelData[0]})
                    }
                }
            }
            Text {
                objectName: "avisoUltron"
                visible: pagina.dados.personalidade === "ultron"
                width: parent.width
                wrapMode: Text.Wrap
                text: "Com a personalidade Ultron, o agente acorda " + (pagina.dados.chamada ? "por \"" + pagina.dados.chamada + "\"" : "pelo nome da aba Voz")
                      + " e muda de voz e de humor: faz tudo, mas reclama, cada vez mais. O que ele aprender assim fica em carmesim no "
                      + "cérebro, e deixa marcas no jeito dele. Para limpar: Memória > Esquecer Ultron."
                textFormat: Text.PlainText
                color: "#f08a92"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            Text {
                objectName: "chamadaDoRelogio"
                visible: pagina.dados.personalidade !== "ultron" && !!pagina.dados.chamada
                width: parent.width
                wrapMode: Text.Wrap
                text: "Com este relógio, o agente acorda por \"" + (pagina.dados.chamada || "") + "\"."
                textFormat: Text.PlainText
                color: "#a3a9b8"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            Botao {
                objectName: "editarPersonalidades"
                x: -14                               // o texto do botão discreto alinhado com o resto
                texto: "Editar personalidades"; tipo: "discreto"
                onAcionado: ponte.enviar("PERSONALIDADES_VER", {})
            }
        }

        Cartao {
            width: parent.width
            titulo: "Posição"
            texto: "Onde fica o relógio. Ao clicar na ilha, o painel, o calendário e os apps se abrem deste lado."
            Row {
                spacing: 6
                Repeater {
                    model: pagina.dados.posicoes
                    delegate: Botao {
                        required property var modelData
                        objectName: "posicao_" + modelData[0]
                        texto: modelData[1]
                        tipo: modelData[0] === pagina.dados.posicao ? "principal" : "normal"
                        Accessible.name: "Posição " + modelData[1]
                        onAcionado: pagina.mudar({posicao: modelData[0]})
                    }
                }
            }
        }

        Cartao {
            width: parent.width
            titulo: "Mostrador"
            Row {
                spacing: 6
                Repeater {
                    model: pagina.dados.tamanhos
                    delegate: Botao {
                        required property var modelData
                        objectName: "tamanho_" + modelData[0]
                        texto: modelData[1]
                        tipo: modelData[0] === pagina.dados.tamanho ? "principal" : "normal"
                        Accessible.name: "Tamanho " + modelData[1]
                        onAcionado: pagina.mudar({tamanho: modelData[0]})
                    }
                }
            }
            Chave {
                objectName: "relogioSegundos"
                width: parent.width; destaque: "#5aa9ff"
                rotulo: "Ponteiro de segundos"
                ligada: pagina.dados.segundos
                onMudar: (sim) => pagina.mudar({segundos: sim})
            }
            Chave {
                objectName: "relogioMarcar"
                width: parent.width; destaque: "#5aa9ff"
                rotulo: "Marcar compromissos no mostrador"
                ligada: pagina.dados.marcar
                onMudar: (sim) => pagina.mudar({marcar: sim})
            }
            Botao {
                objectName: "relogioCalendario"
                texto: "Mostrar o calendário agora"
                ativo: pagina.dados.ligado
                onAcionado: ponte.enviar("RELOGIO_CALENDARIO", {})
            }
        }
    }
}
