import QtQuick

// A página do app Monitor do PC (controller/monitor.py): ligar, o que aparece na tela, onde, e de onde vêm os números.
// Enquanto está aberta, pede os valores de agora a cada 2 s, para cada item mostrar quanto está marcando.
Rolagem {
    id: pagina
    property var dados: ({ativo: false, ligado: false, tamanho: "medio", canto: "superior-esquerdo", intervalo: "1", lhm: "",
                          tamanhos: [], cantos: [], intervalos: [], grupos: [], fontes: []})
    signal voltar()
    contentHeight: tudo.implicitHeight
    function opcoes(lista) { return lista.map(o => ({id: o[0], nome: o[1], detalhe: "", resumo: o[2] || "", problema: ""})) }
    function mudar(d) { ponte.enviar("MONITOR_MUDAR", d) }

    Timer {
        interval: 2000; repeat: true; triggeredOnStart: true
        running: pagina.visible
        onTriggered: ponte.enviar("MONITOR_VER", {})
    }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Row {
            spacing: 10
            Botao { objectName: "voltarApps"; texto: "‹ Apps"; tipo: "discreto"; onAcionado: pagina.voltar() }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Monitor do PC"
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
            }
        }

        Cartao {
            width: parent.width
            z: 2                    // as listas abertas ficam por cima dos cartões de baixo
            titulo: "Na tela"
            texto: "Textos por cima de tudo, num canto do monitor, como o MSI Afterburner. Não recebem cliques: só para ver. "
                   + "Em jogos, use a tela cheia sem bordas (borderless): na tela cheia exclusiva o Windows não deixa nada por cima."
            Chave {
                objectName: "monitorLigado"
                width: parent.width; destaque: "#4cc38a"
                rotulo: !pagina.dados.ligado ? "Desligado" : pagina.dados.ativo ? "Ligado" : "Ligado (abrindo...)"
                ligada: pagina.dados.ligado
                onMudar: (sim) => ponte.enviar("MONITOR_LIGAR", {ligar: sim})
            }
            Flow {
                width: parent.width
                spacing: 10
                Seletor {
                    objectName: "monitorCanto"
                    width: 220; rotulo: "Canto da tela"
                    opcoes: pagina.opcoes(pagina.dados.cantos)
                    atual: pagina.dados.canto
                    onEscolher: (id) => pagina.mudar({canto: id})
                }
                Seletor {
                    objectName: "monitorTamanho"
                    width: 160; rotulo: "Tamanho do texto"
                    opcoes: pagina.opcoes(pagina.dados.tamanhos)
                    atual: pagina.dados.tamanho
                    onEscolher: (id) => pagina.mudar({tamanho: id})
                }
                Seletor {
                    objectName: "monitorIntervalo"
                    width: 180; rotulo: "Atualizar a cada"
                    opcoes: pagina.opcoes(pagina.dados.intervalos)
                    atual: pagina.dados.intervalo
                    onEscolher: (id) => pagina.mudar({intervalo: id})
                }
            }
        }

        Repeater {
            model: pagina.dados.grupos.length          // e não a lista: os valores mudam a cada 2 s, e refazer os itens tiraria o foco do teclado
            delegate: Cartao {
                id: grupo
                required property int index
                readonly property var modelData: pagina.dados.grupos[index] || ({nome: "", itens: []})
                width: tudo.width
                titulo: modelData.nome
                espaco: 8
                Repeater {
                    model: grupo.modelData.itens.length
                    delegate: Item {
                        id: linha
                        required property int index
                        readonly property var modelData: grupo.modelData.itens[index] || ({id: "", nome: "", ligado: false, valor: "", aviso: ""})
                        width: grupo.width - 32; height: 26
                        Chave {
                            objectName: "item_" + linha.modelData.id
                            anchors { left: parent.left; right: valor.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            destaque: "#ffae42"
                            rotulo: linha.modelData.nome + (linha.modelData.aviso ? "  ·  " + linha.modelData.aviso : "")
                            ligada: linha.modelData.ligado
                            onMudar: (sim) => pagina.mudar({item: linha.modelData.id, ligar: sim})
                        }
                        Text {
                            id: valor
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            width: 170
                            horizontalAlignment: Text.AlignRight
                            elide: Text.ElideLeft
                            text: linha.modelData.valor || (linha.modelData.semFonte ? "sem leitura" : "—")
                            textFormat: Text.PlainText
                            color: linha.modelData.valor ? "#e8ebf0" : "#6f7686"
                            font { family: "Segoe UI"; pixelSize: 13; weight: linha.modelData.valor ? Font.DemiBold : Font.Normal }
                        }
                    }
                }
            }
        }

        Cartao {
            width: parent.width
            titulo: "De onde vêm os números"
            texto: "Tudo é lido neste PC e fica nele: o agente só conta estes números pelo modelo local (Local Only). "
                   + "Temperatura e voltagem do processador, coolers da placa-mãe, hotspot da placa e temperatura da RAM pedem o "
                   + "LibreHardwareMonitor aberto como administrador, com Options > Remote Web Server ligado. Prefira o IP 127.0.0.1: "
                   + "num IP da rede (192.168...), outros aparelhos da casa também conseguem ver os sensores. "
                   + "O FPS vem do PresentMon (Intel), na pasta _AgenteIA\\ferramentas, com o seu usuário no grupo "
                   + "\"Usuários de log de desempenho\" do Windows. Ele aparece com o monitor ligado e o jogo na janela da frente."
            Row {
                width: parent.width
                spacing: 10
                CampoLinha {
                    id: enderecoLhm
                    objectName: "monitorLhm"
                    width: parent.width - testarLhm.width - 10
                    rotulo: "Endereço dos sensores (LibreHardwareMonitor)"
                    dica: "http://127.0.0.1:8085"
                    valor: pagina.dados.lhm.replace(/\/?data\.json$/i, "")
                    onEnviado: (texto) => ponte.enviar("MONITOR_LHM", {lhm: texto})
                }
                Botao {
                    id: testarLhm
                    objectName: "monitorTestarLhm"
                    anchors.bottom: parent.bottom
                    texto: "Salvar e testar"
                    onAcionado: ponte.enviar("MONITOR_LHM", {lhm: enderecoLhm.texto.trim()})
                }
            }
            Repeater {
                model: pagina.dados.fontes
                delegate: Row {
                    id: fonte
                    required property var modelData
                    spacing: 10
                    Rectangle {
                        width: 8; height: 8; radius: 4
                        anchors.verticalCenter: parent.verticalCenter
                        color: fonte.modelData.ok ? "#4cc38a" : "#8a90a0"
                    }
                    Text {
                        text: fonte.modelData.nome + (fonte.modelData.detalhe ? ": " + fonte.modelData.detalhe : "")
                        textFormat: Text.PlainText
                        color: "#d8dbe2"
                        font { family: "Segoe UI"; pixelSize: 13 }
                    }
                }
            }
        }
    }
}
