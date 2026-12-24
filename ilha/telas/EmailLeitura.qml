import QtQuick

// Um e-mail aberto no app E-mail.
Item {
    id: pagina
    property var email: null
    property bool estreita: false
    property string endereco: ""               // a conta que recebeu
    readonly property string papel: email ? email.papel || "" : ""
    readonly property bool meu: papel === "enviados" || papel === "rascunhos" || papel === "saida"
    signal responder()
    readonly property bool junto: estreita && height - topo.height < 150          // janela baixa: o cabeçalho rola com o texto
    onEmailChanged: { corpo.contentY = 0; tudo.contentY = 0 }
    onJuntoChanged: { corpo.contentY = 0; tudo.contentY = 0 }

    Text {
        visible: !pagina.email
        anchors.centerIn: parent
        text: "Abrindo..."
        color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
    }
    EmailRolagem {
        id: tudo
        anchors { fill: parent; rightMargin: -12 }          // a barra fina fica na margem
        contentWidth: pagina.width
        contentHeight: pagina.junto ? topo.height + 12 + texto.implicitHeight : height
        interactive: pagina.junto
        clip: pagina.junto
        Column {
            id: topo
            visible: !!pagina.email
            width: parent.width
            spacing: 6
            Text {
                objectName: "assuntoAberto"
                width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                text: pagina.email ? pagina.email.assunto : ""; textFormat: Text.PlainText
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                text: !pagina.email ? "" : (pagina.email.deNome ? pagina.email.deNome + "  <" + pagina.email.de + ">" : pagina.email.de)
                textFormat: Text.PlainText
                color: "#c4c9d4"; font { family: "Segoe UI"; pixelSize: 13 }
            }
            Text {
                width: parent.width; elide: Text.ElideRight
                text: !pagina.email ? "" : (pagina.email.data ? Qt.formatDateTime(new Date(pagina.email.data), "dd/MM/yyyy hh:mm") + "  ·  " : "") + "para " + (pagina.meu ? pagina.email.para || "(sem destinatário)" : pagina.endereco)
                textFormat: Text.PlainText
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Text {
                visible: !!pagina.email && pagina.email.responderPara !== "" && pagina.email.responderPara.toLowerCase() !== pagina.email.de.toLowerCase()
                width: parent.width; wrapMode: Text.Wrap
                text: pagina.email ? "Atenção: a resposta vai para outro endereço, " + pagina.email.responderPara : ""; textFormat: Text.PlainText
                color: "#f0c24b"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Text {
                visible: pagina.papel === "spam"
                width: parent.width; wrapMode: Text.Wrap
                text: "Este e-mail está no Spam: desconfie dos anexos e do que ele pede."
                color: "#f0c24b"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Flow {
                width: parent.width; spacing: 6; topPadding: 4
                Botao { objectName: "responder"; visible: !pagina.meu; ativo: !!pagina.email && !pagina.email.abrindo; tipo: "principal"; texto: "Responder"; onAcionado: pagina.responder() }
                Botao { objectName: "arquivar"; visible: pagina.papel === "entrada"; texto: "Arquivar"; onAcionado: ponte.enviar("EMAIL_MOVER", {n: pagina.email.n, destino: "arquivo"}) }
                Botao { visible: pagina.papel !== "lixeira"; texto: "Lixeira"; onAcionado: ponte.enviar("EMAIL_MOVER", {n: pagina.email.n, destino: "lixeira"}) }
                Botao { visible: pagina.papel !== "rascunhos"; tipo: "discreto"; texto: "Marcar não lido"; onAcionado: ponte.enviar("EMAIL_MARCAR", {n: pagina.email.n, lido: false}) }
            }
            Flow {
                visible: !!pagina.email && pagina.email.anexos.length > 0
                width: parent.width; spacing: 6; topPadding: 4
                Repeater {
                    model: pagina.email ? pagina.email.anexos : []
                    delegate: Botao {
                        required property var modelData
                        width: Math.min(implicitWidth, topo.width)
                        texto: "Salvar " + modelData.nome + " (" + (modelData.bytes >= 1048576 ? (modelData.bytes / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(modelData.bytes / 1024)) + " KB") + ")"
                        onAcionado: ponte.enviar("EMAIL_ANEXO", {n: pagina.email.n, a: modelData.a})
                    }
                }
            }
            Rectangle { width: parent.width; height: 1; color: "#2a2e38" }
        }
        Rolagem {
            id: corpo
            visible: !!pagina.email
            y: topo.height + 12
            width: parent.width
            height: pagina.junto ? texto.implicitHeight : pagina.height - y
            interactive: !pagina.junto
            contentHeight: texto.implicitHeight
            TextEdit {
                id: texto
                objectName: "textoDoEmail"
                width: parent.width - 14
                readOnly: true; selectByMouse: true
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                text: !pagina.email ? "" : pagina.email.abrindo ? "Abrindo..." : (pagina.email.texto || "(sem texto)") + (pagina.email.cortado ? "\n\n[o resto não cabe aqui]" : "")
                color: "#d8dbe2"; selectionColor: "#2b5d93"
                font { family: "Segoe UI"; pixelSize: 14 }
                Accessible.role: Accessible.StaticText
                Accessible.name: text
            }
        }
    }
}
