import QtQuick

// Ligar uma conta. A senha vai para o agente, que confere e guarda fechada pelo Windows.
Item {
    id: pagina
    property string tipo: "gmail"
    property bool estreita: false
    property bool ocupado: false
    readonly property bool digitado: [endereco, senha, app, imap, smtp, url, nome].some(c => c.texto !== "")
    property string codigo: ""                 // o que digitar na página da Microsoft
    property string paginaDoCodigo: ""
    readonly property var servicos: ({
        gmail: {nome: "Gmail", ajuda: "O Gmail pede uma senha de app: ligue a verificação em duas etapas na sua conta Google, crie a senha de app e cole aqui.", pagina: "https://myaccount.google.com/apppasswords"},
        microsoft: {nome: "Outlook", ajuda: "Outlook, Hotmail, Live e Microsoft 365. Você entra na página da Microsoft com um código, e o Jarvis nunca vê a sua senha. Antes, é preciso registrar um aplicativo seu na Microsoft (uma vez só) e colar o ID dele aqui. O passo a passo está na aba Guia do painel e no manual.", pagina: "https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"},
        yahoo: {nome: "Yahoo", ajuda: "O Yahoo pede uma senha de app, criada em Segurança da conta.", pagina: "https://login.yahoo.com/account/security"},
        icloud: {nome: "iCloud", ajuda: "O iCloud pede uma senha específica de app, criada na sua conta Apple.", pagina: "https://account.apple.com"},
        outro: {nome: "Outro", ajuda: "Qualquer serviço com IMAP e SMTP. Os nomes dos servidores ficam na ajuda do seu provedor.", pagina: ""},
        jarvis: {nome: "Domínio próprio", ajuda: "A caixa do Jarvis no Cloudflare (email_worker), para quem tem um domínio.", pagina: ""}
    })
    function limpar() { ocupado = false; codigo = ""; for (var c of [endereco, senha, app, imap, smtp, url, nome]) { c.texto = ""; c.tocado = false } }

    EmailRolagem {
        anchors.fill: parent
        contentHeight: tudo.implicitHeight + 40
        Column {
            id: tudo
            width: parent.width - 12
            spacing: 12
            Text { text: "Adicionar conta"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
            Flow {
                width: parent.width; spacing: 6
                Repeater {
                    model: Object.keys(pagina.servicos)
                    delegate: Botao {
                        required property var modelData
                        objectName: "servico_" + modelData
                        texto: pagina.servicos[modelData].nome
                        tipo: pagina.tipo === modelData ? "principal" : "normal"
                        ativo: !pagina.ocupado
                        onAcionado: pagina.tipo = modelData
                    }
                }
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap
                text: pagina.servicos[pagina.tipo].ajuda
                color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
            }
            Botao {
                visible: pagina.servicos[pagina.tipo].pagina !== ""
                texto: pagina.tipo === "microsoft" ? "Abrir a página de registro" : "Abrir a página da senha de app"
                onAcionado: Qt.openUrlExternally(pagina.servicos[pagina.tipo].pagina)
            }
            CampoLinha { id: endereco; objectName: "novoEndereco"; width: parent.width; visible: pagina.tipo !== "microsoft"; rotulo: "Endereço de e-mail"; ativo: !pagina.ocupado }
            CampoLinha { id: imap; width: parent.width; visible: pagina.tipo === "outro"; rotulo: "Servidor IMAP (porta 993)"; dica: "imap.exemplo.com"; ativo: !pagina.ocupado }
            CampoLinha { id: smtp; width: parent.width; visible: pagina.tipo === "outro"; rotulo: pagina.estreita ? "Servidor SMTP (porta 587, ou :465 no fim)" : "Servidor SMTP (para a porta 465, escreva :465 no fim; o padrão é 587)"; dica: "smtp.exemplo.com"; ativo: !pagina.ocupado }
            CampoLinha { id: url; width: parent.width; visible: pagina.tipo === "jarvis"; rotulo: "Endereço do Worker"; dica: "https://jarvis-email....workers.dev"; ativo: !pagina.ocupado }
            CampoLinha { id: senha; objectName: "novaSenha"; width: parent.width; visible: pagina.tipo !== "microsoft"; senha: true; rotulo: pagina.tipo === "jarvis" ? "Token" : pagina.tipo === "outro" ? "Senha" : "Senha de app"; ativo: !pagina.ocupado }
            CampoLinha { id: app; objectName: "idDoApp"; width: parent.width; visible: pagina.tipo === "microsoft"; rotulo: "ID do aplicativo (cliente)"; ativo: !pagina.ocupado }
            CampoLinha { id: nome; width: parent.width; rotulo: pagina.estreita ? "Seu nome para quem recebe (opcional)" : "Seu nome, como aparece para quem recebe (opcional)"; visible: pagina.tipo !== "microsoft" && pagina.tipo !== "jarvis"; ativo: !pagina.ocupado }
            Rectangle {
                visible: pagina.codigo !== ""
                width: parent.width; height: dentro.implicitHeight + 28
                radius: 12; color: "#0f1115"; border { width: 1; color: "#5aa9ff" }
                Column {
                    id: dentro
                    x: 14; y: 14; width: parent.width - 28; spacing: 10
                    Text { width: parent.width; wrapMode: Text.Wrap; text: "Abra a página da Microsoft, digite este código e entre na sua conta:"; color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 } }
                    TextEdit { objectName: "codigo"; readOnly: true; selectByMouse: true; text: pagina.codigo; color: "#e8ebf0"; font { family: "Consolas"; pixelSize: 24; weight: Font.DemiBold } }
                    Botao { tipo: "principal"; texto: "Abrir a página da Microsoft"; onAcionado: Qt.openUrlExternally(pagina.paginaDoCodigo) }
                }
            }
            Row {
                spacing: 8
                Botao {
                    objectName: "ligarConta"
                    tipo: "principal"
                    texto: pagina.codigo !== "" ? "Esperando você entrar..." : pagina.ocupado ? "Conferindo..." : "Ligar conta"
                    ativo: !pagina.ocupado
                    onAcionado: {
                        pagina.ocupado = true
                        if (pagina.tipo === "microsoft") return ponte.enviar("EMAIL_MICROSOFT", {app: app.texto.trim()})
                        var porta465 = /:465$/.test(smtp.texto.trim())
                        ponte.enviar("EMAIL_ADICIONAR", {tipo: pagina.tipo === "jarvis" ? "jarvis" : "imap", servico: pagina.tipo, endereco: endereco.texto.trim(), nome: nome.texto.trim(),
                            segredo: senha.texto, imap: imap.texto.trim(), smtp: smtp.texto.trim().replace(/:\d+$/, ""), portaSmtp: porta465 ? 465 : 587, url: url.texto.trim()})
                    }
                }
                Botao { visible: pagina.codigo !== ""; texto: "Cancelar"; onAcionado: { ponte.enviar("EMAIL_CANCELAR", {}); pagina.ocupado = false; pagina.codigo = "" } }
            }
            Text {
                width: parent.width; wrapMode: Text.Wrap
                text: "A conta começa sem permissão para o Jarvis. Você libera depois, nos ajustes dela."
                color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
    }
}
