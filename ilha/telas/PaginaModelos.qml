import QtQuick

// Qual modelo faz cada coisa, e as conexões com os serviços.
Rolagem {
    id: pagina
    property var modelos
    readonly property bool local: modelos.modo === "local"
    contentHeight: tudo.implicitHeight

    function salvar() {
        ponte.enviar("LLM_SALVAR", {
            local: {url: urlLocal.texto, modelo: modeloLocal.texto, modeloVisao: visaoLocal.texto},
            nuvem: {url: urlNuvem.texto, modelo: modeloNuvem.texto, modeloVisao: visaoNuvem.texto, chave: chaveNuvem.tocado ? chaveNuvem.texto : null}})
        chaveNuvem.voltar()
    }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Cartao {
            width: parent.width
            z: 2
            titulo: "Quem faz o quê"
            texto: "A escolha vale na hora e fica salva."
            espaco: 0
            Repeater {
                model: pagina.modelos.papeis.length          // e não a lista: escolher um modelo refaria todos, e o teclado perderia o lugar
                delegate: Item {
                    id: papel
                    required property int index
                    readonly property var modelData: pagina.modelos.papeis[index] || ({id: "", nome: "", descricao: "", opcoes: [], atual: ""})
                    readonly property string problema: seletor.escolhida.problema || ""
                    width: parent ? parent.width : 0; height: 54
                    z: seletor.aberto ? 10 : 1
                    Rectangle { width: parent.width; height: 1; color: "#23262e" }
                    Column {
                        anchors { left: parent.left; right: seletor.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                        spacing: 1
                        Text {
                            text: papel.modelData.nome
                            color: "#e8ebf0"
                            font { family: "Segoe UI"; pixelSize: 13; weight: Font.DemiBold }
                        }
                        Text {
                            width: parent.width
                            elide: Text.ElideRight
                            text: papel.problema ? "Não disponível agora: " + papel.problema : papel.modelData.descricao
                            textFormat: Text.PlainText
                            color: papel.problema ? "#f08a92" : "#a3a9b8"
                            font { family: "Segoe UI"; pixelSize: 12 }
                        }
                    }
                    Seletor {
                        id: seletor
                        objectName: "papel_" + papel.modelData.id
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        width: 280
                        rotulo: papel.modelData.nome
                        direita: true
                        opcoes: papel.modelData.opcoes
                        atual: papel.modelData.atual
                        onEscolher: (id) => ponte.enviar("MODELO", {papel: papel.modelData.id, escolha: id})
                    }
                }
            }
        }

        Row {
            id: conexoes
            width: parent.width
            spacing: 12
            readonly property real altura: Math.max(cartaoLocal.implicitHeight, cartaoNuvem.implicitHeight)
            Cartao {
                id: cartaoLocal
                width: (parent.width - 12) / 2
                height: conexoes.altura
                titulo: "Neste PC"
                texto: pagina.modelos.erroLocal ? "O Ollama não está aberto."
                     : pagina.modelos.instalados.length ? "Instalados no Ollama: " + pagina.modelos.instalados.join(", ") + "." : "Modelos do Ollama."
                CampoLinha { id: modeloLocal; width: parent.width; rotulo: "Modelo"; valor: pagina.modelos.local.modelo }
                CampoLinha { id: visaoLocal; width: parent.width; rotulo: "Modelo que enxerga"; valor: pagina.modelos.local.modeloVisao; dica: "Nenhum" }
                CampoLinha { id: urlLocal; width: parent.width; rotulo: "Endereço"; valor: pagina.modelos.local.url }
                Item {
                    width: parent.width; height: 34
                    z: tempo.aberto ? 10 : 1
                    Text {
                        anchors { left: parent.left; right: tempo.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                        elide: Text.ElideRight
                        text: "Sai da memória depois de"
                        color: "#d8dbe2"
                        font { family: "Segoe UI"; pixelSize: 13 }
                    }
                    Seletor {
                        id: tempo
                        objectName: "tempoRepouso"
                        anchors.right: parent.right
                        width: 180
                        rotulo: "Sai da memória depois de"
                        direita: true
                        opcoes: [["1", "1 minuto", "Libera a placa logo. Cada volta leva uns 10 s."], ["5", "5 minutos", ""], ["10", "10 minutos", "Bom para conversar ao longo do dia."],
                                 ["30", "30 minutos", ""], ["60", "1 hora", "Quase sempre pronto. Ocupa uns 5 GB da placa."]]
                                .map(o => ({id: o[0], nome: o[1], detalhe: "sem uso", resumo: o[2] || "Sem uso. Um jogo libera a placa antes.", problema: ""}))
                        atual: pagina.modelos.minutos
                        onEscolher: (id) => ponte.enviar("REPOUSO", {minutos: id})
                    }
                }
                Chave {
                    width: parent.width
                    destaque: "#5aa9ff"
                    rotulo: "Usar o modelo deste PC"
                    ligada: pagina.local
                    onMudar: (sim) => ponte.enviar("LLM_SALVAR", {modo: sim ? "local" : "nuvem"})
                }
            }
            Cartao {
                id: cartaoNuvem
                width: (parent.width - 12) / 2
                height: conexoes.altura
                titulo: "Nuvem"
                texto: pagina.modelos.erroNuvem || "Groq, OpenAI ou outro serviço compatível."
                CampoLinha { id: modeloNuvem; width: parent.width; rotulo: "Modelo"; valor: pagina.modelos.nuvem.modelo }
                CampoLinha { id: visaoNuvem; width: parent.width; rotulo: "Modelo que enxerga"; valor: pagina.modelos.nuvem.modeloVisao; dica: "Nenhum" }
                CampoLinha { id: urlNuvem; width: parent.width; rotulo: "Endereço"; valor: pagina.modelos.nuvem.url }
                CampoLinha {
                    id: chaveNuvem
                    width: parent.width
                    rotulo: "Chave da API"
                    senha: true
                    dica: pagina.modelos.nuvem.temChave && !tocado ? "Guardada" : "Nenhuma"
                }
            }
        }
        Cartao {
            id: cartaoGemini
            objectName: "cartaoGemini"
            width: parent.width
            readonly property var g: pagina.modelos.gemini || ({temChave: false, papeis: {}, uso: [], ultimo: ""})
            titulo: "Gemini (grátis, do Google)"
            texto: "Crie a chave em aistudio.google.com. O Flash-Lite escolhe as skills, o Flash conversa, e quando a cota "
                 + "do dia acaba (vira às 4h ou 5h daqui) responde o modelo deste PC."
                 + (g.uso.length ? "\nHoje, contado aqui: " + g.uso.map(u => u.modelo + " " + u.pedidos + " de ~" + u.limite + (u.esgotado ? " (esgotado)" : "")).join(" · ") : "")
            CampoLinha {
                id: chaveGemini
                width: parent.width
                rotulo: "Chave da API"
                senha: true
                dica: cartaoGemini.g.temChave && !tocado ? (cartaoGemini.g.chaveDoAmbiente ? "Da variável GEMINI_API_KEY" : "Guardada") : "Nenhuma"
            }
            CampoLinha { id: routerGemini; width: parent.width; rotulo: "Escolhe as skills"; valor: (pagina.modelos.geminiSalvo || {}).router || ""; dica: cartaoGemini.g.papeis.router || "" }
            CampoLinha { id: orquestradorGemini; width: parent.width; rotulo: "Conversa"; valor: (pagina.modelos.geminiSalvo || {}).orquestrador || ""; dica: cartaoGemini.g.papeis.orquestrador || "" }
            CampoLinha { id: complexoGemini; width: parent.width; rotulo: "Tarefas"; valor: (pagina.modelos.geminiSalvo || {}).complexo || ""; dica: cartaoGemini.g.papeis.complexo || "" }
            Botao {
                objectName: "salvarGemini"
                texto: "Salvar o Gemini"
                onAcionado: {
                    ponte.enviar("GEMINI_SALVAR", {router: routerGemini.texto, orquestrador: orquestradorGemini.texto,
                                                   complexo: complexoGemini.texto, chave: chaveGemini.tocado ? chaveGemini.texto : null})
                    chaveGemini.voltar()
                }
            }
        }
        Row {
            spacing: 8
            Botao { objectName: "salvarConexoes"; texto: "Salvar conexões"; tipo: "principal"; onAcionado: pagina.salvar() }
            Botao { texto: "Testar o modelo"; onAcionado: ponte.enviar("LLM_TESTAR", {}) }
            Botao { texto: pagina.modelos.eco ? "Em modo eco" : "Modo eco"; tipo: "discreto"; ativo: !pagina.modelos.eco; onAcionado: ponte.enviar("LLM_ECO", {}) }
        }
    }
}
