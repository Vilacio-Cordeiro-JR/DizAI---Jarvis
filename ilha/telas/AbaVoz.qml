import QtQuick

// Ligar a voz, escolher o nome que acorda o agente e o microfone.
Item {
    id: aba
    property var voz
    readonly property bool baixando: typeof voz.baixando === "number"     // o None do Python chega como undefined
    readonly property bool listaAberta: seletorVoz.aberto
    implicitHeight: Math.max(tudo.implicitHeight, listaAberta ? seletorVoz.mapToItem(tudo, 0, 0).y + seletorVoz.height + seletorVoz.alturaAberto : 0)
    height: implicitHeight
    readonly property bool outraPalavra: !!aba.voz.personalidade          // a palavra que vale é a de uma personalidade, e não o nome de sempre
    readonly property bool falta: !voz.instalada || voz.faltam.length > 0

    Column {
        id: tudo
        width: parent.width
        spacing: 14
        Item {
            width: parent.width; height: 36
            Text {
                anchors { left: parent.left; right: botaoVoz.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: aba.baixando ? "Baixando a voz: " + aba.voz.baixando + "%"
                    : aba.voz.ligada ? (aba.voz.conversando ? "Conversando com você." : "Ouvindo. Diga “" + aba.voz.nome + "” para começar.")
                    : aba.falta ? "A voz ainda não está neste PC." : "A voz está desligada. O microfone não é usado."
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
            }
            Botao {
                id: botaoVoz
                objectName: "botaoVoz"
                anchors.right: parent.right
                height: 34
                ativo: !aba.baixando && aba.voz.faltam.length === 0
                tipo: aba.voz.ligada ? "normal" : "principal"
                destaque: "#a78bfa"
                texto: aba.voz.ligada ? "Desligar voz" : aba.falta ? "Baixar voz (" + aba.voz.tamanho + " MB)" : "Ligar voz"
                onAcionado: aba.voz.ligada ? ponte.enviar("VOZ_LIGAR", {ligada: false})
                          : aba.falta ? ponte.enviar("VOZ_BAIXAR", {}) : ponte.enviar("VOZ_LIGAR", {ligada: true})
            }
        }
        Rectangle {
            visible: aba.baixando
            width: parent.width; height: 6; radius: 3; color: "#252932"
            Rectangle { height: 6; radius: 3; color: "#a78bfa"; width: parent.width * (aba.voz.baixando || 0) / 100 }
        }
        Text {
            visible: text !== ""
            width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
            text: aba.voz.erro || (aba.voz.faltam.length ? "Falta instalar: " + aba.voz.faltam.join(", ") + ". Feche o agente e abra de novo pelo ABRIR_AGENTE.bat." : "")
            color: "#f08a92"; font { family: "Segoe UI"; pixelSize: 13 }
        }
        Column {
            width: parent.width; spacing: 6
            Text { text: aba.outraPalavra ? "Nome de sempre" : "Nome que acorda o agente"; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 } }
            Item {
                width: parent.width; height: 36
                Campo {
                    id: campoNomeVoz
                    anchors { left: parent.left; right: botaoNome.left; rightMargin: 8 }
                    height: 36
                    dica: aba.voz.nomeDeSempre || aba.voz.nome
                    onEnviado: (t) => ponte.enviar("VOZ_NOME", {nome: t})
                }
                Botao {
                    id: botaoNome
                    anchors.right: parent.right; height: 36; texto: "Guardar"
                    ativo: campoNomeVoz.texto.trim() !== ""
                    onAcionado: { ponte.enviar("VOZ_NOME", {nome: campoNomeVoz.texto}); campoNomeVoz.texto = "" }
                }
            }
            Text {
                objectName: "avisoPersonalidade"
                visible: aba.outraPalavra
                width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: "Agora vale a personalidade " + aba.voz.personalidade + ", que acorda com “" + aba.voz.nome + "”. Este campo não muda essa palavra: ela se muda em Memória > Memória base."
                color: "#c9b6ff"; font { family: "Segoe UI"; pixelSize: 12 }
            }
            Text {
                visible: aba.voz.nome.toLowerCase() === "agente"
                width: parent.width; wrapMode: Text.Wrap
                text: "“Agente” soa igual a “a gente” e pode acordar sem querer. Um nome próprio funciona melhor."
                color: "#e5a93b"; font { family: "Segoe UI"; pixelSize: 12 }
            }
        }
        Item {
            visible: aba.voz.ligada
            width: parent.width; height: 34
            Text {
                anchors { left: parent.left; right: botaoEnsinar.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: aba.voz.ensinando >= 0 ? "Diga “" + aba.voz.nome + "” e espere (" + (aba.voz.ensinando + 1) + " de 3)"
                    : aba.voz.aprendido != null ? "Nome aprendido na sua voz" + (aba.voz.aprendido.length ? ". Também acorda com: " + aba.voz.aprendido.join(", ") + "." : ".") : "Se ele não acordar, ensine o nome na sua voz."
                color: aba.voz.ensinando >= 0 ? "#c9b6ff" : "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
            }
            Botao { id: botaoEnsinar; anchors.right: parent.right; texto: aba.voz.ensinando >= 0 ? "Desistir" : "Ensinar o nome"; onAcionado: ponte.enviar("VOZ_ENSINAR", {}) }
        }
        Column {
            // Voice ID: depois de aprender a voz da pessoa, o agente não atende a TV, outras pessoas nem a própria voz
            id: colVoz
            visible: aba.voz.ligada
            width: parent.width; spacing: 6
            readonly property bool ensinandoVoz: aba.voz.ensinandoVoz !== undefined && aba.voz.ensinandoVoz >= 0
            Item {
                width: parent.width; height: Math.max(34, textoVoz.implicitHeight)
                Text {
                    id: textoVoz
                    anchors { left: parent.left; right: botaoVozDona.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    wrapMode: Text.Wrap; textFormat: Text.PlainText
                    text: colVoz.ensinandoVoz ? "Leia em voz alta, com calma (" + (aba.voz.ensinandoVoz + 1) + " de 3):"
                        : aba.voz.vozCadastrada ? "Só atende a sua voz. A TV e outras pessoas são ignoradas."
                        : "Ensine a sua voz para ele não atender a TV nem outras pessoas."
                    color: colVoz.ensinandoVoz ? "#c9b6ff" : "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 13 }
                }
                Botao {
                    id: botaoVozDona
                    objectName: "botaoVozDona"
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    ativo: !aba.baixando
                    texto: colVoz.ensinandoVoz ? "Desistir" : aba.voz.vozCadastrada ? "Esquecer minha voz" : "Ensinar minha voz"
                    onAcionado: ponte.enviar(aba.voz.vozCadastrada && !colVoz.ensinandoVoz ? "VOZ_ESQUECER_VOZ" : "VOZ_ENSINAR_VOZ", {})
                }
            }
            Text {
                visible: colVoz.ensinandoVoz
                width: parent.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                text: colVoz.ensinandoVoz ? "“" + (aba.voz.frasesVoz || [])[aba.voz.ensinandoVoz] + "”" : ""
                color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 14; weight: Font.DemiBold }
            }
        }
        Column {
            width: parent.width; spacing: 6
            z: 2
            Text { text: "Voz do agente"; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 } }
            Seletor {
                id: seletorVoz
                width: parent.width
                rotulo: "Voz do agente"
                opcoes: aba.voz.vozes || []
                atual: aba.voz.fala || "antonio"
                cores: ({faber: "#8a90a0", antonio: "#5aa9ff", francisca: "#f08ab8", thalita: "#a78bfa"})
                onEscolher: (id) => ponte.enviar("VOZ_FALA", {voz: id})
            }
        }
        Column {
            width: parent.width; spacing: 6
            Text { text: "Microfone"; color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 } }
            Item {
                width: parent.width; height: 34
                Text {
                    anchors { left: parent.left; right: botaoMic.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    elide: Text.ElideRight; textFormat: Text.PlainText
                    text: aba.voz.microfone || "Padrão do Windows"
                    color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 }
                }
                Botao { id: botaoMic; anchors.right: parent.right; texto: "Trocar"; ativo: aba.voz.faltam.length === 0; onAcionado: ponte.enviar("VOZ_MICROFONE", {}) }
            }
        }
        Text {
            width: parent.width; wrapMode: Text.Wrap
            text: "O som é transcrito neste PC e não é gravado. Antes de ouvir o nome, tudo é descartado. A marca da sua voz fica só neste PC. Durante a conversa, o texto do que você diz vai para o modelo escolhido na aba Conversa."
            color: "#8a90a0"; font { family: "Segoe UI"; pixelSize: 12 }
        }
    }
}
