import QtQuick

// A limpeza no app E-mail: as regras e categorias à esquerda, a sugestão de categorias ou a simulação à direita. Nada muda na caixa antes de a pessoa confirmar.
Item {
    id: pagina
    property bool estreita: false              // uma coluna por vez, escolhida nas duas abas do alto
    property string aba: "limpar"              // "limpar" ou "regras", só na estreita
    readonly property int alto: estreita ? 44 : 0
    property var contas: []
    property var regras: []
    property var proteger: []
    property var aprendido: ({ligado: true, lista: []})     // lista: [{id, texto, vale}]
    property var planos: ({})                  // {conta: {id, vistos, ficam, estrela, criar, resumo, itens}}
    property var ultimas: ({})                 // {conta: {id, quando, quantos}}
    property string conta: ""
    property string ocupado: ""                // "", "simular", "completa", "limpar", "desfazer" ou "sugerir"
    property string andamento: ""
    property string editando: ""               // o id da regra aberta, ou "nova"
    property string certeza: ""                // "limpar", "desfazer" ou "apagar"
    property var proposta: null                // {id, vistos, comRegra, sobram, semModelo, categorias: [{id, nome, existe, quantos, quem}]}
    property var semEssas: ({})                // as categorias que a pessoa desmarcou
    property var nomes: ({})                   // {id: o nome que a pessoa escreveu}
    property var trocados: ({})                // {g: ligado} os grupos da limpeza completa que a pessoa mudou
    property var fora: ({})                    // os itens que a pessoa tirou da lista
    readonly property var plano: proposta ? null : planos[conta] || null
    readonly property var ultima: ultimas[conta] || null
    readonly property var mostrados: !plano ? [] : !plano.completa ? plano.itens : plano.itens.filter(i => liga(plano.grupos[i.g]))
    readonly property var vao: mostrados.filter(i => !fora[i.i])
    readonly property int paraLixeira: vao.filter(i => !i.destino).length

    onContasChanged: if (!contas.some(c => c.id === conta)) conta = contas.length ? contas[0].id : ""
    onContaChanged: { fora = {}; trocados = {}; certeza = "" }
    onVisibleChanged: { certeza = ""; if (visible) ponte.enviar("EMAIL_LIMPEZA_VER", {}) }

    function receber(d) {
        var antes = plano ? plano.id : ""
        if ((proposta ? proposta.id : "") !== (d.proposta ? d.proposta.id : "")) { semEssas = {}; nomes = {} }
        proposta = d.proposta || null
        aprendido = d.aprendido || {ligado: true, lista: []}
        regras = d.regras; proteger = d.proteger; planos = d.planos; ultimas = d.ultimas
        if ((plano ? plano.id : "") !== antes) { fora = {}; trocados = {}; certeza = "" }
    }
    function juntar(d) {                       // uma lista grande vem em pedaços
        var p = planos[d.conta]
        if (!p || p.id !== d.id) return
        var t = Object.assign({}, planos)
        t[d.conta] = Object.assign({}, p, {itens: p.itens.concat(d.itens)})
        planos = t
    }
    onPropostaChanged: if (proposta) aba = "limpar"
    function encurtar(t) { return !estreita || t.length <= 21 ? t : t.slice(0, 11) + "…" + t.slice(-9) }
    function pedir(o, acao, dados) { ocupado = o; aba = "limpar"; andamento = ""; certeza = ""; ponte.enviar(acao, dados) }
    function liga(g) { return trocados[g.g] === undefined ? !g.sua : trocados[g.g] }     // o que sai de uma pasta da pessoa vem desligado
    function resumo(r) {
        var p = []
        if (r.marcador) p.push(r.marcador)
        if (r.contas || r.porConta) p.push("por conta")
        if (r.dias) p.push("lixeira em " + r.dias + " dias")
        return p.join(", ")
    }

    function sobreCompleta(p) {
        return "Olhei " + p.vistos + " e-mails na entrada e " + p.olhados + " em " + p.pastas + " pastas. "
            + (!p.grupos.length ? "Está tudo no lugar." : p.grupos.some(g => g.sua) ? "O que sairia das pastas que você mesmo fez vem desligado: ligue só o que quiser mudar." : "Desligue o que não quiser mudar.")
            + (p.criar.length ? " Marcadores novos: " + p.criar.join(", ") + "." : "")
            + (p.puladas.length ? " Não consegui abrir: " + p.puladas.join(", ") + "." : "")
            + (p.cortado ? " Outros " + p.cortado + " ficam para a próxima vez." : "")
            + (p.sobraram ? " " + p.sobraram : "")
    }
    function porConta(r) {                     // onde uma regra muda de uma conta para outra
        var nome = id => { var c = contas.find(c => c.id === id); return c ? (c.nome || c.endereco) : "" }
        var p = Object.keys(r.porConta || {}).filter(nome).map(id => "em " + nome(id) + " usa " + r.porConta[id])
        if (r.contas) p.push("vale só em " + r.contas.map(nome).filter(x => x).join(", "))
        return p.join(", ")
    }

    component Rotulo: Text {
        width: parent ? parent.width : 0
        wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
    }

    // ---- abas da janela estreita ----
    Row {
        visible: pagina.estreita
        spacing: 6
        Botao { objectName: "abaLimpar"; tipo: pagina.aba === "limpar" ? "normal" : "discreto"; texto: pagina.proposta ? "Sugestões" : "Limpar"; onAcionado: pagina.aba = "limpar" }
        Botao { objectName: "abaRegras"; tipo: pagina.aba === "regras" ? "normal" : "discreto"; texto: "Regras e categorias"; onAcionado: pagina.aba = "regras" }
    }

    // ---- regras ----
    Text { id: titulo; visible: !pagina.estreita; text: "Regras e categorias"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
    EmailRolagem {
        id: esquerda
        visible: !pagina.estreita || pagina.aba === "regras"
        anchors { top: parent.top; topMargin: pagina.estreita ? pagina.alto : titulo.height + 10; left: parent.left; bottom: parent.bottom }
        width: pagina.estreita ? parent.width : Math.max(260, Math.min(330, parent.width * 0.42))
        contentHeight: coluna.implicitHeight
        Column {
            id: coluna
            width: esquerda.width - 10
            spacing: 8
            Botao {
                objectName: "sugerirCategorias"
                width: parent.width
                ativo: pagina.contas.length > 0 && !pagina.ocupado
                texto: pagina.ocupado === "sugerir" ? "Olhando os e-mails..." : "Sugerir categorias"
                onAcionado: pagina.pedir("sugerir", "EMAIL_CATEGORIAS_SUGERIR", {})
            }
            Rotulo { text: "Vale a primeira regra que servir, e as categorias amplas por último. O resto fica na caixa de entrada, e o que tem estrela também." }
            Repeater {
                model: pagina.regras.concat(pagina.editando === "nova" ? [{id: "nova", nome: "", tipo: "", marcador: "", dias: 0, remetentes: [], palavras: [], ligada: true}] : [])
                delegate: Rectangle {
                    id: cartao
                    required property var modelData
                    readonly property bool aberto: pagina.editando === modelData.id
                    objectName: "regra_" + modelData.id
                    width: coluna.width; height: dentro.implicitHeight + 20; radius: 12
                    color: "#1c1f26"
                    Column {
                        id: dentro
                        x: 12; y: 10; width: parent.width - 24
                        spacing: 8
                        Item {
                            visible: cartao.modelData.id !== "nova"
                            width: parent.width; height: 40
                            Chave {
                                width: 40
                                ligada: cartao.modelData.ligada
                                Accessible.name: "Regra " + cartao.modelData.nome
                                onMudar: (sim) => ponte.enviar("EMAIL_LIMPEZA_REGRA", {id: cartao.modelData.id, ligada: sim})
                            }
                            Text { x: 48; width: parent.width - 48 - mudar.width; elide: Text.ElideRight; text: cartao.modelData.nome; textFormat: Text.PlainText; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold } }
                            Text { x: 48; y: 20; width: parent.width - 48 - mudar.width; elide: Text.ElideRight; text: pagina.resumo(cartao.modelData); textFormat: Text.PlainText; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 } }
                            Botao {
                                id: mudar
                                objectName: "mudar_" + cartao.modelData.id
                                anchors.right: parent.right; tipo: "discreto"; texto: cartao.aberto ? "Fechar" : "Mudar"
                                onAcionado: { pagina.certeza = ""; pagina.editando = cartao.aberto ? "" : cartao.modelData.id }
                            }
                        }
                        Loader {
                            active: cartao.aberto; visible: active
                            width: parent.width
                            sourceComponent: Column {
                                spacing: 8
                                CampoLinha { id: cNome; objectName: "regraNome"; width: parent.width; rotulo: "Nome"; valor: cartao.modelData.nome }
                                CampoLinha { id: cMarcador; objectName: "regraMarcador"; width: parent.width; rotulo: "Marcador"; valor: cartao.modelData.marcador; dica: "Ads" }
                                CampoLinha { id: cDias; objectName: "regraDias"; width: parent.width; rotulo: "Dias até a lixeira (0 = nunca)"; valor: String(cartao.modelData.dias) }
                                Rotulo { visible: text !== ""; text: { var t = pagina.porConta(cartao.modelData); return t ? t.charAt(0).toUpperCase() + t.slice(1) + ". Se trocar o marcador, ele passa a valer em todas as contas." : "" } }
                                Rotulo { visible: cartao.modelData.tipo !== ""; text: "Já reconhece sozinha: " + ({propaganda: "propaganda", verificacao: "códigos e confirmações", alerta: "alertas de segurança e avisos"}[cartao.modelData.tipo] || "serviços e assuntos conhecidos desta categoria") + ". Os campos abaixo somam a isso." }
                                CampoLinha { id: cRemetentes; objectName: "regraRemetentes"; width: parent.width; rotulo: "Remetentes ou domínios, com vírgula"; valor: cartao.modelData.remetentes.join(", "); dica: "usp.br, avisos@banco.com" }
                                CampoLinha { id: cPalavras; objectName: "regraPalavras"; width: parent.width; rotulo: "Palavras do assunto, com vírgula"; valor: cartao.modelData.palavras.join(", ") }
                                Flow {
                                    width: parent.width; spacing: 6
                                    Botao {
                                        objectName: "salvarRegra"
                                        tipo: "principal"; texto: "Salvar"
                                        onAcionado: ponte.enviar("EMAIL_LIMPEZA_REGRA", {id: cartao.modelData.id === "nova" ? null : cartao.modelData.id, nome: cNome.texto, marcador: cMarcador.texto,
                                                                 dias: cDias.texto, remetentes: cRemetentes.texto, palavras: cPalavras.texto})
                                    }
                                    Botao {
                                        texto: cartao.modelData.id === "nova" ? "Cancelar" : pagina.certeza === "apagar" ? "Sim, apagar a regra" : "Apagar"
                                        onAcionado: {
                                            if (cartao.modelData.id === "nova") pagina.editando = ""
                                            else if (pagina.certeza !== "apagar") pagina.certeza = "apagar"
                                            else { pagina.certeza = ""; pagina.editando = ""; ponte.enviar("EMAIL_LIMPEZA_APAGAR", {id: cartao.modelData.id}) }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Botao { objectName: "novaRegra"; visible: pagina.editando !== "nova"; texto: "Nova regra"; onAcionado: pagina.editando = "nova" }
            CampoLinha {
                id: nunca
                objectName: "proteger"
                width: parent.width
                rotulo: "Nunca mexer em (remetentes ou domínios)"; dica: "chefe@empresa.com"
                valor: pagina.proteger.join(", ")
            }
            Botao { visible: nunca.mudou; texto: "Salvar"; onAcionado: ponte.enviar("EMAIL_LIMPEZA_PROTEGER", {lista: nunca.texto}) }
            Item { width: 1; height: 6 }
            Text { text: "O que aprendi com você"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 15; weight: Font.DemiBold } }
            Item {
                width: parent.width; height: Math.max(26, sobreAprender.implicitHeight)
                Chave { objectName: "aprender"; width: 40; ligada: pagina.aprendido.ligado; Accessible.name: "Aprender com o que eu tiro e desfaço"; onMudar: (sim) => ponte.enviar("EMAIL_APRENDIDO_LIGAR", {ligado: sim}) }
                Rotulo { id: sobreAprender; x: 48; width: parent.width - 48; text: "Aprender com o que você tira da lista, recusa ou desfaz. Fica só neste PC." }
            }
            Rotulo { visible: !pagina.aprendido.lista.length; text: "Nada ainda." }
            Repeater {
                model: pagina.aprendido.lista
                delegate: Item {
                    id: saber
                    required property var modelData
                    width: coluna.width; height: Math.max(esquecer.height, frase.implicitHeight)
                    Rotulo { id: frase; width: parent.width - esquecer.width - 6; anchors.verticalCenter: parent.verticalCenter; text: saber.modelData.texto + "."; color: saber.modelData.vale ? "#d8dbe2" : "#8a90a0" }
                    Botao {
                        id: esquecer
                        objectName: "esquecer_" + saber.modelData.id
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        tipo: "discreto"; texto: "Esquecer"
                        onAcionado: ponte.enviar("EMAIL_APRENDIDO_ESQUECER", {ids: [saber.modelData.id]})
                    }
                }
            }
        }
    }

    // ---- sugestão de categorias ----
    EmailRolagem {
        id: sugestao
        visible: !!pagina.proposta && (!pagina.estreita || pagina.aba === "limpar")
        anchors { top: parent.top; topMargin: pagina.alto; left: parent.left; leftMargin: pagina.estreita ? 0 : esquerda.width + 18; right: parent.right; rightMargin: -12; bottom: parent.bottom }
        contentWidth: width - 12
        contentHeight: pagina.estreita ? Math.max(height, cabeca.height + botoes.height + 142) : height          // janela baixa: rola tudo junto
        interactive: contentHeight > height
        clip: contentHeight > height
        readonly property var sugeridas: pagina.proposta ? pagina.proposta.categorias : []
        readonly property int marcadas: sugeridas.filter(c => !pagina.semEssas[c.id]).length
        Column {
            id: cabeca
            width: parent.width; spacing: 4
            Text { text: "Categorias sugeridas"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
            Rotulo {
                text: !pagina.proposta ? "" : (sugestao.sugeridas.length ? "Valem para todas as contas. Desmarque as que não quiser e troque os nomes se preferir. As que você desmarcar não voltam a ser sugeridas. " : "Nenhuma categoria nova vale a pena. ")
                    + "De " + pagina.proposta.vistos + " e-mails, " + pagina.proposta.comRegra + " já têm regra e " + pagina.proposta.sobram + " ficam na caixa de entrada."
                    + (pagina.proposta.semModelo ? " O modelo Local não estava disponível, e " + pagina.proposta.semModelo + " remetentes desconhecidos ficaram de fora." : "")
                    + (pagina.proposta.recusadas.length ? " Não sugeri " + pagina.proposta.recusadas.join(", ") + ", porque você não quis antes." : "")
            }
        }
        Rolagem {
            id: rolagem
            anchors { top: cabeca.bottom; topMargin: 12; left: parent.left; right: parent.right; bottom: botoes.top; bottomMargin: 10 }
            contentHeight: linhas.implicitHeight
            Column {
                id: linhas
                width: rolagem.width - 12
                spacing: 10
                Repeater {
                    model: sugestao.sugeridas
                    delegate: Item {
                        id: linha
                        required property var modelData
                        width: linhas.width; height: 58
                        Chave {
                            width: 40; y: 26
                            objectName: "quer_" + linha.modelData.id
                            ligada: !pagina.semEssas[linha.modelData.id]
                            Accessible.name: "Categoria " + linha.modelData.nome
                            onMudar: (sim) => { var s = Object.assign({}, pagina.semEssas); if (sim) delete s[linha.modelData.id]; else s[linha.modelData.id] = true; pagina.semEssas = s }
                        }
                        CampoLinha {
                            x: 52; width: parent.width - 52
                            objectName: "nome_" + linha.modelData.id
                            opacity: pagina.semEssas[linha.modelData.id] ? 0.5 : 1
                            ativo: !linha.modelData.existe && !linha.modelData.sua && !pagina.semEssas[linha.modelData.id]
                            rotulo: linha.modelData.quantos + (linha.modelData.quantos === 1 ? " e-mail" : " e-mails") + (linha.modelData.existe ? " novos na que já existe: " : linha.modelData.sua ? ", na sua pasta " + linha.modelData.sua + ": " : ": ") + linha.modelData.quem.join(", ")
                            valor: linha.modelData.nome
                            onTextoChanged: { var n = Object.assign({}, pagina.nomes); n[linha.modelData.id] = texto; pagina.nomes = n }
                        }
                    }
                }
            }
        }
        Flow {
            id: botoes
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            spacing: 8
            Botao {
                objectName: "criarCategorias"
                visible: sugestao.marcadas > 0
                tipo: "principal"; ativo: !pagina.ocupado
                texto: sugestao.marcadas === 1 ? "Criar 1 categoria" : "Criar " + sugestao.marcadas + " categorias"
                onAcionado: ponte.enviar("EMAIL_CATEGORIAS_CRIAR", {id: pagina.proposta.id, nomes: pagina.nomes,
                                         escolhidas: sugestao.sugeridas.filter(c => !pagina.semEssas[c.id]).map(c => c.id)})
            }
            Botao { objectName: "descartarCategorias"; tipo: "discreto"; texto: sugestao.sugeridas.length ? "Agora não" : "Voltar"; onAcionado: ponte.enviar("EMAIL_CATEGORIAS_DESCARTAR", {}) }
        }
    }

    // ---- simulação ----
    EmailRolagem {
        id: direita
        z: 1                                   // a lista das contas abre por cima do botão de limpar
        visible: !pagina.proposta && (!pagina.estreita || pagina.aba === "limpar")
        anchors { top: parent.top; topMargin: pagina.alto; left: parent.left; leftMargin: pagina.estreita ? 0 : esquerda.width + 18; right: parent.right; rightMargin: -12; bottom: parent.bottom; bottomMargin: pe.height + 10 }
        contentWidth: width - 12
        contentHeight: !pagina.estreita ? height : Math.max(height, topo.height + 12 + contagem.height
                       + (pagina.plano ? 130 + Math.min(130, colunaGrupos.implicitHeight) : 0))          // janela baixa: rola tudo junto
        interactive: contentHeight > height
        clip: contentHeight > height
        Flow {
            id: topo
            z: 10                              // a lista das contas abre por cima
            width: parent.width; spacing: 8
            Seletor {
                visible: pagina.contas.length > 1
                width: Math.min(240, direita.contentWidth)
                alturaMaxima: pagina.estreita ? Math.max(52, Math.min(264, direita.height - 50)) : 264
                rotulo: "Conta"
                opcoes: pagina.contas.map(c => ({id: c.id, nome: pagina.encurtar(c.nome || c.endereco), resumo: c.endereco}))
                atual: pagina.conta
                onEscolher: (id) => pagina.conta = id
            }
            Botao {
                objectName: "simularLimpeza"
                tipo: pagina.vao.length ? "normal" : "principal"
                ativo: pagina.conta !== "" && !pagina.ocupado
                texto: pagina.ocupado === "simular" ? "Simulando..." : pagina.plano ? "Simular de novo" : "Simular"
                onAcionado: pagina.pedir("simular", "EMAIL_LIMPEZA_SIMULAR", {conta: pagina.conta})
            }
            Botao {
                objectName: "limpezaCompleta"
                visible: !pagina.ocupado || pagina.ocupado === "completa"
                ativo: pagina.conta !== "" && !pagina.ocupado
                texto: pagina.ocupado === "completa" ? "Olhando tudo..." : "Limpeza completa"
                onAcionado: pagina.pedir("completa", "EMAIL_LIMPEZA_SIMULAR", {conta: pagina.conta, completa: true})
            }
            Botao { objectName: "pararLimpeza"; visible: pagina.ocupado !== ""; tipo: "discreto"; texto: "Parar"; onAcionado: ponte.enviar("EMAIL_LIMPEZA_PARAR", {}) }
            Botao {
                objectName: "desfazerLimpeza"
                visible: !!pagina.ultima && (!pagina.ocupado || pagina.ocupado === "desfazer")
                ativo: !pagina.ocupado
                tipo: pagina.certeza === "desfazer" ? "principal" : "discreto"
                texto: pagina.ocupado === "desfazer" ? "Desfazendo..." : pagina.certeza === "desfazer" ? "Sim, trazer " + pagina.ultima.quantos + " de volta" : "Desfazer a última"
                onAcionado: { if (pagina.certeza === "desfazer") pagina.pedir("desfazer", "EMAIL_LIMPEZA_DESFAZER", {conta: pagina.conta, id: pagina.ultima.id}); else pagina.certeza = "desfazer" }
            }
        }
        Column {
            id: contagem
            anchors { top: topo.bottom; topMargin: 12; left: parent.left; right: parent.right }
            spacing: 3
            Rotulo { visible: pagina.andamento !== ""; text: pagina.andamento; color: "#5aa9ff" }
            Rotulo {
                visible: !pagina.plano && !pagina.ocupado
                text: "A simulação mostra para onde cada e-mail iria, sem mexer em nada. Depois você confere a lista e decide.\n\n"
                    + "Simular olha só a caixa de entrada. A limpeza completa olha também todas as pastas, para reorganizar tudo com as regras de hoje. "
                    + "Numa caixa com dezenas de milhares de e-mails, ela pode levar vários minutos. Enviados, Rascunhos, Spam e Lixeira ficam de fora."
            }
            Repeater {
                model: pagina.plano && !pagina.plano.completa ? pagina.plano.resumo : []
                delegate: Rotulo { required property var modelData; color: "#d8dbe2"; text: modelData[0] + ": " + modelData[2] + " para " + (modelData[1] || "a lixeira") }
            }
            Rotulo {
                visible: !!pagina.plano
                text: !pagina.plano ? "" : pagina.plano.completa ? pagina.sobreCompleta(pagina.plano) : (pagina.plano.itens.length ? "" : "Nada para limpar. ") + "Ficam na caixa de entrada: " + pagina.plano.ficam + "." + (pagina.plano.sobraram ? " " + pagina.plano.sobraram : "")
                    + (pagina.plano.criar.length ? " Marcadores novos: " + pagina.plano.criar.join(", ") + "." : "")
            }
        }
        Rolagem {
            id: caixaGrupos
            objectName: "gruposDaLimpeza"
            readonly property var grupos: pagina.plano && pagina.plano.completa ? pagina.plano.grupos : []
            visible: grupos.length > 0
            anchors { top: contagem.bottom; topMargin: visible ? 10 : 0; left: parent.left; right: parent.right }
            height: visible ? Math.min(colunaGrupos.implicitHeight, Math.max(64, (parent.height + 10 - y) * 0.5)) : 0
            contentHeight: colunaGrupos.implicitHeight
            Column {
                id: colunaGrupos
                width: caixaGrupos.width - 12
                Repeater {
                    model: caixaGrupos.grupos
                    delegate: Item {
                        id: grupo
                        required property var modelData
                        width: colunaGrupos.width; height: pagina.estreita ? Math.max(32, rotuloGrupo.implicitHeight + 8) : 32
                        Chave {
                            objectName: "grupo_" + grupo.modelData.g
                            width: 40; anchors.verticalCenter: parent.verticalCenter
                            ligada: pagina.liga(grupo.modelData)
                            ativa: !pagina.ocupado
                            Accessible.name: rotuloGrupo.text
                            onMudar: (sim) => { var t = Object.assign({}, pagina.trocados); t[grupo.modelData.g] = sim; pagina.trocados = t; pagina.certeza = "" }
                        }
                        Rotulo {
                            id: rotuloGrupo
                            x: 48; width: parent.width - 48; anchors.verticalCenter: parent.verticalCenter
                            wrapMode: pagina.estreita ? Text.Wrap : Text.NoWrap; elide: Text.ElideRight
                            color: pagina.liga(grupo.modelData) ? "#d8dbe2" : "#8a90a0"
                            text: grupo.modelData.n + (grupo.modelData.origem ? " de " + grupo.modelData.origem : " da entrada") + " para " + (grupo.modelData.destino || "a lixeira")
                                + (grupo.modelData.sua ? " (pasta sua)" : "")
                        }
                    }
                }
            }
        }
        ListView {
            id: lista
            objectName: "listaDaLimpeza"
            anchors { top: caixaGrupos.bottom; topMargin: 10; left: parent.left; right: parent.right; bottom: parent.bottom }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: pagina.mostrados
            delegate: Item {
                id: item
                required property var modelData
                readonly property bool vai: !pagina.fora[modelData.i]
                width: lista.width; height: 46
                opacity: vai ? 1 : 0.45
                activeFocusOnTab: true
                function trocar() { var f = Object.assign({}, pagina.fora); if (vai) f[modelData.i] = true; else delete f[modelData.i]; pagina.fora = f; pagina.certeza = "" }
                Keys.onSpacePressed: trocar()
                Accessible.role: Accessible.CheckBox
                Accessible.checked: vai
                Accessible.name: quem.text + ", " + sobre.text + ", para " + (modelData.destino || "a lixeira")
                Rectangle {
                    x: 2; width: 16; height: 16; radius: 5
                    anchors.verticalCenter: parent.verticalCenter
                    color: item.vai ? "#5aa9ff" : "transparent"
                    border { width: item.activeFocus ? 2 : 1; color: item.activeFocus ? "#d8dbe2" : "#454c5b" }
                    Text { anchors.centerIn: parent; visible: item.vai; text: "✓"; color: "#0b0c0f"; font { pixelSize: 11; weight: Font.Bold } }
                }
                Text {
                    id: quem
                    anchors { left: parent.left; leftMargin: 28; right: destino.left; rightMargin: 8 }
                    y: 5; elide: Text.ElideRight
                    text: item.modelData.deNome || item.modelData.de; textFormat: Text.PlainText
                    color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 13 }
                }
                Text {
                    id: sobre
                    anchors { left: quem.left; right: destino.left; rightMargin: 8 }
                    y: 24; elide: Text.ElideRight
                    text: (item.modelData.origem ? item.modelData.origem + " · " : "") + (item.modelData.assunto || "(sem assunto)"); textFormat: Text.PlainText
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
                Text {
                    id: destino
                    anchors { right: parent.right; rightMargin: 12 }
                    y: 5
                    text: item.modelData.destino || "Lixeira"; textFormat: Text.PlainText
                    color: item.modelData.destino ? "#4cc38a" : "#f08a92"; font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
                }
                Text {
                    anchors { right: destino.right }
                    y: 24
                    text: item.modelData.data ? Qt.formatDate(new Date(item.modelData.data), "dd/MM/yy") : ""
                    color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 11 }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: item.trocar() }
            }
            Rectangle {
                parent: lista; z: 5
                visible: lista.contentHeight > lista.height + 1
                x: lista.width - 5; y: lista.visibleArea.yPosition * lista.height
                width: 4; radius: 2; height: Math.max(24, lista.visibleArea.heightRatio * lista.height)
                color: "#454c5b"
            }
        }
    }

    // ---- limpar, sempre à vista embaixo da simulação ----
    Column {
        id: pe
        anchors { left: parent.left; leftMargin: direita.anchors.leftMargin; right: parent.right; bottom: parent.bottom }
        visible: direita.visible && (pagina.vao.length > 0 || pagina.ocupado === "limpar")
        height: visible ? implicitHeight : 0
        spacing: 6
        Rotulo { visible: pagina.certeza === "limpar"; text: (pagina.vao.length - pagina.paraLixeira) + " para marcadores e " + pagina.paraLixeira + " para a lixeira. A lixeira do Gmail se esvazia sozinha depois de 30 dias. Até lá dá para desfazer."; color: "#f0c24b" }
        Flow {
            width: parent.width; spacing: 8
            Botao {
                objectName: "limpar"
                tipo: "principal"
                ativo: !pagina.ocupado
                texto: pagina.ocupado === "limpar" ? "Limpando..." : pagina.certeza !== "limpar" ? "Limpar " + pagina.vao.length + (pagina.vao.length === 1 ? " e-mail" : " e-mails")
                     : "Sim, limpar " + pagina.vao.length
                onAcionado: {
                    if (pagina.certeza !== "limpar") pagina.certeza = "limpar"
                    else pagina.pedir("limpar", "EMAIL_LIMPEZA_LIMPAR", {conta: pagina.conta, id: pagina.plano.id, fora: Object.keys(pagina.fora).map(Number),
                                      grupos: pagina.plano.completa ? pagina.plano.grupos.filter(g => pagina.liga(g)).map(g => g.g) : null})
                }
            }
            Botao { visible: pagina.certeza === "limpar"; tipo: "discreto"; texto: "Cancelar"; onAcionado: pagina.certeza = "" }
        }
    }
}
