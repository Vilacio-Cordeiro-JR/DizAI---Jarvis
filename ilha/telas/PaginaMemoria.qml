import QtQuick
import QtQuick.Window

// A memória do agente como um grafo, no jeito do Obsidian: cada ponto é uma lembrança, e as linhas ligam as parecidas.
// São duas regiões: a memória da pessoa, em círculos, e a de código (DEV RAG), em quadrados e com ids "dev:<n>" (painel.py).
// Arraste os pontos ou o fundo, use a roda do mouse para aproximar e clique num ponto para ler, editar ou esquecer.
// O botão 3D mostra as mesmas lembranças dentro de um cérebro: a memória no hemisfério esquerdo e o DEV RAG no direito.
// Lá, arrastar gira. É tudo desenhado neste Canvas, sem QtQuick3D, e só quando algo muda.
Item {
    id: pagina
    property var memoria: ({itens: [], ligacoes: [], modelo: "", erro: "", erroDev: "", aprender: true, base: []})
    property string vista: "grafo"                 // grafo: as lembranças; base: o que vale em toda conversa
    property string filtro: "tudo"                 // tudo, memoria ou dev
    property var achados: ({texto: "", ids: []})
    property var escolhida: null                   // id da lembrança aberta
    property var sobre: null                       // id sob o mouse
    readonly property var cores: ({pessoa: "#e0956a", preferencia: "#5aa9ff", rotina: "#4cc38a", projeto: "#a78bfa", fato: "#f0c24b",
                                    comportamento: "#e57ab0", conversa: "#56c7d6",
                                    tecnologia: "#5c82ff", estilo: "#cdd4e2", padrao: "#b4dc4a", feito: "#d46bf2", erro: "#ffb3a1", evitar: "#ff5c5c"})
    readonly property var nomes: ({pessoa: "Pessoas", preferencia: "Gostos", rotina: "Rotina", projeto: "Projetos", fato: "Fatos",
                                    comportamento: "Jeito", conversa: "Conversas",
                                    tecnologia: "Tecnologias", estilo: "Estilo", padrao: "Padrões", feito: "Já feito", erro: "Erros", evitar: "Evitar"})
    readonly property var tipos: ({memoria: ["pessoa", "preferencia", "rotina", "projeto", "fato", "comportamento", "conversa"],
                                    dev: ["tecnologia", "estilo", "padrao", "feito", "erro", "evitar"]})
    readonly property var nomesDosRags: ({memoria: "Memória", dev: "DEV RAG"})
    readonly property var quantos: ({memoria: memoria.itens.filter(i => i.rag !== "dev").length, dev: memoria.itens.filter(i => i.rag === "dev").length})
    readonly property int vistos: (filtro === "dev" ? 0 : quantos.memoria) + (filtro === "memoria" ? 0 : quantos.dev)
    readonly property string erros: [["memoria", memoria.erro], ["dev", memoria.erroDev]].filter(e => e[1] && mostra(e[0]))
                                    .map(e => nomesDosRags[e[0]] + ": " + e[1]).join("\n")
    readonly property string comoEncher: "Diga ao agente \"guarda no DEV que eu prefiro...\", ou escreva uma nota de código ao lado."
    readonly property color carmesim: "#dc143c"          // o que nasceu no modo Ultron (model/lembrancas/ultron.py)
    readonly property int doUltron: memoria.itens.filter(i => i.ultron === true && mostra(i.rag)).length
    readonly property var item: memoria.itens.find(i => i.id === escolhida) || null
    readonly property var marcados: achados.texto ? achados.ids.map(a => a[0]) : []

    // ---- simulação: pontos se empurram, linhas puxam, tudo é atraído de leve para o centro ----
    property var nos: []
    property var porId: ({})
    property var vizinhos: ({})
    property real zoom: 1
    property real dx: 0
    property real dy: 0
    property real energia: 0
    property bool ajustar: true                  // manter tudo enquadrado, até a pessoa arrastar ou aproximar

    property bool em3d: false
    readonly property real inclinacaoInicial: 0.9
    property real giro: 0                        // em volta do eixo de pé, em radianos; 0 = visto por trás e de cima
    property real inclinacao: inclinacaoInicial
    property real aumento: 1
    property var casca: null                     // o desenho do cérebro, calculado uma vez, na primeira vez em 3D

    onMemoriaChanged: { montar(); sincronizarPessoas() }
    // a simulação é só do 2D: espera parada e continua de onde estava
    onEm3dChanged: { sobre = null; animar(); tela.requestPaint() }
    onFiltroChanged: { ajustar = true; sobre = null; if (filtro !== "tudo") novo.rag = filtro; montar() }
    // a conta dos pontos é pesada: fora da vista o relógio para sozinho, e volta quando o grafo aparece
    function animar() { if (!em3d && energia >= 0.02) relogio.start(); else relogio.stop() }
    function mostra(rag) { return filtro === "tudo" || filtro === rag }
    function opcoesDe(rag) { return tipos[rag].filter(t => t !== "conversa").map(t => ({id: t, nome: nomes[t], detalhe: "", resumo: "", problema: ""})) }
    // cada memória tem o seu centro; sozinha, fica no meio
    function centroDe(rag) {
        if (filtro !== "tudo" || !quantos.memoria || !quantos.dev) return tela.width / 2
        var meio = 40 + 13 * (Math.sqrt(quantos.memoria) + Math.sqrt(quantos.dev))
        return tela.width / 2 + (rag === "dev" ? meio : -meio)
    }
    onAchadosChanged: tela.requestPaint()
    onEscolhidaChanged: tela.requestPaint()

    function montar() {
        var antigos = porId, novos = [], mapa = {}, viz = {}
        var cy = tela.height / 2
        memoria.itens.filter(i => mostra(i.rag)).forEach(function (i, k) {
            var a = antigos[i.id]
            var angulo = k * 2.399, raio = 30 + 12 * Math.sqrt(k)
            var n = a ? a : {x: centroDe(i.rag) + raio * Math.cos(angulo), y: cy + raio * Math.sin(angulo), vx: 0, vy: 0, fixo: false}
            n.id = i.id; n.tipo = i.tipo; n.texto = i.texto; n.rag = i.rag; n.ultron = i.ultron === true; n.grau = 0; n.lugar = lugarDe(i)
            novos.push(n); mapa[i.id] = n; viz[i.id] = []
        })
        memoria.ligacoes.forEach(function (l) {
            if (mapa[l[0]] && mapa[l[1]]) { mapa[l[0]].grau++; mapa[l[1]].grau++; viz[l[0]].push(l[1]); viz[l[1]].push(l[0]) }
        })
        nos = novos; porId = mapa; vizinhos = viz
        if (escolhida !== null && !mapa[escolhida]) escolhida = null
        energia = 1; animar(); tela.requestPaint()
    }

    function passo() {
        var n = nos.length, i, j, a, b, ddx, ddy, d2, d, f
        var cxs = {memoria: centroDe("memoria"), dev: centroDe("dev")}, cy = tela.height / 2
        for (i = 0; i < n; i++) {
            a = nos[i]
            for (j = i + 1; j < n; j++) {
                b = nos[j]; ddx = a.x - b.x; ddy = a.y - b.y; d2 = ddx * ddx + ddy * ddy + 0.01
                if (d2 > 90000) continue
                f = 900 / d2; d = Math.sqrt(d2)
                a.vx += f * ddx / d; a.vy += f * ddy / d; b.vx -= f * ddx / d; b.vy -= f * ddy / d
            }
            a.vx += (cxs[a.rag] - a.x) * 0.004; a.vy += (cy - a.y) * 0.004
        }
        memoria.ligacoes.forEach(function (l) {
            a = porId[l[0]]; b = porId[l[1]]
            if (!a || !b) return
            ddx = b.x - a.x; ddy = b.y - a.y; d = Math.sqrt(ddx * ddx + ddy * ddy) + 0.01
            f = (d - 70) * 0.02 * l[2]
            a.vx += f * ddx / d; a.vy += f * ddy / d; b.vx -= f * ddx / d; b.vy -= f * ddy / d
        })
        var movimento = 0
        for (i = 0; i < n; i++) {
            a = nos[i]
            if (a.fixo) { a.vx = a.vy = 0; continue }
            a.vx *= 0.82; a.vy *= 0.82
            a.vx = Math.max(-12, Math.min(12, a.vx)); a.vy = Math.max(-12, Math.min(12, a.vy))
            a.x += a.vx; a.y += a.vy
            movimento += Math.abs(a.vx) + Math.abs(a.vy)
        }
        energia = n ? movimento / n : 0
        if (energia < 0.02) relogio.stop()
        if (ajustar) centralizar()
        tela.requestPaint()
    }

    function raioDe(no) { return (5 + Math.min(7, Math.sqrt(no.grau) * 2)) * (no.escala || 1) }
    function noEm(px, py) {
        if (em3d) return noEm3d(px, py)
        var x = (px - dx) / zoom, y = (py - dy) / zoom, melhor = null, perto = 1e9
        nos.forEach(function (no) {
            var d = Math.hypot(no.x - x, no.y - y)
            if (d < raioDe(no) + 6 / zoom && d < perto) { perto = d; melhor = no }
        })
        return melhor
    }
    function centralizar() {
        if (!nos.length) { zoom = 1; dx = dy = 0; tela.requestPaint(); return }
        var x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9
        nos.forEach(function (no) { x0 = Math.min(x0, no.x); y0 = Math.min(y0, no.y); x1 = Math.max(x1, no.x); y1 = Math.max(y1, no.y) })
        var cima = 76, baixo = legenda.height + 32          // o filtro e o nome da região em cima, a legenda embaixo
        zoom = Math.max(0.3, Math.min(2.2, Math.min((tela.width - 80) / Math.max(1, x1 - x0), (tela.height - cima - baixo) / Math.max(1, y1 - y0))))
        dx = tela.width / 2 - zoom * (x0 + x1) / 2; dy = (cima + tela.height - baixo) / 2 - zoom * (y0 + y1) / 2
        tela.requestPaint()
    }
    // ---- o cérebro em 3D: x para a direita, y para cima, z para a testa; meio comprimento = 1 ----
    // leva um ponto da bola de raio 1 para dentro de um hemisfério: achatado no meio e embaixo, com o lobo temporal descendo do lado
    function noHemisferio(lado, x, y, z) {
        var temporal = 0.2 * Math.exp(-Math.pow((z - 0.2) / 0.38, 2)) * Math.max(0, x + 0.3)
        var cheio = Math.pow(Math.max(0.001, 1 - z * z), -0.1)           // pontas arredondadas, e não de limão
        return [lado * (0.235 + cheio * x * (x > 0 ? 0.57 - 0.09 * z : 0.22)), cheio * y * (y > 0 ? 0.66 : 0.34 + temporal), z]
    }
    // cada tipo tem o seu canto, e o id escolhe o lugar dentro dele: uma lembrança nova não muda as outras de lugar
    function lugarDe(i) {
        var lista = tipos[i.rag], k = Math.max(0, lista.indexOf(i.tipo)), n = Number(String(i.id).replace("dev:", "")) || 0
        function naBola(raio, altura, volta) { var h = raio * Math.sqrt(1 - altura * altura); return [h * Math.cos(volta), raio * altura, h * Math.sin(volta)] }
        var canto = naBola(0.62, 1 - (2 * k + 1) / lista.length, k * 2.399)
        var p = naBola(0.34 * Math.cbrt((0.5 + n * 0.8191725) % 1), 2 * ((0.5 + n * 0.6710436) % 1) - 1, 2 * Math.PI * ((n * 0.5497005) % 1))
        return noHemisferio(i.rag === "dev" ? 1 : -1, canto[0] + p[0], canto[1] + p[1], canto[2] + p[2])
    }
    // uma superfície e as suas linhas (onde o campo troca de sinal), a partir de uma esfera dividida em quadradinhos
    function peca(rag, cor, forma, campo) {
        var A = 48, B = 72, grade = [], contorno = [], pontos = [], linhas = [], feitos = {}
        function em(a, b) { var t = Math.PI * a / A, f = 2 * Math.PI * b / B; return forma(Math.sin(t) * Math.cos(f), Math.sin(t) * Math.sin(f), Math.cos(t)) }
        for (var a = 0; a <= A; a++) for (var b = 0; b < B; b++) {
            var p = em(a, b), q = em(a + 0.01, b), r = em(a, b + 0.01)
            var u = [q[0] - p[0], q[1] - p[1], q[2] - p[2]], v = [r[0] - p[0], r[1] - p[1], r[2] - p[2]]
            var n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], m = Math.hypot(n[0], n[1], n[2]) || 1
            grade.push({p: p, n: n.map(c => c / m), c: campo(p)})
            if (a % 4 === 0 && b % (a % A ? 6 : B) === 0) contorno.push(p)
        }
        function corte(i, j) {
            var g = grade[i], h = grade[j], chave = Math.min(i, j) + "_" + Math.max(i, j)
            if ((g.c > 0) === (h.c > 0)) return -1
            if (feitos[chave] === undefined) {
                var t = g.c / (g.c - h.c)
                feitos[chave] = pontos.length
                pontos.push([0, 1, 2].map(e => g.p[e] + t * (h.p[e] - g.p[e])).concat([0, 1, 2].map(e => g.n[e] + t * (h.n[e] - g.n[e]))))
            }
            return feitos[chave]
        }
        for (a = 1; a < A - 1; a++) for (b = 0; b < B; b++) {
            var i = a * B + b, d = a * B + (b + 1) % B
            var c = [corte(i, d), corte(d, d + B), corte(d + B, i + B), corte(i + B, i)].filter(x => x >= 0)
            for (var k = 0; k + 1 < c.length; k += 2) linhas.push([c[k], c[k + 1]])
        }
        // em fila, cada uma começando onde a outra acaba: menos traços para desenhar
        var doPonto = pontos.map(() => []), fila = [], usadas = {}
        linhas.forEach((l, i) => { doPonto[l[0]].push(i); doPonto[l[1]].push(i) })
        linhas.forEach(function (l, i) {
            if (usadas[i]) return
            for (var de = l[0]; i !== undefined; i = doPonto[de].find(o => !usadas[o])) {
                usadas[i] = true
                var ate = linhas[i][0] === de ? linhas[i][1] : linhas[i][0]
                fila.push([de, ate]); de = ate
            }
        })
        return {rag: rag, cor: cor, contorno: contorno, pontos: pontos, linhas: fila}
    }
    function montarCasca() {
        function sulcos(p) {
            var x = 20 * p[0] + 1.6 * Math.sin(7 * p[2]), y = 20 * p[1] + 1.5 * Math.sin(8 * p[0] + 1), z = 18 * p[2] + 1.7 * Math.sin(7 * p[1] + 3 * p[0])
            return Math.sin(x) * Math.cos(y) + Math.sin(y) * Math.cos(z) + Math.sin(z) * Math.cos(x)
        }
        function hemisferio(lado) { return (x, y, z) => noHemisferio(lado, x, y, z) }
        return [peca("", "150,150,175", (x, y, z) => [0.12 * x, -0.62 + 0.42 * y, -0.34 + 0.12 * z + 0.12 * y], p => 1),
                peca("", "190,160,190", (x, y, z) => [0.5 * x, -0.4 + 0.25 * y, -0.64 + 0.33 * z], p => Math.sin(48 * p[1] + 5 * p[2])),
                peca("memoria", "226,150,160", hemisferio(-1), sulcos), peca("dev", "130,160,235", hemisferio(1), sulcos)]
    }
    // de onde se olha: devolve a função que leva um ponto do cérebro para a tela, [x, y, perto (1) ou longe (-1), escala]
    function camera() {
        var cg = Math.cos(giro), sg = Math.sin(giro), ci = Math.cos(inclinacao), si = Math.sin(inclinacao)
        var cima = 76, baixo = legenda.height + 24
        var tamanho = aumento * Math.max(60, Math.min((tela.width - 40) / 2.2, (tela.height - cima - baixo) / 2.1)), mx = tela.width / 2, my = (cima + tela.height - baixo) / 2
        return function (p) {
            var y = p[1] + 0.05, fundo = p[2] * cg - p[0] * sg, perto = y * si - fundo * ci, e = 4 / (4 - perto)
            return [mx + tamanho * e * (p[0] * cg + p[2] * sg), my - tamanho * e * (y * ci + fundo * si), perto, e]
        }
    }
    // os pontos como estão na tela, de trás para a frente
    function nosEm3d() {
        var ver = camera(), cresce = 0.85 * Math.sqrt(aumento) * Math.min(1, Math.cbrt(150 / nos.length))      // muitos: menores
        return nos.map(function (no) {
            var p = ver(no.lugar)
            return {id: no.id, tipo: no.tipo, texto: no.texto, rag: no.rag, ultron: no.ultron, grau: no.grau, x: p[0], y: p[1], perto: p[2],
                    escala: cresce * p[3], luz: Math.max(0.4, Math.min(1, 0.75 + 0.4 * p[2]))}
        }).sort((a, b) => a.perto - b.perto)
    }
    function noEm3d(px, py) {
        var melhor = null, folga = 6
        nosEm3d().forEach(function (no) {
            var fora = Math.max(0, Math.hypot(no.x - px, no.y - py) - raioDe(no))
            if (fora < 6 && fora <= folga) { folga = fora; melhor = no }           // empate: o da frente, que vem depois
        })
        return melhor
    }
    function vistaInicial() { giro = 0; inclinacao = inclinacaoInicial; aumento = 1; tela.requestPaint() }
    // ---- as personalidades (model/lembrancas/personalidades.py) ----
    // a lista guarda só os ids, e os cartões que já existem ficam: o que a pessoa está escrevendo neles não se perde quando o painel manda tudo de novo
    readonly property var limites: memoria.limites || ({nome: 30, texto: 3000, chamada: 30, quantas: 20})
    readonly property var pessoas: memoria.personalidades || []
    property string pessoaAberta: ""
    ListModel { id: idsPessoas }
    function sincronizarPessoas() {
        var lista = memoria.personalidades || []
        for (var i = idsPessoas.count - 1; i >= 0; i--) if (!lista.some(p => p.id === idsPessoas.get(i).pessoaId)) idsPessoas.remove(i)
        lista.forEach(function (p, i) {
            if (i < idsPessoas.count && idsPessoas.get(i).pessoaId === p.id) return
            idsPessoas.insert(i, {pessoaId: p.id})
            if (formPessoa.enviado !== "" && p.nome === formPessoa.enviado) formPessoa.fechar()      // só fecha quando entrou de verdade
        })
    }
    function umaLinha(t) { return t.replace(/\s+/g, " ").trim() }
    // por que não dá para salvar, ou "". O agente confere de novo (_conferir)
    function problemaDa(id, nome, texto, chamada) {
        var palavra = umaLinha(chamada)
        if (umaLinha(nome).length > limites.nome) return "O nome cabe " + limites.nome + " caracteres."
        if (texto.trim().length > limites.texto) return "O texto cabe " + limites.texto + " caracteres."
        if (palavra.length > limites.chamada) return "A palavra que acorda cabe " + limites.chamada + " caracteres."
        if (palavra && palavra.replace(/[\s!-\/:-@\[-^`{-~]/g, "").length < 3) return "A palavra que acorda precisa de pelo menos 3 letras."
        if (pessoas.some(p => p.id !== id && p.nome.toLowerCase() === umaLinha(nome).toLowerCase())) return "Já existe uma personalidade com esse nome."
        return ""
    }
    // rola a memória base até esta parte de um item aparecer
    function mostrarNaBase(item, y, altura) {
        var em = item.mapToItem(colunaBase, 0, y).y
        vistaBase.contentY = Math.max(0, Math.min(Math.max(Math.min(vistaBase.contentY, em - 12), em + altura + 12 - vistaBase.height), vistaBase.contentHeight - vistaBase.height))
    }
    function verJeito() {
        var i = (memoria.base || []).findIndex(b => b.id === "jeito"), bloco = repetidorBase.itemAt(i)
        if (!bloco) return
        mostrarNaBase(bloco, 0, Math.min(bloco.height, vistaBase.height - 24))
        bloco.focar()
    }
    Connections {
        target: ponte
        function onRecebido(acao) {
            if (acao !== "PERSONALIDADES_VER") return
            pagina.vista = "base"; vistaBase.contentY = 0
            pagina.Window.window.aba = "memoria"
        }
    }
    // o texto de uma personalidade, com o rótulo e o contador
    component TextoPessoa: Column {
        id: caixa
        property alias texto: escrita.text
        property string salvo: ""                    // só muda quando o texto guardado muda: aí o campo acompanha
        property string exemplo: ""
        property int limite: 3000
        property string nomeDoCampo: ""
        signal cursor(real y, real altura)
        function focar() { escrita.forceActiveFocus() }
        onSalvoChanged: escrita.text = salvo
        spacing: 6
        Item {
            width: parent.width; height: 16
            Text { text: "Quem ela é e como fala"; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 } }
            Text {
                anchors.right: parent.right
                text: escrita.text.trim().length + "/" + caixa.limite
                color: escrita.text.trim().length > caixa.limite ? "#f08a92" : "#7d8494"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
        Rectangle {
            width: parent.width
            height: Math.max(84, escrita.contentHeight + 20, dicaEscrita.visible ? dicaEscrita.height + 20 : 0)
            radius: 10
            color: "#0f1115"
            border { width: 1; color: escrita.activeFocus ? "#5aa9ff" : "#2a2e38" }
            TextEdit {
                id: escrita
                objectName: caixa.nomeDoCampo
                anchors { fill: parent; margins: 10 }
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                color: "#e8ebf0"
                selectionColor: "#2b5d93"
                selectByMouse: true
                font { family: "Segoe UI"; pixelSize: 13 }
                activeFocusOnTab: true
                Accessible.role: Accessible.EditableText
                Accessible.name: "Quem ela é e como fala"
                onCursorRectangleChanged: if (activeFocus) caixa.cursor(mapToItem(caixa, 0, cursorRectangle.y).y, cursorRectangle.height)
            }
            Text {
                id: dicaEscrita
                visible: escrita.text === "" && escrita.preeditText === ""
                x: 10; y: 10
                width: parent.width - 20
                wrapMode: Text.Wrap
                text: caixa.exemplo
                color: "#7d8494"
                font: escrita.font
            }
        }
    }
    function resumo(t, n) { return t.length > n ? t.slice(0, n - 1) + "…" : t }

    Timer { id: relogio; objectName: "simulacao"; interval: 16; repeat: true; onTriggered: quadro.visible ? pagina.passo() : stop() }

    // ---- topo ----
    Item {
        id: topo
        width: parent.width - 12; height: 36
        Row {
            id: vistas
            anchors.verticalCenter: parent.verticalCenter
            spacing: 6
            Repeater {
                model: [["grafo", "Lembranças"], ["base", "Memória base"]]
                delegate: Botao {
                    required property var modelData
                    objectName: "vista_" + modelData[0]
                    texto: modelData[1]
                    tipo: pagina.vista === modelData[0] ? "principal" : "discreto"
                    onAcionado: pagina.vista = modelData[0]
                }
            }
        }
        Text {
            id: contagem
            readonly property bool cabe: topo.width > 880
            readonly property int ligacoes: pagina.memoria.ligacoes.filter(l => pagina.mostra(String(l[0]).startsWith("dev:") ? "dev" : "memoria")).length
            visible: pagina.vista === "grafo" && cabe
            anchors { left: vistas.right; leftMargin: cabe ? 16 : 0; verticalCenter: parent.verticalCenter }
            text: cabe ? pagina.vistos + (pagina.vistos === 1 ? " anotação, " : " anotações, ") + ligacoes + (ligacoes === 1 ? " ligação" : " ligações") : ""      // vazio: largura zero
            color: "#a3a9b8"
            font { family: "Segoe UI"; pixelSize: 13 }
        }
        CampoLinha {
            id: busca
            objectName: "buscaMemoria"
            visible: pagina.vista === "grafo"
            anchors { left: contagem.right; leftMargin: 16; right: aprender.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
            dica: "Procurar pelo sentido, ex.: comida, trabalho, família (Enter)"
            onEnviado: (t) => ponte.enviar("MEMORIA_BUSCAR", {texto: t})
            onTextoChanged: if (texto === "" && pagina.achados.texto) pagina.achados = ({texto: "", ids: []})
        }
        Chave {
            id: aprender
            visible: pagina.vista === "grafo"
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            width: 230
            rotulo: "Aprender com as conversas"
            ligada: pagina.memoria.aprender
            destaque: "#5aa9ff"
            onMudar: (sim) => ponte.enviar("MEMORIA_APRENDER", {ligar: sim})
        }
    }

    // ---- o grafo ----
    Rectangle {
        id: quadro
        visible: pagina.vista === "grafo"
        onVisibleChanged: if (visible) pagina.animar()
        anchors { top: topo.bottom; topMargin: 12; bottom: parent.bottom; left: parent.left; right: lado.left; rightMargin: 12 }
        radius: 14
        color: "#101217"
        clip: true

        Canvas {
            id: tela
            objectName: "grafoMemoria"
            anchors.fill: parent
            renderStrategy: Canvas.Cooperative
            onWidthChanged: if (pagina.ajustar) pagina.centralizar(); else requestPaint()
            onHeightChanged: if (pagina.ajustar) pagina.centralizar(); else requestPaint()
            onPaint: {
                var ctx = getContext("2d"), em3d = pagina.em3d, z = em3d ? 1 : pagina.zoom, dx = em3d ? 0 : pagina.dx, dy = em3d ? 0 : pagina.dy
                var nos = em3d ? pagina.nosEm3d() : pagina.nos, porId = pagina.porId
                ctx.reset()
                ctx.fillStyle = "#101217"; ctx.fillRect(0, 0, width, height)
                if (em3d) { porId = {}; nos.forEach(no => porId[no.id] = no); cerebro(ctx) }
                ctx.setTransform(z, 0, 0, z, dx, dy)
                var foco = pagina.sobre !== null ? pagina.sobre : pagina.escolhida
                var perto = foco !== null ? (pagina.vizinhos[foco] || []).concat([foco]) : null
                var marcados = pagina.marcados
                pagina.memoria.ligacoes.forEach(function (l) {
                    var a = porId[l[0]], b = porId[l[1]]
                    if (!a || !b) return
                    if (em3d) ctx.globalAlpha = Math.min(a.luz, b.luz)
                    var acesa = perto && (l[0] === foco || l[1] === foco), corrompida = a.ultron && b.ultron
                    ctx.strokeStyle = acesa ? "rgba(216,219,226,0.75)" : (corrompida ? "rgba(220,20,60," : "rgba(138,144,160,") + (perto || marcados.length ? 0.12 : 0.32) + ")"
                    ctx.lineWidth = (acesa ? 1.6 : 1) / z
                    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke()
                })
                var rotulos = []
                nos.forEach(function (no) {
                    var apagado = (perto && perto.indexOf(no.id) < 0) || (marcados.length && marcados.indexOf(no.id) < 0)
                    var r = pagina.raioDe(no)
                    ctx.globalAlpha = (apagado ? 0.25 : 1) * (em3d && no.id !== foco ? no.luz : 1)
                    if (no.ultron) {                     // a corrupção: um halo em volta
                        var brilho = ctx.createRadialGradient(no.x, no.y, r * 0.6, no.x, no.y, r * 2.6)
                        brilho.addColorStop(0, "rgba(220,20,60,0.55)"); brilho.addColorStop(1, "rgba(220,20,60,0)")
                        ctx.fillStyle = brilho
                        ctx.beginPath(); ctx.arc(no.x, no.y, r * 2.6, 0, 2 * Math.PI); ctx.fill()
                    }
                    ctx.fillStyle = no.ultron ? pagina.carmesim : pagina.cores[no.tipo] || "#8a90a0"
                    ctx.beginPath(); forma(ctx, no, r); ctx.fill()
                    if (no.id === pagina.escolhida || marcados.indexOf(no.id) >= 0) {
                        ctx.strokeStyle = "#e8ebf0"; ctx.lineWidth = 2 / z
                        ctx.beginPath(); forma(ctx, no, r + 3 / z); ctx.stroke()
                    }
                    var rotulo = no.id === foco || (perto && perto.indexOf(no.id) >= 0) || marcados.indexOf(no.id) >= 0 || (em3d ? pagina.aumento : z) >= 1.8
                    if (rotulo && !apagado) rotulos.push(no)
                })
                // o aberto primeiro; um texto que cairia em cima de outro não aparece
                var postos = []
                rotulos.sort((a, b) => (b.id === foco) - (a.id === foco)).forEach(function (no) {
                    ctx.globalAlpha = 1
                    var r = pagina.raioDe(no), texto = pagina.resumo(no.texto, no.id === foco ? 60 : 32)
                    ctx.font = (12 / z) + "px 'Segoe UI'"
                    var largura = ctx.measureText(texto).width, x = no.x + r + 5 / z
                    if (x + largura > (width - 6 - dx) / z) x = Math.max(no.x - r - 5 / z - largura, (6 - dx) / z)      // sem espaço à direita
                    if (postos.some(p => Math.abs(p.y - no.y) < 15 / z && x < p.fim && p.x < x + largura)) return
                    postos.push({x: x, fim: x + largura, y: no.y})
                    ctx.fillStyle = no.id === foco ? "#e8ebf0" : "#a3a9b8"
                    ctx.fillText(texto, x, no.y + 4 / z)
                })
                ctx.globalAlpha = 1
                if (em3d) return
                // o nome de cada região, em cima dela
                ctx.textAlign = "center"; ctx.fillStyle = "#8a90a0"; ctx.font = "600 " + (13 / z) + "px 'Segoe UI'"
                for (var rag in pagina.nomesDosRags) {
                    var dela = pagina.nos.filter(no => no.rag === rag)
                    if (dela.length && pagina.filtro === "tudo") ctx.fillText(pagina.nomesDosRags[rag], dela.reduce((s, no) => s + no.x, 0) / dela.length,
                                                  Math.min.apply(null, dela.map(no => no.y)) - 24 / z)
                }
                ctx.textAlign = "left"
            }
            // a casca: cada peça é um vulto escuro com as linhas da frente, mais fracas perto da borda; as de trás não aparecem
            function cerebro(ctx) {
                if (!pagina.casca) pagina.casca = pagina.montarCasca()
                var ver = pagina.camera(), nomes = [], embaixo = pagina.inclinacao > -0.1 ? -9 : 9      // de cima, os hemisférios cobrem o cerebelo
                var cg = Math.cos(pagina.giro), sg = Math.sin(pagina.giro), ci = Math.cos(pagina.inclinacao), si = Math.sin(pagina.inclinacao)
                pagina.casca.map(function (peca) {
                    var pts = peca.contorno.map(ver)
                    return {peca: peca, pts: pts, 
                            perto: pts.reduce((s, p) => s + p[2], 0) / pts.length + (peca.rag ? 0 : embaixo)}
                }).sort((a, b) => a.perto - b.perto).forEach(function (v) {
                    var peca = v.peca, forte = !peca.rag || pagina.mostra(peca.rag) ? 1 : 0.5
                    if (!pagina.vistos) forte = 0.35                     // o aviso de vazio fica por cima
                    var borda = envoltoria(v.pts), x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9
                    ctx.beginPath()
                    borda.forEach(function (p, i) {
                        var q = borda[(i + 1) % borda.length], mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2
                        if (i) ctx.quadraticCurveTo(p[0], p[1], mx, my); else ctx.moveTo(mx, my)
                        x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]); y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1])
                    })
                    ctx.quadraticCurveTo(borda[0][0], borda[0][1], (borda[0][0] + borda[1][0]) / 2, (borda[0][1] + borda[1][1]) / 2)
                    ctx.globalAlpha = 0.86; ctx.fillStyle = "#101217"; ctx.fill()
                    ctx.globalAlpha = forte
                    ctx.fillStyle = "rgba(" + peca.cor + ",0.06)"; ctx.fill()
                    ctx.strokeStyle = "rgba(" + peca.cor + ",0.4)"; ctx.lineWidth = 1.3; ctx.stroke()
                    var pontos = [], faixas = [[], [], []]
                    var frente = peca.pontos.map(p => p[4] * si - (p[5] * cg - p[3] * sg) * ci)
                    peca.linhas.forEach(function (l) { var f = Math.min(frente[l[0]], frente[l[1]]); if (f > 0.05) faixas[f < 0.3 ? 0 : f < 0.6 ? 1 : 2].push(l) })
                    faixas.forEach(function (linhas, i) {
                        var fim = -1
                        ctx.lineWidth = 1; ctx.strokeStyle = "rgba(" + peca.cor + "," + [0.2, 0.34, 0.48][i] + ")"
                        ctx.beginPath()
                        linhas.forEach(function (l) {
                            var a = pontos[l[0]] || (pontos[l[0]] = ver(peca.pontos[l[0]])), b = pontos[l[1]] || (pontos[l[1]] = ver(peca.pontos[l[1]]))
                            if (l[0] !== fim) ctx.moveTo(a[0], a[1])
                            ctx.lineTo(b[0], b[1]); fim = l[1]
                        })
                        ctx.stroke()
                    })
                    if (peca.rag) nomes.push({rag: peca.rag, x: (x0 + x1) / 2, y: Math.max(62, y0 - 10), forte: forte})
                })
                // de lado, o nome do hemisfério de trás sobe para não cair em cima do outro
                if (Math.abs(nomes[0].x - nomes[1].x) < 80) nomes[0].y = Math.min(nomes[0].y, nomes[1].y - 18)
                ctx.textAlign = "center"; ctx.fillStyle = "#8a90a0"; ctx.font = "600 13px 'Segoe UI'"
                nomes.forEach(function (n) { ctx.globalAlpha = n.forte; ctx.fillText(pagina.nomesDosRags[n.rag], n.x, n.y) })
                ctx.textAlign = "left"; ctx.globalAlpha = 1
            }
            // o contorno de um monte de pontos (envoltória convexa)
            function envoltoria(pts) {
                pts = pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1])
                function metade(lista) {
                    var c = []
                    lista.forEach(function (p) {
                        while (c.length > 1) {
                            var a = c[c.length - 2], b = c[c.length - 1]
                            if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) > 0) break
                            c.pop()
                        }
                        c.push(p)
                    })
                    return c.slice(0, -1)
                }
                return metade(pts).concat(metade(pts.reverse()))
            }
            function forma(ctx, no, r) { if (no.rag === "dev") ctx.rect(no.x - r * 0.9, no.y - r * 0.9, r * 1.8, r * 1.8); else ctx.arc(no.x, no.y, r, 0, 2 * Math.PI) }
        }

        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton
            property var arrastando: null
            property real px: 0
            property real py: 0
            property bool moveu: false
            cursorShape: arrastando ? Qt.ClosedHandCursor : pagina.sobre !== null ? Qt.PointingHandCursor : Qt.ArrowCursor
            onPositionChanged: (e) => {
                if (pressed && pagina.em3d) {
                    if (Math.abs(e.x - px) + Math.abs(e.y - py) > 3) moveu = true
                    if (!moveu) return
                    pagina.giro -= (e.x - px) * 0.008
                    pagina.inclinacao = Math.max(-0.4, Math.min(1.5, pagina.inclinacao + (e.y - py) * 0.008))      // nunca de ponta-cabeça
                    px = e.x; py = e.y
                    tela.requestPaint()
                } else if (pressed) {
                    if (Math.abs(e.x - px) + Math.abs(e.y - py) > 3) { moveu = true; pagina.ajustar = false }
                    if (arrastando && arrastando.no) {
                        arrastando.no.x = (e.x - pagina.dx) / pagina.zoom; arrastando.no.y = (e.y - pagina.dy) / pagina.zoom
                        pagina.energia = 1; relogio.start()
                    } else if (arrastando) {
                        pagina.dx += e.x - px; pagina.dy += e.y - py; px = e.x; py = e.y
                    }
                    tela.requestPaint()
                } else {
                    var no = pagina.noEm(e.x, e.y)
                    var id = no ? no.id : null
                    if (id !== pagina.sobre) { pagina.sobre = id; tela.requestPaint() }
                }
            }
            onPressed: (e) => {
                var no = pagina.noEm(e.x, e.y)
                arrastando = {no: no}; px = e.x; py = e.y; moveu = false
                if (no) no.fixo = true                 // em 3D é só a cópia projetada
            }
            onReleased: (e) => {
                if (arrastando && arrastando.no) {
                    arrastando.no.fixo = false
                    if (!moveu) pagina.escolhida = arrastando.no.id
                } else if (!moveu) pagina.escolhida = null
                arrastando = null
            }
            onExited: { pagina.sobre = null; tela.requestPaint() }
            onDoubleClicked: (e) => { if (pagina.noEm(e.x, e.y)) return; if (pagina.em3d) pagina.vistaInicial(); else { pagina.ajustar = true; pagina.centralizar() } }
            onWheel: (e) => {
                if (pagina.em3d) {
                    pagina.aumento = Math.max(0.6, Math.min(5, pagina.aumento * (e.angleDelta.y > 0 ? 1.15 : 1 / 1.15)))
                    tela.requestPaint()
                    return
                }
                var antes = pagina.zoom
                pagina.ajustar = false
                pagina.zoom = Math.max(0.25, Math.min(4, pagina.zoom * (e.angleDelta.y > 0 ? 1.15 : 1 / 1.15)))
                pagina.dx = e.x - (e.x - pagina.dx) * pagina.zoom / antes
                pagina.dy = e.y - (e.y - pagina.dy) * pagina.zoom / antes
                tela.requestPaint()
            }
        }

        Row {
            id: filtros
            x: 10; y: 10
            spacing: 4
            Repeater {
                model: [["tudo", "Tudo"], ["memoria", "Memória"], ["dev", "DEV RAG"]]
                delegate: Botao {
                    required property var modelData
                    objectName: "filtro_" + modelData[0]
                    height: 28
                    texto: modelData[1]
                    tipo: pagina.filtro === modelData[0] ? "normal" : "discreto"
                    onAcionado: pagina.filtro = modelData[0]
                }
            }
            Botao {
                objectName: "alternar3d"
                height: 28
                texto: pagina.em3d ? "2D" : "3D"
                Accessible.name: pagina.em3d ? "Ver em 2D" : "Ver em 3D"
                onAcionado: pagina.em3d = !pagina.em3d
            }
            Botao {
                objectName: "esquecerUltron"
                visible: pagina.memoria.itens.some(i => i.ultron === true)
                height: 28
                texto: "Esquecer Ultron"; destaque: "#f08a92"
                onAcionado: ponte.enviar("MEMORIA_ESQUECER_ULTRON", {})
            }
        }
        // vazio ou sem o modelo de memória
        Column {
            visible: pagina.vistos === 0
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 420)
            spacing: 6
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: pagina.erros !== "" ? "A memória não está funcionando" : pagina.filtro === "dev" ? "DEV RAG vazio" : "Nada guardado ainda"
                color: "#e8ebf0"
                font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: pagina.erros !== "" ? pagina.erros
                      : pagina.filtro === "dev" ? pagina.comoEncher
                      : "Diga ao agente \"lembra que...\", converse com ele, ou escreva uma lembrança ao lado. Cada lembrança vira um ponto aqui."
                textFormat: Text.PlainText
                color: "#a3a9b8"
                font { family: "Segoe UI"; pixelSize: 13 }
            }
        }

        // legenda
        Column {
            id: legenda
            anchors { left: parent.left; leftMargin: 14; right: parent.right; rightMargin: 14; bottom: parent.bottom; bottomMargin: 12 }
            spacing: 4
            // uma memória com erro não esconde a outra
            Text {
                visible: pagina.erros !== "" && pagina.vistos > 0
                width: parent.width
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                text: pagina.erros
                textFormat: Text.PlainText
                color: "#f08a92"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
            Repeater {
                model: ["memoria", "dev"]
                delegate: Flow {
                    id: daMemoria
                    required property string modelData
                    visible: pagina.mostra(modelData) && pagina.quantos[modelData] > 0
                    width: legenda.width
                    spacing: 10
                    Repeater {
                        model: pagina.tipos[daMemoria.modelData]
                        delegate: Row {
                            required property string modelData
                            spacing: 5
                            Rectangle { width: 8; height: 8; radius: daMemoria.modelData === "dev" ? 0 : 4; anchors.verticalCenter: parent.verticalCenter; color: pagina.cores[parent.modelData] }
                            Text { text: pagina.nomes[parent.modelData]; color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 } }
                        }
                    }
                }
            }
            Row {
                objectName: "legendaUltron"
                visible: pagina.doUltron > 0
                spacing: 5
                Rectangle { width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: pagina.carmesim }
                Text {
                    text: "Ultron: " + pagina.doUltron + " de " + pagina.vistos + " (" + Math.max(1, Math.round(100 * pagina.doUltron / Math.max(1, pagina.vistos))) + "%)"
                    color: "#f08a92"
                    font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
            Text {
                visible: pagina.filtro === "tudo" && pagina.quantos.dev === 0 && pagina.quantos.memoria > 0 && !pagina.memoria.erroDev
                width: parent.width
                wrapMode: Text.Wrap
                text: "DEV RAG vazio. " + pagina.comoEncher
                color: "#8a90a0"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
        Text {
            anchors { right: parent.right; rightMargin: 14; top: parent.top; topMargin: 16 }
            visible: pagina.vistos > 0 && quadro.width > 600
            // onde os dois não cabem lado a lado, a dica quebra em duas linhas
            width: Math.min(implicitWidth, quadro.width - filtros.width - 40)
            horizontalAlignment: Text.AlignRight
            wrapMode: Text.Wrap
            text: pagina.em3d ? "Arraste: girar · Roda do mouse: aproximar · Duplo clique: vista inicial" : "Roda do mouse: aproximar · Duplo clique: ver tudo"
            color: "#6b7180"
            font { family: "Segoe UI"; pixelSize: 12 }
        }
    }

    // ---- ao lado: a lembrança aberta, ou uma nova ----
    Item {
        visible: pagina.vista === "grafo"
        id: lado
        anchors { top: topo.bottom; topMargin: 12; bottom: parent.bottom; right: parent.right; rightMargin: 12 }
        width: 290

        Cartao {
            id: aberta
            visible: pagina.item !== null
            width: parent.width
            titulo: pagina.item ? (pagina.item.rag === "dev" ? "DEV RAG · " : "") + (pagina.nomes[pagina.item.tipo] || "Lembrança") + " · #" + String(pagina.item.id).replace("dev:", "") + (pagina.item.ultron ? " · Ultron" : "") : ""
            texto: pagina.item ? (pagina.item.origem === "conversa" ? "Aprendida numa conversa, " : "Guardada por você, ") + pagina.item.criado
                   + (pagina.item.atualizado && pagina.item.atualizado !== pagina.item.criado ? ". Mudou em " + pagina.item.atualizado : "") : ""
            Rectangle {
                width: parent.width
                // um texto longo rola aqui dentro, para os botões não saírem da janela
                height: Math.min(Math.max(90, editor.contentHeight + 20), Math.max(90, lado.height - 262 - (ligadas.visible ? ligadas.height + 12 : 0)))
                radius: 10
                color: "#0f1115"
                border { width: 1; color: editor.activeFocus ? "#5aa9ff" : "#2a2e38" }
                Rolagem {
                  id: corrida
                  anchors { fill: parent; margins: 10 }
                  contentHeight: editor.height
                  TextEdit {
                    id: editor
                    objectName: "editorLembranca"
                    width: corrida.width - 8
                    height: Math.max(corrida.height, contentHeight)
                    onCursorRectangleChanged: corrida.contentY = Math.max(Math.min(corrida.contentY, cursorRectangle.y), cursorRectangle.y + cursorRectangle.height - corrida.height, 0)
                    wrapMode: TextEdit.Wrap
                    // só outra lembrança, ou outro texto guardado, troca o que está sendo escrito aqui
                    readonly property string salvo: pagina.item ? pagina.item.id + "\n" + pagina.item.texto : ""
                    onSalvoChanged: text = pagina.item ? pagina.item.texto : ""
                    color: "#e8ebf0"
                    selectionColor: "#2b5d93"
                    selectByMouse: true
                    font { family: "Segoe UI"; pixelSize: 14 }
                    activeFocusOnTab: true
                    Accessible.role: Accessible.EditableText
                    Accessible.name: "Texto da lembrança"
                  }
                }
            }
            Seletor {
                id: tipoAberta
                visible: pagina.item !== null && pagina.item.tipo !== "conversa"
                width: parent.width
                rotulo: "Tipo"
                cores: pagina.cores
                direita: true
                opcoes: pagina.opcoesDe(pagina.item && pagina.item.rag === "dev" ? "dev" : "memoria")
                atual: pagina.item ? pagina.item.tipo : "fato"
                onEscolher: (id) => ponte.enviar("MEMORIA_EDITAR", {id: pagina.item.id, tipo: id})
            }
            Chave {
                objectName: "particularAberta"
                width: parent.width
                rotulo: "Particular (não vai para a nuvem)"
                ligada: pagina.item !== null && pagina.item.particular === true
                destaque: "#5aa9ff"
                onMudar: (sim) => ponte.enviar("MEMORIA_EDITAR", {id: pagina.item.id, particular: sim})
            }
            Row {
                spacing: 8
                Botao {
                    objectName: "salvarLembranca"
                    texto: "Salvar"; tipo: "principal"
                    ativo: pagina.item !== null && editor.text.trim() !== "" && editor.text.trim() !== pagina.item.texto
                    onAcionado: ponte.enviar("MEMORIA_EDITAR", {id: pagina.item.id, texto: editor.text.trim()})
                }
                Botao {
                    objectName: "esquecerLembranca"
                    texto: "Esquecer"; destaque: "#f08a92"
                    onAcionado: { var id = pagina.item.id; pagina.escolhida = null; ponte.enviar("MEMORIA_APAGAR", {id: id}) }
                }
                Botao { texto: "Fechar"; tipo: "discreto"; onAcionado: pagina.escolhida = null }
            }
            Text {
                id: ligadas
                visible: pagina.item !== null && lado.height > 430 && (pagina.vizinhos[pagina.escolhida] || []).length > 0
                width: parent.width
                wrapMode: Text.Wrap
                text: "Ligada a: " + (pagina.vizinhos[pagina.escolhida] || []).map(v => pagina.porId[v] ? pagina.resumo(pagina.porId[v].texto, 40) : "").join(" · ")
                textFormat: Text.PlainText
                color: "#8a90a0"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
        }

        Cartao {
            id: novo
            property string rag: "memoria"                    // para onde vai
            onRagChanged: tipoNova.valor = rag === "dev" ? "estilo" : "fato"
            visible: pagina.item === null
            width: parent.width
            titulo: "Nova anotação"
            texto: rag === "dev" ? "Uma frase sobre como você programa. Vai junto nas tarefas de código." : "Uma frase sobre você que o agente deve saber em todas as conversas."
            Row {
                spacing: 6
                Repeater {
                    model: ["memoria", "dev"]
                    delegate: Botao {
                        required property string modelData
                        objectName: "nova_" + modelData
                        texto: pagina.nomesDosRags[modelData]
                        tipo: novo.rag === modelData ? "normal" : "discreto"
                        onAcionado: novo.rag = modelData
                    }
                }
            }
            CampoLinha {
                id: nova
                objectName: "novaLembranca"
                width: parent.width
                dica: novo.rag === "dev" ? "Ex.: Nomes de funções em português" : "Ex.: Sou alérgico a camarão"
                onEnviado: (t) => guardar.acionado()
            }
            Seletor {
                id: tipoNova
                width: parent.width
                rotulo: "Tipo"
                cores: pagina.cores
                property string valor: "fato"
                direita: true
                opcoes: pagina.opcoesDe(novo.rag)
                atual: valor
                onEscolher: (id) => valor = id
            }
            Chave {
                id: particularNova
                objectName: "particularNova"
                width: parent.width
                rotulo: "Particular (não vai para a nuvem)"
                destaque: "#5aa9ff"
                onMudar: (sim) => ligada = sim
            }
            Botao {
                id: guardar
                objectName: "guardarLembranca"
                texto: "Guardar"; tipo: "principal"
                ativo: nova.texto.trim() !== ""
                onAcionado: { if (!ativo) return; ponte.enviar("MEMORIA_ADICIONAR", Object.assign({texto: nova.texto.trim(), tipo: tipoNova.valor, rag: novo.rag},
                                             particularNova.ligada ? {particular: true} : {})); nova.texto = ""; particularNova.ligada = false }
            }
            Text {
                visible: lado.height > 420
                width: parent.width
                wrapMode: Text.Wrap
                text: pagina.memoria.modelo ? "Tudo fica neste PC. Busca pelo sentido com " + pagina.memoria.modelo + "." : "Tudo fica neste PC."
                textFormat: Text.PlainText
                color: "#6b7180"
                font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
    }

    // ---- memória base: poucos blocos que vão inteiros em toda conversa ----
    Rolagem {
        id: vistaBase
        objectName: "vistaBase"
        visible: pagina.vista === "base"
        anchors { top: topo.bottom; topMargin: 12; bottom: parent.bottom; left: parent.left; right: parent.right; rightMargin: 12 }
        contentHeight: colunaBase.height + 12
        Column {
            id: colunaBase
            width: vistaBase.width - 12
            spacing: 12
            // ---- personalidades: quem o agente é, em cada relógio ----
            Item {
                width: parent.width
                height: Math.max(cabecaPessoas.height, adicionarPessoa.height)
                Column {
                    id: cabecaPessoas
                    anchors { left: parent.left; right: adicionarPessoa.left; rightMargin: 16 }
                    spacing: 2
                    Text { text: "Personalidades"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
                    Text {
                        width: parent.width
                        wrapMode: Text.Wrap
                        text: idsPessoas.count - 2 >= pagina.limites.quantas ? "Cabem " + pagina.limites.quantas + " criadas por você. Apague uma para adicionar outra."
                              : "Quem o agente é, em cada relógio. Você escolhe a de cada um em Apps > Relógio > Configurar."
                        color: "#a3a9b8"
                        font { family: "Segoe UI"; pixelSize: 13 }
                    }
                }
                Botao {
                    id: adicionarPessoa
                    objectName: "adicionarPersonalidade"
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    texto: "+ Adicionar"; tipo: "principal"
                    Accessible.name: "Adicionar personalidade"
                    ativo: !formPessoa.visible && idsPessoas.count - 2 < pagina.limites.quantas
                    onAcionado: { formPessoa.visible = true; nomeNova.focar() }
                }
            }
            Cartao {
                id: formPessoa
                objectName: "formPersonalidade"
                property string enviado: ""              // o nome que foi para o agente: o formulário fecha quando ela aparece na lista
                readonly property string problema: pagina.problemaDa("", nomeNova.texto, textoNova.texto, chamadaNova.texto)
                function fechar() { visible = false; enviado = ""; nomeNova.texto = ""; textoNova.texto = ""; chamadaNova.texto = "" }
                visible: false
                width: parent.width
                titulo: "Nova personalidade"
                Row {
                    width: parent.width
                    spacing: 12
                    CampoLinha { id: nomeNova; objectName: "nomeNova"; width: (parent.width - 12) / 2; rotulo: "Nome"; dica: "Ex.: Tia Benta" }
                    CampoLinha {
                        id: chamadaNova; objectName: "chamadaNova"; width: (parent.width - 12) / 2
                        rotulo: "Palavra que acorda (opcional)"; dica: "Ex.: Benta. Vazia: o nome da aba Voz"
                    }
                }
                TextoPessoa {
                    id: textoNova
                    width: parent.width
                    nomeDoCampo: "textoNova"
                    limite: pagina.limites.texto
                    exemplo: "Ex.: Você é a Tia Benta, uma avó do interior: carinhosa, calma e cheia de ditados. Responda em uma ou duas frases, "
                             + "chame a pessoa de meu bem e dê um conselho só quando pedirem."
                    onCursor: (y, altura) => pagina.mostrarNaBase(textoNova, y, altura)
                }
                Text {
                    visible: formPessoa.problema !== ""
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: formPessoa.problema
                    color: "#f08a92"
                    font { family: "Segoe UI"; pixelSize: 12 }
                }
                Row {
                    spacing: 8
                    Botao {
                        objectName: "criarPersonalidade"
                        texto: "Criar"; tipo: "principal"
                        ativo: formPessoa.problema === "" && nomeNova.texto.trim() !== "" && textoNova.texto.trim() !== ""
                        onAcionado: {
                            formPessoa.enviado = pagina.umaLinha(nomeNova.texto)
                            ponte.enviar("PERSONALIDADE_ADICIONAR", {nome: formPessoa.enviado, texto: textoNova.texto.trim(), chamada: pagina.umaLinha(chamadaNova.texto)})
                        }
                    }
                    Botao { objectName: "cancelarPersonalidade"; texto: "Cancelar"; tipo: "discreto"; onAcionado: formPessoa.fechar() }
                }
            }
            Repeater {
                model: idsPessoas
                delegate: Cartao {
                    id: pessoa
                    required property string pessoaId
                    readonly property var p: pagina.pessoas.find(p => p.id === pessoaId) || ({nome: "", texto: "", chamada: "", fixa: true, padrao: true, vale: false, relogios: []})
                    readonly property bool jarvis: pessoaId === "jarvis"
                    readonly property bool aberta: pagina.pessoaAberta === pessoaId
                    readonly property bool mudou: !jarvis && (textoDela.texto.trim() !== p.texto.trim() || pagina.umaLinha(chamadaDela.texto) !== p.chamada
                                                              || !p.fixa && pagina.umaLinha(nomeDela.texto) !== p.nome)
                    readonly property string problema: mudou ? pagina.problemaDa(pessoaId, p.fixa ? p.nome : nomeDela.texto, textoDela.texto, chamadaDela.texto) : ""
                    objectName: "pessoa_" + pessoaId
                    width: colunaBase.width
                    Item {
                        width: parent.width
                        height: Math.max(sobreEla.height, abrirPessoa.height)
                        Column {
                            id: sobreEla
                            anchors { left: parent.left; right: abrirPessoa.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                            spacing: 3
                            Row {
                                spacing: 10
                                Text {
                                    text: pessoa.p.nome
                                    textFormat: Text.PlainText
                                    color: pessoa.pessoaId === "ultron" ? "#f08a92" : "#e8ebf0"
                                    font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
                                }
                                Text {
                                    visible: pessoa.p.vale
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "Valendo agora"
                                    color: "#4cc38a"
                                    font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                                }
                                Text {
                                    visible: pessoa.mudou && !pessoa.aberta
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: "Mudança não salva"
                                    color: "#f0c24b"
                                    font { family: "Segoe UI"; pixelSize: 12 }
                                }
                            }
                            Text {
                                width: parent.width
                                wrapMode: Text.Wrap
                                text: "Acorda " + (pessoa.p.chamada ? "por \"" + pessoa.p.chamada + "\"" : "pelo nome da aba Voz") + " · "
                                      + (pessoa.p.relogios.length === 0 ? "Em nenhum relógio" : (pessoa.p.relogios.length === 1 ? "Relógio " : "Relógios ") + pessoa.p.relogios.join(", "))
                                textFormat: Text.PlainText
                                color: "#a3a9b8"
                                font { family: "Segoe UI"; pixelSize: 12 }
                            }
                            Text {
                                visible: !pessoa.aberta
                                width: parent.width
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                text: pessoa.jarvis ? "O texto dela é o bloco \"Quem você é\", mais abaixo nesta página." : pagina.umaLinha(pessoa.p.texto)
                                textFormat: Text.PlainText
                                color: "#7d8494"
                                font { family: "Segoe UI"; pixelSize: 13 }
                            }
                        }
                        Botao {
                            id: abrirPessoa
                            objectName: "abrirPessoa_" + pessoa.pessoaId
                            anchors { right: parent.right; top: parent.top }
                            texto: pessoa.jarvis ? "Ir para o bloco" : pessoa.aberta ? "Recolher" : "Editar"
                            Accessible.name: texto + " " + pessoa.p.nome
                            onAcionado: {
                                if (pessoa.jarvis) return pagina.verJeito()
                                pagina.pessoaAberta = pessoa.aberta ? "" : pessoa.pessoaId
                                if (pessoa.aberta) Qt.callLater(() => pagina.mostrarNaBase(pessoa, 0, Math.min(pessoa.height, vistaBase.height - 24)))    // depois que ele cresceu
                            }
                        }
                    }
                    Column {
                        visible: pessoa.aberta && !pessoa.jarvis
                        width: parent.width
                        spacing: 12
                        Row {
                            width: parent.width
                            spacing: 12
                            CampoLinha {
                                id: nomeDela
                                objectName: "nome_" + pessoa.pessoaId
                                visible: !pessoa.p.fixa
                                width: (parent.width - 12) / 2
                                rotulo: "Nome"; valor: pessoa.p.nome
                            }
                            CampoLinha {
                                id: chamadaDela
                                objectName: "chamada_" + pessoa.pessoaId
                                width: (parent.width - 12) / 2
                                rotulo: "Palavra que acorda"; dica: "Vazia: o nome da aba Voz"; valor: pessoa.p.chamada
                            }
                        }
                        TextoPessoa {
                            id: textoDela
                            width: parent.width
                            nomeDoCampo: "texto_" + pessoa.pessoaId
                            limite: pagina.limites.texto
                            salvo: pessoa.p.texto
                            onCursor: (y, altura) => pagina.mostrarNaBase(textoDela, y, altura)
                        }
                        Text {
                            visible: pessoa.problema !== ""
                            width: parent.width
                            wrapMode: Text.Wrap
                            text: pessoa.problema
                            color: "#f08a92"
                            font { family: "Segoe UI"; pixelSize: 12 }
                        }
                        Row {
                            spacing: 8
                            Botao {
                                objectName: "salvarPessoa_" + pessoa.pessoaId
                                texto: "Salvar"; tipo: "principal"
                                ativo: pessoa.mudou && pessoa.problema === "" && textoDela.texto.trim() !== "" && (pessoa.p.fixa || nomeDela.texto.trim() !== "")
                                onAcionado: ponte.enviar("PERSONALIDADE_EDITAR", Object.assign({id: pessoa.pessoaId, texto: textoDela.texto.trim(), chamada: pagina.umaLinha(chamadaDela.texto)},
                                                                                               pessoa.p.fixa ? {} : {nome: pagina.umaLinha(nomeDela.texto)}))
                            }
                            Botao {
                                objectName: "descartarPessoa_" + pessoa.pessoaId
                                visible: pessoa.mudou
                                texto: "Descartar mudanças"; tipo: "discreto"
                                onAcionado: { nomeDela.voltar(); chamadaDela.voltar(); textoDela.texto = pessoa.p.texto }
                            }
                            Botao {
                                objectName: "padraoPessoa_" + pessoa.pessoaId
                                visible: pessoa.p.fixa && !pessoa.p.padrao
                                texto: "Voltar ao padrão"; tipo: "discreto"
                                onAcionado: ponte.enviar("PERSONALIDADE_PADRAO", {id: pessoa.pessoaId})
                            }
                            Botao {
                                objectName: "apagarPessoa_" + pessoa.pessoaId
                                visible: !pessoa.p.fixa
                                texto: "Apagar"; destaque: "#f08a92"
                                onAcionado: ponte.enviar("PERSONALIDADE_APAGAR", {id: pessoa.pessoaId})
                            }
                        }
                    }
                }
            }

            Column {
                width: parent.width
                topPadding: 8
                spacing: 2
                Text { text: "Em toda conversa"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
                Text {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: "O que o agente sabe em toda conversa, sem precisar procurar. Ele mesmo atualiza quando você pede "
                          + "(\"a partir de agora...\", \"essa semana tô focado em...\"), e você pode mudar aqui."
                    color: "#a3a9b8"
                    font { family: "Segoe UI"; pixelSize: 13 }
                }
            }
            Repeater {
                id: repetidorBase
                model: (pagina.memoria.base || []).length          // e não a lista: o que está sendo escrito num bloco se perderia quando outro muda
                delegate: Cartao {
                    id: bloco
                    required property int index
                    readonly property var modelData: (pagina.memoria.base || [])[index] || ({id: "", titulo: "", texto: "", limite: 0, particular: false, padrao: true})
                    readonly property string salvo: modelData.texto          // só muda quando o texto guardado muda: aí o campo acompanha
                    onSalvoChanged: campoBase.text = salvo
                    function focar() { campoBase.forceActiveFocus() }
                    width: colunaBase.width
                    height: conteudo.height + 32
                    Column {
                        id: conteudo
                        x: 16; y: 16
                        width: parent.width - 32
                        spacing: 8
                        Item {
                            width: parent.width; height: 20
                            Text {
                                text: bloco.modelData.titulo
                                color: "#e8ebf0"
                                font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold }
                            }
                            Text {
                                anchors.right: parent.right
                                text: (bloco.modelData.particular ? "Particular: só para o modelo local" : "Em toda conversa")
                                      + " · " + campoBase.length + "/" + bloco.modelData.limite
                                color: campoBase.length > bloco.modelData.limite ? "#f08a92" : "#7d8494"
                                font { family: "Segoe UI"; pixelSize: 12 }
                            }
                        }
                        Rectangle {
                            width: parent.width
                            height: Math.max(64, campoBase.contentHeight + 20)
                            radius: 10
                            color: "#0f1115"
                            border { width: 1; color: campoBase.activeFocus ? "#5aa9ff" : "#2a2e38" }
                            TextEdit {
                                id: campoBase
                                objectName: "base_" + bloco.modelData.id
                                anchors { fill: parent; margins: 10 }
                                wrapMode: TextEdit.Wrap
                                color: "#e8ebf0"
                                selectionColor: "#2b5d93"
                                selectByMouse: true
                                font { family: "Segoe UI"; pixelSize: 13 }
                                activeFocusOnTab: true
                                Accessible.role: Accessible.EditableText
                                Accessible.name: bloco.modelData.titulo
                                Text {
                                    visible: !campoBase.text && !campoBase.activeFocus
                                    text: bloco.modelData.id === "foco" ? "Vazio. Ex.: Ana está lançando um site esta semana." : "Vazio."
                                    color: "#5d6474"
                                    font: campoBase.font
                                }
                            }
                        }
                        Row {
                            spacing: 8
                            Botao {
                                objectName: "salvarBase_" + bloco.modelData.id
                                texto: "Salvar"; tipo: "principal"
                                ativo: campoBase.text.trim() !== bloco.modelData.texto && campoBase.text.length <= bloco.modelData.limite
                                onAcionado: ponte.enviar("MEMORIA_BASE", {bloco: bloco.modelData.id, texto: campoBase.text})
                            }
                            Botao {
                                visible: !bloco.modelData.padrao
                                texto: "Voltar ao padrão"; tipo: "discreto"
                                onAcionado: ponte.enviar("MEMORIA_BASE", {bloco: bloco.modelData.id, padrao: true})
                            }
                        }
                    }
                }
            }
        }
    }
}
