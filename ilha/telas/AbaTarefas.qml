import QtQuick

// A pilha de tarefas: o que está sendo feito, por quem, e o que espera. Clique numa tarefa para ver tudo.
Item {
    id: aba
    property var dados                         // {tarefas, trabalhando, destinos}
    property int vendo: 0                      // id da tarefa aberta
    readonly property bool temProntas: dados.tarefas.some(t => !aba.viva(t))

    function viva(t) { return t.estado === "trabalhando" || t.estado === "espera" || t.estado === "pausada" }
    function cor(t) {
        return t.estado === "trabalhando" ? "#e5a93b" : t.estado === "pronta" ? "#4cc38a"
             : t.estado === "falhou" ? "#f08a92" : "#8a90a0"
    }
    function situacao(t) {
        var e = {espera: "em espera", trabalhando: "trabalhando", pausada: "pausada", pronta: "pronta", falhou: "não deu certo", cancelada: "cancelada"}[t.estado]
        return [e, t.com, t.prioridade !== "normal" && viva(t) ? "prioridade " + t.prioridade : ""].filter(x => x).join(" · ")
    }

    Flow {
        id: linhaDestinos
        width: parent.width - (botaoLimpar.visible ? botaoLimpar.width + 8 : 0)
        spacing: 6
        Repeater {
            model: aba.dados.destinos
            delegate: Rectangle {
                id: destino
                required property var modelData
                width: rotuloDestino.implicitWidth + 30; height: 24; radius: 12
                color: "#14161b"
                Accessible.role: Accessible.StaticText
                Accessible.name: modelData.nome + (modelData.problema ? ": " + modelData.problema : ": disponível")
                Rectangle { x: 10; width: 6; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter; color: destino.modelData.problema ? "#5b6170" : "#4cc38a" }
                Text {
                    id: rotuloDestino
                    x: 22
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: destino.modelData.nome
                    color: destino.modelData.problema ? "#8a90a0" : "#d8dbe2"
                    font { family: "Segoe UI"; pixelSize: 12 }
                }
                MouseArea { id: areaDestino; anchors.fill: parent; hoverEnabled: true }
                onVisibleChanged: if (!visible) aba.motivo = ""
                Connections {
                    target: areaDestino
                    function onContainsMouseChanged() {
                        aba.motivo = areaDestino.containsMouse ? destino.modelData.nome + ": " + (destino.modelData.problema || "disponível" + (destino.modelData.detalhe ? ", " + destino.modelData.detalhe : "")) : ""
                    }
                }
            }
        }
    }
    property string motivo: ""
    Botao {
        id: botaoLimpar
        visible: aba.temProntas
        anchors.right: parent.right
        height: 26; tipo: "discreto"; texto: "Limpar prontas"
        onAcionado: ponte.enviar("TAREFAS_LIMPAR", {})
    }
    Text {
        id: linhaMotivo
        anchors { top: linhaDestinos.bottom; topMargin: 6 }
        width: parent.width; height: 16
        elide: Text.ElideRight; textFormat: Text.PlainText
        text: aba.motivo
        color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
    }

    ListView {
        id: lista
        anchors { top: linhaMotivo.bottom; topMargin: 4; bottom: parent.bottom; left: parent.left; right: parent.right }
        clip: true
        spacing: 6
        boundsBehavior: Flickable.StopAtBounds
        model: aba.dados.tarefas.length          // e não a lista: cada andamento novo a levaria de volta ao começo
        delegate: Rectangle {
            id: cartao
            required property int index
            readonly property var modelData: aba.dados.tarefas[index] || ({id: -1, titulo: "", estado: "", com: "", prioridade: "normal", andamento: "", resultado: "", descricao: ""})
            readonly property bool aberto: aba.vendo === modelData.id
            width: ListView.view.width
            height: coluna.implicitHeight + 20
            radius: 10
            color: area.containsMouse || aberto ? "#1c1f26" : "#14161b"
            Accessible.role: Accessible.Button
            Accessible.name: modelData.titulo + ", " + aba.situacao(modelData)
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: aba.vendo = cartao.aberto ? 0 : cartao.modelData.id
            }
            Rectangle {
                id: bolinha
                x: 12; y: 16; width: 8; height: 8; radius: 4
                color: aba.cor(cartao.modelData)
                SequentialAnimation on opacity {
                    running: cartao.modelData.estado === "trabalhando" && aba.visible
                    loops: Animation.Infinite
                    onStopped: bolinha.opacity = 1
                    NumberAnimation { to: 0.3; duration: 600 }
                    NumberAnimation { to: 1; duration: 600 }
                }
            }
            Column {
                id: coluna
                anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 30; rightMargin: 12; topMargin: 10 }
                spacing: 3
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: cartao.modelData.titulo
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
                }
                Text {
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    text: aba.situacao(cartao.modelData)
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Text {
                    visible: text !== ""
                    width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                    maximumLineCount: cartao.aberto ? 14 : 1
                    wrapMode: cartao.aberto ? Text.Wrap : Text.NoWrap
                    text: {
                        var t = cartao.modelData, r = t.resultado || t.andamento || (cartao.aberto ? t.descricao : "")
                        return cartao.aberto ? r : r.replace(/\s+/g, " ")
                    }
                    color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Row {
                    visible: cartao.aberto && aba.viva(cartao.modelData)
                    topPadding: 4
                    spacing: 6
                    Botao { height: 28; visible: cartao.modelData.estado !== "trabalhando" && cartao.modelData.prioridade !== "alta"; texto: "Fazer antes"; onAcionado: ponte.enviar("TAREFA_MUDAR", {id: cartao.modelData.id, acao: "alta"}) }
                    Botao { height: 28; visible: cartao.modelData.estado === "espera"; texto: "Pausar"; onAcionado: ponte.enviar("TAREFA_MUDAR", {id: cartao.modelData.id, acao: "pausar"}) }
                    Botao { height: 28; visible: cartao.modelData.estado === "pausada"; tipo: "principal"; texto: "Retomar"; onAcionado: ponte.enviar("TAREFA_MUDAR", {id: cartao.modelData.id, acao: "retomar"}) }
                    Botao { height: 28; tipo: "discreto"; texto: "Cancelar"; onAcionado: ponte.enviar("TAREFA_MUDAR", {id: cartao.modelData.id, acao: "cancelar"}) }
                }
            }
        }
        Text {
            visible: lista.count === 0
            anchors.centerIn: parent
            width: parent.width - 40
            horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            text: "Nenhuma tarefa. Peça algo demorado ao agente: ele trabalha aqui enquanto vocês continuam conversando."
            color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 13 }
        }
    }
}
