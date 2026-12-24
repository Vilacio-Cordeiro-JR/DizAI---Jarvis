import QtQuick

// O calendário, na janela do app (AppCalendario.qml). O agente abre no dia pedido ("como está o meu dia?", "marca X sexta").
// dados = {ano, mes, eventos: [{id, titulo, dia, hora, duracao, local, lembrete}], dia, destaque, hoje}
Item {
    id: aba
    property var dados: ({ano: 2026, mes: 1, eventos: [], dia: "", destaque: null, hoje: ""})
    property string selecionado: dados.dia
    onDadosChanged: selecionado = dados.dia
    property var formulario: null              // o compromisso sendo marcado ({}) ou mudado ({id, ...})
    readonly property bool mexido: formulario !== null && form.mexido
    property int pedido: 0
    property bool gravando: false
    function escrever(e) { formulario = e; form.preencher(e, selecionado); form.focar() }
    function escolher(dia) { selecionado = dia; if (formulario) form.mudarDia(dia) }
    function respondido(d) {                   // false: não era o pedido desta janela
        if (!gravando || d.pedido !== pedido) return false
        gravando = false
        if (d.certo) formulario = null
        else form.erro = d.texto
        return true
    }
    function gravar() {
        if (gravando) return
        gravando = true; pedido++; form.erro = ""
        ponte.enviar("CALENDARIO_GRAVAR", Object.assign(form.valores(), {id: formulario.id || null, pedido: pedido}))
    }

    readonly property var nomesMes: ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
                                     "Setembro", "Outubro", "Novembro", "Dezembro"]
    readonly property var nomesDia: ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"]
    function iso(a, m, d) { return a + "-" + (m < 10 ? "0" : "") + m + "-" + (d < 10 ? "0" : "") + d }
    function doDia(dia) { return dados.eventos.filter(e => e.dia === dia) }
    function irPara(dia) { ponte.enviar("CALENDARIO_VER", {dia: dia}) }
    function mesVizinho(passo) {
        var m = dados.mes + passo, a = dados.ano
        if (m < 1) { m = 12; a-- } else if (m > 12) { m = 1; a++ }
        irPara(iso(a, m, 1))
    }
    readonly property int vazios: new Date(dados.ano, dados.mes - 1, 1).getDay()     // domingo primeiro
    readonly property int diasNoMes: new Date(dados.ano, dados.mes, 0).getDate()
    readonly property real celula: Math.floor(width / 7)
    // a altura cresce com a janela, deixando sempre lugar para o dia escolhido (6 semanas, para não pular entre os meses)
    readonly property real alturaCasa: Math.max(32, Math.min(celula, 72, Math.floor((height - (formulario ? 372 : 230)) / 6)))

    // cabeçalho
    Item {
        id: topo
        width: parent.width; height: 32
        Text {
            objectName: "mesDoCalendario"
            anchors { left: parent.left; leftMargin: 8; right: botoes.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            elide: Text.ElideRight
            text: aba.nomesMes[aba.dados.mes - 1] + " " + aba.dados.ano
            color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
        }
        Row {
            id: botoes
            anchors.right: parent.right
            spacing: 4
            Botao { height: 30; tipo: "discreto"; texto: "Hoje"; onAcionado: aba.irPara(aba.dados.hoje) }
            Botao { height: 30; width: 34; tipo: "discreto"; texto: "‹"; Accessible.name: "Mês anterior"; onAcionado: aba.mesVizinho(-1) }
            Botao { height: 30; width: 34; tipo: "discreto"; texto: "›"; Accessible.name: "Próximo mês"; onAcionado: aba.mesVizinho(1) }
        }
    }

    // dias da semana
    Row {
        id: semana
        anchors { top: topo.bottom; topMargin: 6 }
        Repeater {
            model: ["D", "S", "T", "Q", "Q", "S", "S"]
            delegate: Text {
                required property var modelData
                width: aba.celula; horizontalAlignment: Text.AlignHCenter
                text: modelData; color: "#7d8494"; font { family: "Segoe UI"; pixelSize: 11; weight: Font.DemiBold }
            }
        }
    }

    // o mês
    Grid {
        id: grade
        anchors { top: semana.bottom; topMargin: 4 }
        columns: 7
        Repeater {
            model: aba.vazios + aba.diasNoMes
            delegate: Rectangle {
                id: casa
                required property int index
                readonly property int numero: index - aba.vazios + 1
                readonly property string dia: numero > 0 ? aba.iso(aba.dados.ano, aba.dados.mes, numero) : ""
                readonly property var itens: numero > 0 ? aba.doDia(dia) : []
                readonly property bool escolhido: dia !== "" && dia === aba.selecionado
                readonly property bool ehHoje: dia !== "" && dia === aba.dados.hoje
                width: aba.celula; height: aba.alturaCasa; radius: 8
                color: numero < 1 ? "transparent" : escolhido ? "#2b3a52" : areaCasa.containsMouse ? "#1c1f26" : "transparent"
                border { width: ehHoje ? 1 : 0; color: "#5aa9ff" }
                Accessible.role: Accessible.Button
                Accessible.name: numero > 0 ? numero + " de " + aba.nomesMes[aba.dados.mes - 1] + (itens.length ? ", " + itens.length + " na agenda" : "") : ""
                Text {
                    id: numeroDaCasa
                    visible: casa.numero > 0
                    anchors { centerIn: parent; verticalCenterOffset: -3 }
                    text: casa.numero
                    color: casa.escolhido || casa.ehHoje ? "#e8ebf0" : "#c4c9d4"
                    font { family: "Segoe UI"; pixelSize: 13; weight: casa.ehHoje ? Font.DemiBold : Font.Normal }
                }
                Row {
                    anchors { horizontalCenter: parent.horizontalCenter; top: numeroDaCasa.bottom; topMargin: 1 }
                    spacing: 3
                    Repeater {
                        model: Math.min(casa.itens.length, 3)
                        delegate: Rectangle {
                            required property int index
                            width: 4; height: 4; radius: 2
                            color: casa.itens[index].lembrete ? "#e5a93b" : "#5aa9ff"
                        }
                    }
                }
                MouseArea {
                    id: areaCasa
                    anchors.fill: parent; enabled: casa.numero > 0
                    hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: aba.escolher(casa.dia)
                    onDoubleClicked: if (!aba.formulario) aba.escrever({})
                }
            }
        }
    }

    // o dia escolhido
    Rectangle {
        anchors { top: grade.bottom; topMargin: 8; bottom: parent.bottom; left: parent.left; right: parent.right }
        radius: 12; color: "#14161b"; border { width: 1; color: "#2a2e38" }
        readonly property var itens: aba.doDia(aba.selecionado)
        visible: !aba.formulario
        Botao {
            id: marcar
            objectName: "novoCompromisso"
            anchors { right: parent.right; top: parent.top; margins: 6 }
            height: 28; tipo: "principal"; texto: "Marcar"
            ativo: aba.selecionado !== ""
            Accessible.name: "Marcar compromisso neste dia"
            onAcionado: aba.escrever({})
        }
        Text {
            id: tituloDia
            x: 14; y: 10; width: marcar.x - 22
            elide: Text.ElideRight
            text: {
                if (!aba.selecionado) return ""
                var p = aba.selecionado.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2])
                return (aba.selecionado === aba.dados.hoje ? "Hoje, " : "") + aba.nomesDia[d.getDay()] + ", " + (+p[2]) + " de " + aba.nomesMes[+p[1] - 1].toLowerCase()
            }
            color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
        }
        Text {
            visible: parent.itens.length === 0
            anchors { top: tituloDia.bottom; topMargin: 8; left: tituloDia.left; right: tituloDia.right }
            wrapMode: Text.Wrap
            text: "Nada marcado. Clique em Marcar ou peça ao agente: “marca dentista às 3 da tarde”."
            color: "#7d8494"; font { family: "Segoe UI"; pixelSize: 12 }
        }
        ListView {
            objectName: "listaDoDia"
            anchors { top: marcar.bottom; topMargin: 6; bottom: parent.bottom; bottomMargin: 8; left: parent.left; right: parent.right; leftMargin: 8; rightMargin: 8 }
            clip: true
            spacing: 2
            model: parent.itens
            delegate: Rectangle {
                id: item
                required property var modelData
                width: ListView.view.width; height: 40; radius: 8
                color: modelData.id === aba.dados.destaque ? "#1f2a3a" : areaItem.containsMouse ? "#1c1f26" : "transparent"
                MouseArea {
                    id: areaItem
                    anchors.fill: parent; hoverEnabled: true
                    cursorShape: item.modelData.lembrete ? Qt.ArrowCursor : Qt.PointingHandCursor
                    onClicked: item.mudar()
                }
                function mudar() { if (!modelData.lembrete) aba.escrever(modelData) }
                objectName: "compromisso_" + modelData.id
                activeFocusOnTab: !modelData.lembrete
                border { width: activeFocus ? 2 : 0; color: "#d8dbe2" }
                Keys.onReturnPressed: mudar()
                Keys.onSpacePressed: mudar()
                Accessible.role: modelData.lembrete ? Accessible.StaticText : Accessible.Button
                Accessible.name: (modelData.lembrete ? "Lembrete " : "Mudar ") + modelData.titulo
                Rectangle { x: 8; width: 3; height: 26; radius: 1.5; anchors.verticalCenter: parent.verticalCenter; color: item.modelData.lembrete ? "#e5a93b" : "#5aa9ff" }
                Text {
                    x: 20; y: 4; width: parent.width - 60
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: item.modelData.titulo
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13 }
                }
                Text {
                    x: 20; y: 22; width: parent.width - 60
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: (item.modelData.hora || "o dia todo")
                          + (item.modelData.hora && item.modelData.duracao ? " · " + item.modelData.duracao + " min" : "")
                          + (item.modelData.local ? " · " + item.modelData.local : "")
                          + (item.modelData.lembrete ? " · lembrete" : "")
                    color: "#7d8494"; font { family: "Segoe UI"; pixelSize: 11 }
                }
                Botao {
                    visible: !item.modelData.lembrete
                    anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
                    height: 26; width: 30; tipo: "discreto"; texto: "×"
                    Accessible.name: "Apagar " + item.modelData.titulo
                    onAcionado: ponte.enviar("CALENDARIO_APAGAR", {id: item.modelData.id})
                }
            }
        }
    }

    CalendarioForm {
        id: form
        objectName: "formulario"
        visible: aba.formulario !== null
        anchors { top: grade.bottom; topMargin: 8; bottom: parent.bottom; left: parent.left; right: parent.right }
        gravando: aba.gravando
        onGravar: aba.gravar()
        onCancelar: aba.formulario = null
        onApagar: (id) => { ponte.enviar("CALENDARIO_APAGAR", {id: id}); aba.formulario = null }
    }
}
