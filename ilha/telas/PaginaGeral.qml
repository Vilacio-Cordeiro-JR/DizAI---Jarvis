import QtQuick

// Ilha, servidor e chats do agente.
Rolagem {
    id: pagina
    property var geral
    readonly property bool solto: geral.estado === "desconectado"
    contentHeight: tudo.implicitHeight

    function conectar() {
        ponte.enviar("CONECTAR", {host: host.texto, porta: porta.texto, nome: nome.texto, chave: chave.tocado ? chave.texto : null})
        chave.voltar()
    }

    component Celula: Text {
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideRight
        textFormat: Text.PlainText
        color: "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: 13 }
    }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Cartao {
            width: parent.width
            z: 3
            titulo: "Voz do agente"
            texto: "A voz com que o agente fala. Antonio, Francisca e Thalita são as vozes do Microsoft Edge: naturais, mas precisam de internet, e o texto falado passa pela Microsoft. Sem internet, a fala sai com a Faber, a voz local."
            Seletor {
                objectName: "seletorVoz"
                width: parent.width
                rotulo: "Voz do agente"
                opcoes: pagina.geral.vozes || []
                atual: pagina.geral.fala || "antonio"
                cores: ({faber: "#8a90a0", antonio: "#5aa9ff", francisca: "#f08ab8", thalita: "#a78bfa"})
                onEscolher: (id) => ponte.enviar("VOZ_FALA", {voz: id})
            }
        }
        Cartao {
            width: parent.width
            titulo: "Ilha"
            texto: "A janela no topo do monitor, onde você conversa com o agente e responde aos pedidos de permissão."
            Chave {
                objectName: "chaveIlha"
                width: parent.width
                destaque: "#5aa9ff"
                rotulo: "Mostrar a ilha"
                ligada: pagina.geral.ilha
                onMudar: (sim) => ponte.enviar("ILHA", {ligar: sim})
            }
        }

        Cartao {
            width: parent.width
            titulo: "Servidor"
            texto: "Para usar o agente de fora deste PC. Aqui dentro, a ilha basta."
            Grid {
                id: grade
                readonly property real metade: (width - 12) / 2
                width: parent.width
                columns: 2
                columnSpacing: 12; rowSpacing: 10
                CampoLinha { id: host; width: grade.metade; rotulo: "Endereço"; valor: pagina.geral.host; ativo: pagina.solto }
                CampoLinha { id: porta; width: grade.metade; rotulo: "Porta"; valor: pagina.geral.porta; ativo: pagina.solto }
                CampoLinha { id: nome; width: grade.metade; rotulo: "Nome do agente"; valor: pagina.geral.nome; ativo: pagina.solto }
                CampoLinha {
                    id: chave
                    width: grade.metade
                    rotulo: "API key"
                    senha: true
                    dica: pagina.geral.temChave && !tocado ? "Guardada" : "Nenhuma"
                    ativo: pagina.solto
                }
            }
            Item {
                width: parent.width; height: 34
                Chave {
                    width: parent.width - botaoServidor.width - 12
                    anchors.verticalCenter: parent.verticalCenter
                    destaque: "#5aa9ff"
                    rotulo: "Em grupos, responder a todas as mensagens, mesmo sem @menção"
                    ligada: pagina.geral.grupo === "todas"
                    onMudar: (sim) => ponte.enviar("GRUPO", {valor: sim ? "todas" : "mencao"})
                }
                Botao {
                    id: botaoServidor
                    objectName: "botaoServidor"
                    anchors.right: parent.right
                    texto: pagina.solto ? "Conectar" : "Desconectar"
                    tipo: pagina.solto ? "principal" : "normal"
                    onAcionado: pagina.solto ? pagina.conectar() : ponte.enviar("DESCONECTAR", {})
                }
            }
        }

        Cartao {
            width: parent.width
            titulo: "Chats do agente"
            texto: pagina.geral.recebidas + " recebidas, " + pagina.geral.respondidas + " respondidas desde que o agente abriu."
            espaco: 0
            Text {
                visible: !pagina.geral.chats.length
                text: pagina.solto ? "Conecte ao servidor para ver os chats." : "Nenhum chat ainda."
                color: "#a3a9b8"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            Repeater {
                model: pagina.geral.chats
                delegate: Item {
                    id: linhaChat
                    required property var modelData
                    width: parent ? parent.width : 0; height: 34
                    Rectangle { width: parent.width; height: 1; color: "#23262e" }
                    Celula { width: 56; text: linhaChat.modelData.id }
                    Celula { x: 60; width: parent.width * 0.3; text: linhaChat.modelData.nome || "Sem nome"; color: "#e8ebf0" }
                    Celula { x: 72 + parent.width * 0.3; width: parent.width - x; text: linhaChat.modelData.membros }
                }
            }
            Botao { visible: !pagina.solto; texto: "Atualizar"; tipo: "discreto"; onAcionado: ponte.enviar("CHATS", {}) }
        }
    }
}
