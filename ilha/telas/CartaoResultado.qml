import QtQuick

// O que ficou pronto, dentro da conversa, logo abaixo da frase do agente: tarefa, mídia ou aviso.
// Só mostra o que veio na FALA. Os textos vêm de fora: nunca interpretar como HTML. Qualquer campo pode faltar.
Rectangle {
    id: cartao
    property string json: ""                   // o cartão como veio: {id, tipo, estado, titulo, linha, texto, imagem, botoes}
    property bool aberto: false                // quem guarda é o modelo da lista, que reaproveita e recria os itens
    property real alturaImagem: 170
    signal acionado(string acao, var dados)
    signal abrir(bool sim)
    signal focou(Item quem)                    // o teclado chegou a um botão: a lista rola até ele

    readonly property var dados: {
        try { return JSON.parse(json) || {} } catch (e) { return {} }
    }
    function campo(nome) { return dados[nome] ? String(dados[nome]) : "" }
    readonly property string estado: campo("estado")
    readonly property color cor: estado === "pronto" ? "#4cc38a" : estado === "falhou" ? "#f08a92" : estado === "esperando" ? "#e5a93b" : "#5aa9ff"
    readonly property string situacao: estado === "pronto" ? "Pronto" : estado === "falhou" ? "Não deu certo" : estado === "esperando" ? "Esperando você" : "Aviso"
    readonly property string titulo: campo("titulo") || situacao
    readonly property string texto: campo("texto").trim()
    // só arquivo deste PC: "file:////servidor/x" abriria uma pasta da rede
    readonly property string imagem: /^file:\/\/\/[^\/\\]/.test(campo("imagem")) && !/%2f|%5c/i.test(campo("imagem")) ? campo("imagem") : ""
    readonly property var botoes: Array.isArray(dados.botoes) ? dados.botoes.filter(b => b && b.texto && b.acao) : []
    readonly property bool longo: resumo.truncated

    implicitHeight: coluna.implicitHeight + 24
    radius: 12
    color: "#14161b"
    border { width: 1; color: "#2a2e37" }
    Accessible.role: Accessible.Grouping
    Accessible.name: situacao + (titulo !== situacao ? ": " + titulo : "") + (linha.text ? ", " + linha.text : "")

    Column {
        id: coluna
        x: 12; y: 12
        width: parent.width - 24
        spacing: 10

        Item {
            width: parent.width
            height: Math.max(sinal.height, nomes.implicitHeight)
            Rectangle {                        // a forma também diz o estado: círculo cheio, quadrado, anel, círculo com "i"
                id: sinal
                objectName: "cartaoSinal"
                width: 22; height: 22
                radius: cartao.estado === "falhou" ? 6 : 11
                color: cartao.estado === "esperando" ? "transparent" : cartao.cor
                border { width: 2; color: cartao.cor }
                Text {
                    anchors { centerIn: parent; verticalCenterOffset: cartao.estado === "esperando" ? -3 : 0 }      // as reticências ficam no pé da linha
                    text: cartao.estado === "pronto" ? "✓" : cartao.estado === "falhou" ? "✕" : cartao.estado === "esperando" ? "…" : "i"
                    color: cartao.estado === "esperando" ? cartao.cor : "#0b0c0f"
                    font { family: "Segoe UI"; pixelSize: 13; weight: Font.Bold }
                }
            }
            Column {
                id: nomes
                anchors { left: sinal.right; leftMargin: 10; right: parent.right }
                y: Math.max(0, (sinal.height - implicitHeight) / 2)
                spacing: 1
                Text {
                    objectName: "cartaoTitulo"
                    width: parent.width
                    text: cartao.titulo
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    color: "#e8ebf0"
                    font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                }
                Text {
                    id: linha
                    objectName: "cartaoLinha"
                    visible: text !== ""
                    width: parent.width
                    text: cartao.campo("linha")
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    color: "#a3a9b8"
                    font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
        }

        Rectangle {                            // altura fixa desde o começo: a conversa não pula quando a figura carrega
            objectName: "cartaoPalco"
            visible: cartao.imagem !== "" && figura.status !== Image.Error
            width: parent.width; height: cartao.alturaImagem
            radius: 8
            color: "#0b0c0f"
            Image {
                id: figura
                objectName: "cartaoImagem"
                anchors.centerIn: parent
                width: Math.min(implicitWidth, parent.width - 12)
                height: Math.min(implicitHeight, parent.height - 12)
                source: cartao.imagem
                sourceSize { width: 1024; height: 1024 }
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                cache: false                   // a versão final pode ter o nome de arquivo da prévia
                Accessible.role: Accessible.Graphic
                Accessible.name: "Imagem: " + cartao.titulo
            }
        }

        Column {
            visible: cartao.texto !== ""
            width: parent.width
            spacing: 2
            Text {                             // também mede: "truncated" diz se passa das 5 linhas
                id: resumo
                objectName: "cartaoResumo"
                visible: cartao.longo && !cartao.aberto
                width: parent.width
                text: cartao.texto
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 5
                elide: Text.ElideRight
                color: "#d8dbe2"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            TextEdit {
                objectName: "cartaoTexto"
                visible: !cartao.longo || cartao.aberto
                width: parent.width
                text: !cartao.longo || cartao.aberto ? cartao.texto : ""
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                readOnly: true
                selectByMouse: true
                selectionColor: "#5aa9ff"
                color: "#d8dbe2"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            Botao {
                objectName: "cartaoVerTudo"
                visible: cartao.longo
                x: -14                         // o rótulo alinhado com o texto
                height: 28; tipo: "discreto"
                texto: cartao.aberto ? "Ver menos" : "Ver tudo"
                Accessible.name: texto + ": " + cartao.titulo
                Accessible.onPressAction: acionado()
                Keys.onEnterPressed: acionado()
                onActiveFocusChanged: if (activeFocus) cartao.focou(this)
                onAcionado: cartao.abrir(!cartao.aberto)
            }
        }

        Flow {
            id: fila
            visible: cartao.botoes.length > 0
            width: parent.width
            spacing: 8
            Repeater {
                model: cartao.botoes
                delegate: Botao {
                    required property int index
                    required property var modelData
                    objectName: "cartaoBotao" + index
                    width: Math.min(implicitWidth, fila.width)
                    height: 32
                    tipo: index === 0 && cartao.estado !== "falhou" ? "principal" : "normal"
                    destaque: cartao.cor
                    texto: String(modelData.texto)
                    Accessible.onPressAction: acionado()
                    Keys.onEnterPressed: acionado()
                    onActiveFocusChanged: if (activeFocus) cartao.focou(this)
                    onAcionado: cartao.acionado(String(modelData.acao), modelData.dados || {})
                }
            }
        }
    }
}
