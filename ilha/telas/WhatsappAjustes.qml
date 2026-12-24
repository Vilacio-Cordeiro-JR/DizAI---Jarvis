import QtQuick

// Os ajustes do WhatsApp da ilha, encerrar de verdade e apagar o login.
Item {
    id: pagina
    property var estado
    property bool certeza: false
    onVisibleChanged: certeza = false
    function importante(quem, sim) { ponte.enviar("WHATSAPP_IMPORTANTE", {quem: quem, sim: sim}) }
    function mudar(chave, sim) { ponte.enviar("WHATSAPP_AJUSTE", {chave: chave, sim: sim}) }

    Rolagem {
        anchors.fill: parent
        contentHeight: tudo.implicitHeight + 60
        Column {
            id: tudo
            width: Math.min(640, parent.width - 12)
            spacing: 12
            Text { text: "Ajustes"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
            Cartao {
                width: tudo.width
                titulo: "Avisos"
                texto: "O Jarvis só vê as notificações desta página: quem escreveu e o começo da mensagem. Ele diz só o nome, espera você sair de um jogo ou de uma chamada, e só lê o texto se você pedir."
                Chave { objectName: "ajuste_avisos"; width: parent.width; rotulo: "Avisar de mensagens novas"; destaque: "#4cc38a"; ligada: !!pagina.estado.avisos; onMudar: (sim) => pagina.mudar("avisos", sim) }
                Chave { objectName: "ajuste_voz"; width: parent.width; ativa: !!pagina.estado.avisos; rotulo: "Falar o aviso em voz alta"; destaque: "#4cc38a"; ligada: !!pagina.estado.voz; onMudar: (sim) => pagina.mudar("voz", sim) }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Com uma voz do Edge, o que é falado passa pela Microsoft. Por isso o nome e o texto só são ditos com a voz Faber."
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
            Cartao {
                width: tudo.width
                titulo: "Pessoas importantes"
                texto: "O Jarvis avisa delas primeiro, e de novo em 30 segundos se insistirem. Escreva como aparece no WhatsApp: “Ana” vale para “Ana Souza”. Serve também para o nome de um grupo."
                Flow {
                    width: parent.width; spacing: 8
                    visible: importantes.count > 0
                    Repeater {
                        id: importantes
                        model: pagina.estado.importantes || []
                        Botao { required property string modelData; objectName: "tirar_" + modelData; texto: modelData + "  ✕"; Accessible.name: "Tirar " + modelData; onAcionado: pagina.importante(modelData, false) }
                    }
                }
                Campo { objectName: "novaImportante"; width: parent.width; dica: "Escreva um nome e aperte Enter"; onEnviado: (texto) => pagina.importante(texto, true) }
                Text {
                    visible: recentes.count > 0
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Escreveram há pouco. Clique para marcar:"
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Flow {
                    width: parent.width; spacing: 8
                    visible: recentes.count > 0
                    Repeater {
                        id: recentes
                        model: pagina.estado.recentes || []
                        Botao { required property string modelData; objectName: "marcar_" + modelData; tipo: "discreto"; texto: "+ " + modelData; Accessible.name: "Marcar " + modelData; onAcionado: pagina.importante(modelData, true) }
                    }
                }
                Chave { objectName: "ajuste_soImportantes"; width: parent.width; ativa: !!pagina.estado.avisos && (importantes.count > 0 || !!pagina.estado.soImportantes); rotulo: "Avisar só das pessoas importantes"; destaque: "#4cc38a"; ligada: !!pagina.estado.soImportantes; onMudar: (sim) => pagina.mudar("soImportantes", sim) }
            }
            Cartao {
                width: tudo.width
                titulo: "A janela"
                Chave { objectName: "ajuste_esconderAoFechar"; width: parent.width; ativa: !!pagina.estado.avisos; rotulo: "Fechar só esconde, e continuo avisando"; destaque: "#4cc38a"; ligada: !!pagina.estado.esconderAoFechar; onMudar: (sim) => pagina.mudar("esconderAoFechar", sim) }
                Chave { objectName: "ajuste_iniciarJunto"; width: parent.width; rotulo: "Abrir escondido junto com o Jarvis"; destaque: "#4cc38a"; ligada: !!pagina.estado.iniciarJunto; onMudar: (sim) => pagina.mudar("iniciarJunto", sim) }
                Chave { objectName: "ajuste_proteger"; width: parent.width; rotulo: "Tirar esta janela das capturas de tela"; destaque: "#4cc38a"; ligada: !!pagina.estado.proteger; onMudar: (sim) => pagina.mudar("proteger", sim) }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Protegida, ela não sai em prints nem quando você transmite a tela. Sem isso, o Jarvis não captura a tela enquanto ela estiver aberta."
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Botao { objectName: "encerrar"; texto: "Encerrar o WhatsApp da ilha"; onAcionado: ponte.encerrar() }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Encerrado, ele não avisa mais nada até você abrir de novo. O login continua guardado."
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
            Cartao {
                width: tudo.width
                titulo: "Login"
                texto: "O login fica só neste PC. Apagar aqui não tira este PC da lista do celular: lá, use Aparelhos conectados."
                Row {
                    spacing: 8
                    Botao {
                        objectName: "apagarLogin"
                        texto: pagina.certeza ? "Sim, apagar deste PC" : "Sair e apagar o login deste PC"
                        destaque: "#f08a92"
                        tipo: pagina.certeza ? "principal" : "normal"
                        onAcionado: { if (pagina.certeza) ponte.enviar("WHATSAPP_APAGAR", {}); else pagina.certeza = true }
                    }
                    Botao { visible: pagina.certeza; tipo: "discreto"; texto: "Cancelar"; onAcionado: pagina.certeza = false }
                }
            }
        }
    }
}
