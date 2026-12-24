import QtQuick

// O que o Jarvis pode fazer com uma conta, e tirar a conta do app.
Item {
    id: pagina
    property var conta: ({id: "", endereco: "", jarvis: false, nuvem: false})
    property bool certeza: false
    onContaChanged: certeza = false
    onVisibleChanged: certeza = false

    EmailRolagem {
        anchors { fill: parent; rightMargin: -12 }          // a barra fina fica na margem
        contentHeight: coluna.implicitHeight
        clip: contentHeight > height
        Column {
            id: coluna
            width: pagina.width
            spacing: 14
            Text { width: parent.width; elide: Text.ElideMiddle; text: pagina.conta.endereco; textFormat: Text.PlainText; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
            Chave {
                objectName: "liberarJarvis"
                width: parent.width
                rotulo: "O Jarvis pode usar esta conta"
                ligada: pagina.conta.jarvis
                onMudar: (sim) => ponte.enviar("EMAIL_PERMITIR", {conta: pagina.conta.id, jarvis: sim})
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap
                text: "Ele passa a listar, ler e escrever rascunhos quando você pedir. Para enviar, marcar, arquivar ou mandar para a lixeira, ele mostra um cartão e espera o seu sim, toda vez."
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Chave {
                objectName: "liberarNuvem"
                width: parent.width
                ativa: pagina.conta.jarvis
                rotulo: "Modelos da nuvem podem ler o texto"
                ligada: pagina.conta.nuvem
                onMudar: (sim) => ponte.enviar("EMAIL_PERMITIR", {conta: pagina.conta.id, nuvem: sim})
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap
                text: "Desligado, o Gemini e a Groq só veem remetente e assunto quando você pede a lista. O texto fica para o modelo Local."
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Row {
                spacing: 8
                Botao {
                    texto: pagina.certeza ? "Sim, remover deste PC" : "Remover conta"
                    destaque: "#f08a92"
                    tipo: pagina.certeza ? "principal" : "normal"
                    onAcionado: { if (pagina.certeza) ponte.enviar("EMAIL_REMOVER", {conta: pagina.conta.id}); else pagina.certeza = true }
                }
                Botao { visible: pagina.certeza; tipo: "discreto"; texto: "Cancelar"; onAcionado: pagina.certeza = false }
            }
            Text {
                visible: pagina.certeza
                width: parent.width; wrapMode: Text.Wrap
                text: "A conta sai do app. Os e-mails continuam no serviço."
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
    }
}
