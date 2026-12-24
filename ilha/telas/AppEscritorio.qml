import QtQuick
import QtQuick.Window

// O Escritório: a sala da equipe de agentes, ao lado do painel da ilha. Só mostra o que controller/escritorio.py manda; o único botão que
// muda algo é "Parar tudo". Fechar a janela não para ninguém. A sala é desenhada em pixels de 3x3, sem imagens.
Window {
    id: raiz
    title: "Escritório"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
    color: "transparent"
    visible: false
    width: 482
    height: 382

    property var estado: ({ativa: false, titulo: "", posicao: "esquerda", equipe: []})
    property bool recebeu: false
    property int larguraDoApp: 0                       // um app cobre o painel da ilha: a sala fica ao lado dele
    property int escolhida: 0                          // a mesa que o detalhe mostra
    property var gente: []                             // quem está na sala: {mesa, id, x, y, alvo, saindo}
    property int passo: 0
    property real agora: Date.now() / 1000
    property bool parada: false                        // o Windows está sem animações: ninguém anda nem pisca
    readonly property var cores: ({andando: "#8a90a0", chegando: "#8a90a0", trabalhando: "#4cc38a", esperando: "#f2b45a", cota: "#b48cf2", fora: "#b48cf2",
                                   pronto: "#5aa9ff", erro: "#f0706c", parado: "#8a90a0"})
    readonly property var nomes: ({claude: "Claude", gemini: "Gemini", groq: "Groq", local: "modelo local"})
    readonly property var mesas: [[68, 34], [20, 64], [68, 64], [116, 64]]
    readonly property var roupas: [["#e0956a", "#3b2a20"], ["#5aa9ff", "#22160f"], ["#4cc38a", "#8a4b22"], ["#c58af0", "#d9b45b"]]
    readonly property var boneco: ["..HHHHHH..", ".HHHHHHHH.", ".HSSSSSSH.", ".HSESSESH.", ".SSSSSSSS.", "..SSSSSS..", ".CCCCCCCC.", "CCCCCCCCCC", "SCCCCCCCCS", ".CCCCCCCC."]
    readonly property var atual: naMesa(escolhida)
    readonly property bool andando: gente.some(a => a.alvo.length > 0)
    readonly property bool mexendo: !parada && visible && (andando || estado.ativa && estado.equipe.some(m => m.estado === "trabalhando" || m.estado === "esperando"))

    function naMesa(i) { return estado.equipe.find(m => m.mesa === i) || null }
    function mil(n) { return n < 1000 ? "" + n : n < 10000 ? (n / 1000).toFixed(1).replace(".", ",") + " mil" : Math.round(n / 1000) + " mil" }
    function falta(ate) { var s = Math.max(0, Math.ceil(ate - agora)); return s > 90 ? Math.ceil(s / 60) + " min" : s + " s" }

    readonly property string resumo: {
        if (!estado.ativa) return gente.length ? "Equipe encerrada" : "Ninguém trabalhando"
        var na = estado.equipe.filter(m => m.mesa >= 0), conta = e => na.filter(m => m.estado === e).length, t = []
        if (conta("esperando")) t.push(conta("esperando") + " esperando você")
        if (conta("trabalhando")) t.push(conta("trabalhando") + " trabalhando")
        if (conta("cota")) t.push(conta("cota") + " na cota")
        if (conta("fora")) t.push(conta("fora") + " sem resposta")
        if (conta("pronto")) t.push(conta("pronto") + (conta("pronto") > 1 ? " prontos" : " pronto"))
        return t.join(", ") || "Equipe em movimento"
    }
    readonly property string detalhe: {
        var m = atual
        if (!m) return "Mesa livre"
        var faz = m.estado === "esperando" ? "esperando a sua permissão, na ilha"
            : m.estado === "cota" ? "aguardando a cota do plano grátis, faltam " + falta(m.ateCota)
            : m.estado === "fora" ? "esperando " + (m.provedor === "groq" ? "a Groq" : "o Gemini") + " responder, tenta de novo em " + falta(m.ateCota)
            : m.estado === "chegando" ? (m.acao || "chegando")
            : m.estado === "pronto" ? (m.mesa ? "terminou a parte dele" : "juntou os resultados")
            : m.estado === "erro" ? "não terminou: " + m.motivo
            : m.estado === "parado" ? (m.motivo || "parou")
            : m.acao || (m.mesa ? "pensando" : "divide a tarefa e junta os resultados")
        return m.nome + ": " + faz
    }
    readonly property string gasto: {
        var m = atual
        if (!m) return ""
        if (m.aviso) return m.aviso + (m.maxTokens ? " · " + mil(m.tokens) + " de " + mil(m.maxTokens) : "")
        return nomes[m.provedor] + (m.mesa ? (m.modo === "mexer" ? ", mexe com permissão" : ", só lê") : ", chefe")
            + (m.maxTokens ? " · " + mil(m.tokens) + " de " + mil(m.maxTokens) + " tokens" : "")
    }

    function aplicar(d) {
        var jaTinha = gente.slice(), nova = []
        for (var m of d.equipe) {
            if (m.mesa < 0 || !d.ativa) continue
            var s = [mesas[m.mesa][0] + 4, mesas[m.mesa][1] - 9], a = jaTinha.find(g => g.id === m.id && !g.saindo)
            if (a) nova.push(a)
            else if (!recebeu && m.estado !== "chegando" || parada) nova.push({mesa: m.mesa, id: m.id, x: s[0], y: s[1], alvo: []})      // já estava trabalhando
            else nova.push({mesa: m.mesa, id: m.id, x: 7, y: 22, alvo: [[7, 44], [s[0], 44], s]})
        }
        var saem = jaTinha.filter(g => nova.indexOf(g) < 0)
        if (saem.length && !parada) {
            for (var g of saem) if (!g.saindo) { g.saindo = true; g.alvo = [[g.x, 44], [7, 44], [7, 22]] }
            nova = nova.concat(saem)
        }
        if (d.ativa && !estado.ativa) escolhida = 0
        recebeu = true
        estado = d
        gente = nova
        tela.requestPaint()
    }
    function andar() {
        var parou = false
        for (var a of gente) {
            if (!a.alvo.length) continue
            var v = 1.1, t = a.alvo[0]
            a.x += Math.max(-v, Math.min(v, t[0] - a.x)); a.y += Math.max(-v, Math.min(v, t[1] - a.y))
            if (Math.abs(t[0] - a.x) < 0.1 && Math.abs(t[1] - a.y) < 0.1) { a.alvo.shift(); parou = parou || !a.alvo.length }
        }
        if (parou) gente = gente.filter(a => !(a.saindo && !a.alvo.length))
    }
    // ao lado do painel da ilha (a mesma conta de Ilha.qml): à direita dele, ou à esquerda com a ilha na direita
    function posicionar() {
        var a = ponte.areaLivre(), l = Math.max(larguraDoApp - 14, Math.min(490, a.width - 28)), direita = estado.posicao === "direita"
        var lado = estado.posicao === "centro" ? 0.5 : direita ? 1 : 0
        var painel = 14 + Math.floor((a.width - 28 - l) * lado)
        var x0 = direita ? painel - 8 - width : painel + l + 8
        x = a.x + Math.max(0, Math.min(a.width - width, x0))
        var metade = Math.floor(a.height / 2)               // a metade de baixo da tela é de outras janelas
        height = Math.max(340, Math.min(382, metade))
        y = a.y + Math.max(0, Math.min(6, metade - height))
    }
    onVisibleChanged: if (visible) posicionar()
    Component.onCompleted: { parada = ponte.semAnimacao(); posicionar() }

    Connections {
        target: ponte
        function onRecebido(acao, d) {
            if (acao === "ESCRITORIO") {
                var mudouDeLado = d.posicao !== raiz.estado.posicao
                raiz.aplicar(d)
                if (mudouDeLado) raiz.posicionar()
            } else if (acao === "ESCRITORIO_FECHAR") raiz.close()
            else if (acao === "ILHA_APP") { raiz.larguraDoApp = d.largura; raiz.posicionar() }
            else if (acao === "FRENTE" && d.app === "escritorio") { raiz.raise(); raiz.requestActivate() }
        }
    }
    // só gira com alguém se mexendo: andando é mais rápido, digitando basta trocar o quadro
    Timer {
        objectName: "relogioDaSala"
        running: raiz.mexendo
        repeat: true
        interval: raiz.andando ? 33 : 180
        property int voltas: 0
        onTriggered: {
            raiz.andar()
            if (!raiz.andando || ++voltas % 5 === 0) raiz.passo++
            tela.requestPaint()
        }
    }
    Timer { running: raiz.visible && !!raiz.atual && (raiz.atual.estado === "cota" || raiz.atual.estado === "fora"); interval: 1000; repeat: true; triggeredOnStart: true; onTriggered: raiz.agora = Date.now() / 1000 }

    Rectangle {
        anchors.fill: parent
        radius: 20
        color: "#0b0c0f"
        border { width: 1; color: "#24262b" }
        focus: true
        Keys.onEscapePressed: raiz.close()
        Accessible.role: Accessible.Pane
        Accessible.name: "Escritório: " + raiz.resumo

        Item {
            id: topo
            width: parent.width; height: 46
            DragHandler { target: null; onActiveChanged: if (active) raiz.startSystemMove() }
            Text {
                id: nomeDaSala
                x: 16
                anchors.verticalCenter: parent.verticalCenter
                text: "Escritório"
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
            }
            Text {
                objectName: "resumo"
                anchors { left: nomeDaSala.right; leftMargin: 10; right: parar.visible ? parar.left : fecharSala.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                text: raiz.resumo
                elide: Text.ElideRight
                color: "#a3a9b6"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
            Rectangle {
                id: parar
                objectName: "pararTudo"
                visible: raiz.estado.ativa
                function acionar() { ponte.enviar("ESCRITORIO_PARAR", {}) }
                anchors { right: fecharSala.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                width: textoParar.implicitWidth + 24; height: 32; radius: 9
                color: areaParar.containsMouse ? "#4a2a2a" : "#3a2222"
                activeFocusOnTab: true
                border.width: activeFocus ? 2 : 0
                border.color: "#d8dbe2"
                Keys.onSpacePressed: acionar()
                Keys.onReturnPressed: acionar()
                Accessible.role: Accessible.Button
                Accessible.name: "Parar tudo"
                Text { id: textoParar; anchors.centerIn: parent; text: "Parar tudo"; color: "#ffb3ae"; font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold } }
                MouseArea { id: areaParar; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: parar.acionar() }
            }
            Botao {
                id: fecharSala
                objectName: "fecharSala"
                anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                width: 36; height: 36
                tipo: "discreto"
                texto: "✕"
                Accessible.name: "Fechar o escritório"
                onAcionado: raiz.close()
            }
        }

        Canvas {
            id: tela
            objectName: "sala"
            x: 1; y: 46
            width: 480; height: raiz.height - 130          // numa tela baixa, o que falta sai do chão
            Accessible.role: Accessible.Graphic
            Accessible.name: "Sala em pixel-art com uma mesa para cada agente"
            onPaint: {
                var c = getContext("2d")
                c.setTransform(3, 0, 0, 3, 0, 0)
                desenhar(c, raiz.parada ? 0 : raiz.passo)
            }
            function desenhar(c, q) {
                function p(cor, x, y, w, h) { c.fillStyle = cor; c.fillRect(Math.round(x), Math.round(y), w, h) }
                var x, y, i, k, a
                // parede, chão, porta, janela
                p("#39435c", 0, 0, 160, 32); p("#2b3347", 0, 30, 160, 2)
                for (y = 32; y < 84; y += 6) for (x = 0; x < 160; x += 12) p((x / 12 + (y - 32) / 6) % 2 ? "#8c6547" : "#96704f", x, y, 12, 6)
                p("#241a14", 3, 9, 16, 23); p("#5d4030", 5, 11, 12, 21); p("#e6c06a", 14, 21, 2, 2)
                p("#dfe4ee", 25, 5, 30, 19); p("#16213f", 27, 7, 26, 15); p("#dfe4ee", 39, 7, 2, 15)
                var estrelas = [[30, 10], [35, 16], [45, 9], [49, 14], [33, 19]]
                for (i = 0; i < 5; i++) p((q + i * 3) % 14 ? "#f5efc6" : "#5b688f", estrelas[i][0], estrelas[i][1], 1, 1)
                // quadro: uma linha para cada agente, verde quando ele termina
                p("#c7ccd6", 63, 4, 38, 20); p("#f4f6fa", 65, 6, 34, 16)
                var linhas = [1, 2, 3].map(i => raiz.naMesa(i)).filter(m => m)
                for (i = 0; i < 3; i++) {
                    var pronto = linhas[i] && linhas[i].estado === "pronto"
                    p(pronto ? "#2f9d6c" : "#cfd5e0", 73, 8 + i * 5, 22, 2); p(pronto ? "#2f9d6c" : linhas[i] ? "#e0956a" : "#cfd5e0", 68, 8 + i * 5, 2, 2)
                }
                // cafeteira, rack e planta
                p("#5d4030", 108, 20, 18, 12); p("#7a563f", 107, 19, 20, 2); p("#c7ccd6", 110, 11, 7, 8); p("#1b1e25", 111, 14, 5, 4); p("#f4f6fa", 120, 16, 3, 3)
                p("#14161b", 137, 5, 18, 28); p("#262a33", 139, 7, 14, 24)
                var vivo = raiz.estado.ativa && raiz.estado.equipe.some(m => m.estado === "trabalhando")
                for (i = 0; i < 5; i++) { p("#14161b", 140, 9 + i * 4, 12, 3); for (k = 0; k < 3; k++) p(vivo && (q + i * 2 + k) % 4 ? "#4cc38a" : "#3b4250", 141 + k * 3, 10 + i * 4, 1, 1) }
                p("#a34a3a", 148, 70, 8, 7); p("#3f8f5a", 146, 62, 12, 8); p("#57b377", 149, 59, 5, 6)
                // mesas e gente, de trás para a frente
                var itens = raiz.mesas.map((m, i) => ({z: m[1] + 12, f: () => mesa(p, m[0], m[1], i, q)}))
                    .concat(raiz.gente.map(a => ({z: a.y + 13, f: () => pessoa(p, a, q)})))
                itens.sort((a, b) => a.z - b.z).forEach(o => o.f())
                // nomes e balões, em pixels da tela
                c.setTransform(1, 0, 0, 1, 0, 0)
                c.font = "600 12px 'Segoe UI'"; c.textAlign = "center"; c.fillStyle = "#ffffff"
                for (i = 0; i < 4; i++) { var dono = raiz.naMesa(i); if (dono && raiz.estado.ativa) c.fillText(dono.nome, (raiz.mesas[i][0] + 11) * 3, (raiz.mesas[i][1] + 8.4) * 3) }
                for (a of raiz.gente) balao(c, a, q)
            }
            function estadoDe(a) { var m = raiz.estado.equipe.find(m => m.id === a.id); return a.alvo.length ? "andando" : m ? m.estado : "parado" }
            function mesa(p, x, y, i, q) {
                var a = raiz.gente.find(a => a.mesa === i && !a.alvo.length), ligada = a && estadoDe(a) === "trabalhando"
                p("#4a3226", x - 2, y, 30, 3); p("#6b4a38", x - 2, y + 3, 30, 8); p("#3a271e", x, y + 11, 2, 2); p("#3a271e", x + 24, y + 11, 2, 2)
                p("#1b1e25", x + 16, y - 8, 11, 8); p(ligada ? (q % 3 ? "#7fd6ff" : "#5ab4e0") : "#343a46", x + 17, y - 7, 9, 5); p("#1b1e25", x + 20, y, 3, 1)
                p("#d5d8de", x + 3, y, 11, 1)
            }
            function pessoa(p, a, q) {
                var camisa = raiz.roupas[a.mesa][0], e = estadoDe(a), anda = e === "andando"
                var cor = {H: raiz.roupas[a.mesa][1], S: "#f0c39d", E: "#22242a", C: camisa}, y = a.y + (anda && q % 2 ? -1 : 0)
                raiz.boneco.forEach((l, j) => { for (var i = 0; i < l.length; i++) if (cor[l[i]]) p(cor[l[i]], Math.round(a.x) + i, Math.round(y) + j, 1, 1) })
                if (anda) { var d = q % 2; p("#2b3347", a.x + 2, y + 10, 2, d ? 2 : 3); p("#2b3347", a.x + 6, y + 10, 2, d ? 3 : 2) }
                else if (e === "trabalhando") { p("#f0c39d", a.x + 1, a.y + 8 + q % 2, 2, 1); p("#f0c39d", a.x + 6, a.y + 9 - q % 2, 2, 1) }
                else if (e === "esperando") { p(camisa, a.x - 1, a.y + 2, 2, 6); p("#f0c39d", a.x - 1, a.y, 2, 2) }
            }
            function balao(c, a, q) {
                var e = estadoDe(a)
                if (["esperando", "pronto", "cota", "fora", "erro"].indexOf(e) < 0) return
                var x = Math.round((a.x + 14) * 3), y = Math.round((a.y - 1) * 3) + (e !== "esperando" || q % 4 < 2 ? 0 : -2)
                function r(dx, dy, w, h) { c.fillRect(x + dx, y + dy, w, h) }
                c.fillStyle = raiz.cores[e]; r(-10, -12, 20, 20); r(-10, 8, 5, 5)
                c.fillStyle = "#15171b"
                if (e === "pronto") { r(-6, -2, 3, 3); r(-3, 1, 3, 3); r(0, -2, 3, 3); r(3, -5, 3, 3) }
                else if (e === "esperando") { r(-2, -9, 4, 9); r(-2, 2, 4, 3) }
                else if (e === "cota" || e === "fora") { r(-5, -9, 10, 2); r(-4, -7, 8, 2); r(-2, -5, 4, 2); r(-1, -3, 2, 2); r(-2, -1, 4, 2); r(-4, 1, 8, 2); r(-5, 3, 10, 2) }      // ampulheta
                else for (var i = 0; i < 4; i++) { r(-6 + i * 3, -7 + i * 3, 3, 3); r(3 - i * 3, -7 + i * 3, 3, 3) }
            }
        }

        Row {
            id: mesasDaEquipe
            x: 10; y: raiz.height - 78
            spacing: 6
            Repeater {
                model: 4
                delegate: Rectangle {
                    id: chip
                    required property int index
                    readonly property var quem: raiz.naMesa(index)
                    readonly property bool marcado: raiz.escolhida === index
                    objectName: "chip_" + index
                    width: 111; height: 32; radius: 10
                    color: areaChip.containsMouse ? "#252932" : "#171a20"
                    border { width: activeFocus ? 2 : 1; color: activeFocus ? "#d8dbe2" : marcado ? "#8a90a0" : "#24262b" }
                    activeFocusOnTab: true
                    Keys.onSpacePressed: raiz.escolhida = index
                    Keys.onReturnPressed: raiz.escolhida = index
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: quem ? quem.nome : "Mesa livre"
                    Accessible.checked: marcado
                    Row {
                        anchors.centerIn: parent
                        spacing: 7
                        Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: chip.quem ? raiz.cores[chip.quem.estado] : "#343a46" }
                        Text {
                            width: Math.min(implicitWidth, 82)
                            elide: Text.ElideRight
                            text: chip.quem ? chip.quem.nome : "Livre"
                            textFormat: Text.PlainText
                            color: chip.quem ? "#e8ebf0" : "#8a90a0"
                            font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                        }
                    }
                    MouseArea { id: areaChip; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: raiz.escolhida = chip.index }
                }
            }
        }
        Text {
            objectName: "detalhe"
            x: 16; y: raiz.height - 41
            width: parent.width - 32
            text: raiz.detalhe
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: "#d0d4dc"
            font { family: "Segoe UI"; pixelSize: 12 }
        }
        Text {
            objectName: "gasto"
            x: 16; y: raiz.height - 24
            width: parent.width - 32
            text: raiz.gasto
            elide: Text.ElideRight
            color: "#8a90a0"
            font { family: "Segoe UI"; pixelSize: 12 }
        }
    }
}
