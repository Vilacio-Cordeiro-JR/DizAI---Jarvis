import QtQuick

// Marcar ou mudar um compromisso, no lugar da lista do dia (AbaCalendario.qml). Quem entende o dia e a hora é o agente (model/apps/agenda.py):
// valem "15h", "3 da tarde", "amanhã". Clicar num dia do mês troca o dia daqui.
Rectangle {
    id: form
    property var compromisso: null             // o número do que está sendo mudado. null = um novo
    property string dia: ""
    property bool gravando: false
    property bool certeza: false
    property string erro: ""                   // por que não gravou
    onErroChanged: if (erro) Qt.callLater(() => rolagem.contentY = Math.max(0, rolagem.contentHeight - rolagem.height))
    readonly property bool mexido: [titulo, campoDia, hora, duracao, local, avisar].some(c => c.tocado && c.mudou)
    signal gravar()
    signal cancelar()
    signal apagar(var id)

    function br(iso) { var p = String(iso).split("-"); return p.length === 3 ? p[2] + "/" + p[1] + "/" + p[0] : iso }
    function preencher(e, diaEscolhido) {
        compromisso = e.id || null
        certeza = false; erro = ""
        var de = [[titulo, e.titulo], [hora, e.hora], [duracao, e.id ? e.duracao : 60], [local, e.local], [avisar, e.id ? e.aviso : 15]]
        for (var [campo, valor] of de) { campo.valor = valor === undefined || valor === null ? "" : String(valor); campo.voltar() }
        mudarDia(e.dia || diaEscolhido)
        rolagem.contentY = 0
    }
    function mudarDia(iso) { dia = iso; campoDia.valor = br(iso); campoDia.voltar() }
    function valores() { return {titulo: titulo.texto, dia: campoDia.texto, hora: hora.texto, duracao: duracao.texto, local: local.texto, aviso: avisar.texto} }
    function focar() { titulo.focar() }

    radius: 12; color: "#14161b"; border { width: 1; color: "#2a2e38" }
    Keys.onEscapePressed: cancelar()

    EmailRolagem {
        id: rolagem
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: botoes.top; margins: 12; bottomMargin: 8 }
        contentHeight: campos.implicitHeight
        Column {
            id: campos
            width: parent.width - 8
            spacing: 6
            CampoLinha { id: titulo; objectName: "cTitulo"; width: parent.width; dica: "Compromisso"; onEnviado: form.gravar() }
            Row {
                width: parent.width; spacing: 8
                CampoLinha { id: campoDia; objectName: "cDia"; width: (parent.width - 16) * 0.4; rotulo: "Dia"; onEnviado: form.gravar() }
                CampoLinha { id: hora; objectName: "cHora"; width: (parent.width - 16) * 0.3; rotulo: "Hora"; dica: "dia todo"; onEnviado: form.gravar() }
                CampoLinha { id: duracao; objectName: "cDuracao"; width: (parent.width - 16) * 0.3; rotulo: "Duração (min)"; ativo: hora.texto.trim() !== ""; onEnviado: form.gravar() }
            }
            Row {
                width: parent.width; spacing: 8
                CampoLinha { id: local; objectName: "cLocal"; width: (parent.width - 8) * 0.62; rotulo: "Local"; onEnviado: form.gravar() }
                CampoLinha { id: avisar; objectName: "cAviso"; width: (parent.width - 8) * 0.38; rotulo: "Avisar antes (min)"; ativo: hora.texto.trim() !== ""; onEnviado: form.gravar() }
            }
            Text {
                objectName: "erroDoCompromisso"
                visible: text !== ""
                width: parent.width; topPadding: 4; wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: form.erro
                color: "#f08a92"; font { family: "Segoe UI"; pixelSize: 13 }
                Accessible.role: Accessible.AlertMessage
                Accessible.name: text
            }
        }
    }
    Row {
        id: botoes
        anchors { right: parent.right; bottom: parent.bottom; margins: 10 }
        spacing: 6
        Botao { objectName: "cancelarCompromisso"; height: 30; tipo: "discreto"; texto: "Cancelar"; onAcionado: form.cancelar() }
        Botao { objectName: "gravarCompromisso"; height: 30; tipo: "principal"; ativo: !form.gravando; texto: form.gravando ? "Gravando…" : form.compromisso ? "Gravar" : "Marcar"; onAcionado: form.gravar() }
    }
    Botao {
        objectName: "apagarCompromisso"
        visible: form.compromisso !== null
        anchors { left: parent.left; bottom: parent.bottom; margins: 10 }
        height: 30; tipo: form.certeza ? "normal" : "discreto"; texto: form.certeza ? "Apagar mesmo?" : "Apagar"
        onAcionado: if (form.certeza) form.apagar(form.compromisso); else form.certeza = true
    }
}
