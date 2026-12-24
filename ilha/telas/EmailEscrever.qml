import QtQuick

// Escrever, responder ou continuar um rascunho (também os que o Jarvis preparou).
Item {
    id: pagina
    property var contas: []
    property string conta: ""
    property var rascunho: null                // o número, depois de salvo
    property var respondeA: null
    property string aviso: ""
    property bool ocupado: false
    property bool salvando: false              // até vir o número: um segundo clique criaria outro rascunho
    property bool estreita: false
    readonly property string assuntoAtual: assunto.texto.trim()
    readonly property string escrito: JSON.stringify([para.texto, cc.texto, assunto.texto, corpo.text])
    property string partida: escrito           // como estava ao abrir ou ao salvar
    property string mandado: ""                // o que foi no último pedido de salvar ou enviar
    readonly property bool digitado: escrito !== partida          // há algo que só existe aqui
    signal sair()

    function preparar(d) {
        rascunho = d.id || null; respondeA = d.respondeA || null; conta = d.conta; aviso = d.aviso || ""; ocupado = false; salvando = false
        para.valor = (d.para || []).join(", "); para.voltar()
        cc.valor = (d.cc || []).join(", "); cc.voltar()
        assunto.valor = d.assunto || ""; assunto.voltar()
        corpo.text = d.texto || ""
        incerto = d.estado === "incerto"
        partida = escrito
        tudo.contentY = 0
    }
    function encerrar() { partida = escrito }                       // saiu ou foi descartado: não há mais o que perder
    function guardado(id) { rascunho = id; partida = mandado; salvando = false }
    function pedir(acao) { mandado = escrito; ponte.enviar(acao, campos()) }
    function encurtar(t) { var n = Math.min(34, Math.floor((width - 60) / 8)); return !estreita || t.length <= n ? t : t.slice(0, n - 12) + "…" + t.slice(-11) }
    property bool incerto: false
    function campos() {
        // respondeA só na primeira vez: depois o rascunho já guarda a conversa
        return {id: rascunho, conta: conta, para: para.texto, cc: cc.texto, assunto: assunto.texto, texto: corpo.text, respondeA: rascunho ? null : respondeA}
    }

    EmailRolagem {
        id: tudo
        anchors { top: parent.top; left: parent.left; right: parent.right; rightMargin: -12; bottom: rodape.top; bottomMargin: 12 }      // a barra fina fica na margem
        contentWidth: pagina.width
        contentHeight: pagina.estreita ? Math.max(height, topo.height + 12 + Math.min(110, height)) : height          // janela baixa: os campos rolam
        interactive: contentHeight > height
        clip: contentHeight > height
        Column {
            id: topo
            width: parent.width
            spacing: 10
            z: 2
            Text {
                text: pagina.respondeA ? "Responder" : pagina.rascunho ? "Rascunho " + pagina.rascunho : "Novo e-mail"
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold }
            }
            Text {
                visible: pagina.aviso !== ""
                width: parent.width; wrapMode: Text.Wrap
                text: pagina.aviso; textFormat: Text.PlainText
                color: "#f0c24b"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Seletor {
                width: parent.width
                visible: pagina.contas.length > 1 && !pagina.respondeA
                rotulo: "Conta"
                alturaMaxima: pagina.estreita ? Math.max(52, Math.min(264, tudo.height - 86)) : 264
                opcoes: pagina.contas.map(c => ({id: c.id, nome: pagina.encurtar(c.endereco), detalhe: "", resumo: c.nome || "Enviar desta conta"}))
                atual: pagina.conta
                onEscolher: (id) => pagina.conta = id
            }
            CampoLinha { id: para; objectName: "para"; width: parent.width; rotulo: "Para" }
            CampoLinha { id: cc; width: parent.width; rotulo: "Cópia" }
            CampoLinha { id: assunto; objectName: "assunto"; width: parent.width; rotulo: "Assunto" }
        }
        Rectangle {
            id: caixaTexto
            y: topo.height + 12
            width: parent.width
            height: tudo.contentHeight - y
            radius: 10
            color: "#0f1115"
            border { width: 1; color: corpo.activeFocus ? "#5aa9ff" : "#2a2e38" }
            Rolagem {
                id: rolagem
                anchors { fill: parent; margins: 10 }
                contentHeight: Math.max(height, corpo.implicitHeight)
                TextEdit {
                    id: corpo
                    objectName: "corpo"
                    width: rolagem.width - 10
                    height: rolagem.contentHeight
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    activeFocusOnTab: true
                    selectByMouse: true
                    color: "#e8ebf0"; selectionColor: "#2b5d93"
                    font { family: "Segoe UI"; pixelSize: 14 }
                    Accessible.role: Accessible.EditableText
                    Accessible.name: "Texto do e-mail"
                    onActiveFocusChanged: if (activeFocus) tudo.mostrar(caixaTexto)
                    onCursorRectangleChanged: {
                        if (cursorRectangle.y < rolagem.contentY) rolagem.contentY = cursorRectangle.y
                        else if (cursorRectangle.y + cursorRectangle.height > rolagem.contentY + rolagem.height)
                            rolagem.contentY = cursorRectangle.y + cursorRectangle.height - rolagem.height
                    }
                }
            }
        }
    }
    Row {
        id: rodape
        anchors.bottom: parent.bottom
        spacing: 8
        Botao {
            objectName: "enviar"
            tipo: "principal"
            texto: pagina.ocupado ? "Enviando..." : pagina.incerto ? "Enviar de novo" : "Enviar"
            ativo: !pagina.ocupado && !pagina.salvando && para.texto.trim() !== "" && assunto.texto.trim() !== "" && corpo.text.trim() !== ""
            onAcionado: { pagina.ocupado = true; pagina.pedir("EMAIL_ENVIAR") }
        }
        Botao { objectName: "salvarRascunho"; texto: "Salvar"; Accessible.name: "Salvar rascunho"; ativo: !pagina.ocupado && !pagina.salvando; onAcionado: { pagina.salvando = true; pagina.pedir("EMAIL_REDIGIR") } }
        Botao {
            tipo: "discreto"; texto: "Descartar"; ativo: !pagina.ocupado && !pagina.salvando
            onAcionado: { if (pagina.rascunho) ponte.enviar("EMAIL_DESCARTAR", {id: pagina.rascunho}); pagina.encerrar(); pagina.sair() }
        }
    }
}
