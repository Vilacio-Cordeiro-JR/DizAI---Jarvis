import QtQuick

// As skills em tabela. Um clique na linha mostra as ferramentas dela.
Item {
    id: pagina
    property var skills
    property string aberta: ""
    readonly property int ligadas: skills.lista.filter(s => s.ligada).length
    readonly property int ferramentas: skills.lista.reduce((n, s) => n + (s.ligada ? s.ferramentas.length : 0), 0)
    readonly property real xNome: 64
    readonly property real xDescricao: 236
    readonly property real xFerramentas: width - 236
    readonly property real xQuando: width - 134

    function importar(caminho) { if (caminho) ponte.enviar("SKILL_IMPORTAR", {caminho: caminho}) }

    component Cabeca: Text {
        anchors.verticalCenter: parent.verticalCenter
        color: "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: 12; weight: Font.DemiBold }
    }
    component Celula: Text {
        elide: Text.ElideRight
        textFormat: Text.PlainText
        color: "#a3a9b8"
        font { family: "Segoe UI"; pixelSize: 13 }
    }

    Item {
        id: topo
        width: parent.width - 12; height: 34
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: pagina.ligadas + " de " + pagina.skills.lista.length + " ligadas, com " + pagina.ferramentas + " ferramentas"
            color: "#a3a9b8"
            font { family: "Segoe UI"; pixelSize: 13 }
        }
        Row {
            anchors.right: parent.right
            spacing: 6
            Botao { texto: "Abrir pasta"; tipo: "discreto"; onAcionado: ponte.enviar("SKILLS_PASTA", {}) }
            Botao { texto: "Recarregar"; tipo: "discreto"; onAcionado: ponte.enviar("SKILLS_RECARREGAR", {}) }
            Botao { texto: "Importar pasta"; onAcionado: pagina.importar(ponte.escolherPasta("Importar a pasta da skill")) }
            Botao { texto: "Importar arquivo"; tipo: "principal"; onAcionado: pagina.importar(ponte.escolherArquivo()) }
        }
    }
    Rectangle {
        anchors { top: topo.bottom; topMargin: 12; bottom: parent.bottom; left: parent.left; right: parent.right; rightMargin: 12 }
        radius: 14
        color: "#14161b"
        Item {
            id: cabecalho
            width: parent.width; height: 38
            Cabeca { x: pagina.xNome; text: "Skill" }
            Cabeca { x: pagina.xDescricao; text: "O que faz" }
            Cabeca { x: pagina.xFerramentas; text: "Ferramentas" }
            Cabeca { x: pagina.xQuando; text: "Quando entra" }
        }
        Rolagem {
            id: rolagem
            objectName: "tabelaSkills"
            anchors { top: cabecalho.bottom; bottom: parent.bottom; left: parent.left; right: parent.right; bottomMargin: 8 }
            contentHeight: linhas.implicitHeight
            Column {
                id: linhas
                width: rolagem.width
                Repeater {
                    model: pagina.skills.lista.length          // e não a lista: ligar uma skill refaria todas, e o teclado perderia o lugar
                    delegate: Item {
                        id: linha
                        required property int index
                        readonly property var modelData: pagina.skills.lista[index] || ({nome: "", descricao: "", erro: "", ligada: false, sempre: false, ferramentas: []})
                        readonly property bool aberta: pagina.aberta === modelData.nome
                        objectName: "skill_" + modelData.nome
                        width: linhas.width
                        height: 42 + (aberta ? detalhes.implicitHeight + 14 : 0)

                        Rectangle { x: 16; width: parent.width - 32; height: 1; color: "#23262e" }
                        Rectangle {
                            anchors { fill: parent; topMargin: 2; leftMargin: 8; rightMargin: 8; bottomMargin: 1 }
                            radius: 9
                            color: areaLinha.containsMouse || linha.aberta || areaLinha.activeFocus ? "#1c1f26" : "transparent"
                        }
                        MouseArea {
                            id: areaLinha
                            function alternar() { pagina.aberta = linha.aberta ? "" : linha.modelData.nome }
                            width: parent.width; height: 42
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            activeFocusOnTab: true
                            onClicked: alternar()
                            Keys.onReturnPressed: alternar()
                            Accessible.role: Accessible.Row
                            Accessible.name: linha.modelData.nome + ": " + linha.modelData.descricao
                        }
                        Chave {
                            objectName: "chave_" + linha.modelData.nome
                            x: 16; y: 9; width: 36
                            destaque: "#5aa9ff"
                            ligada: linha.modelData.ligada
                            Accessible.name: "Ligar " + linha.modelData.nome
                            onMudar: (sim) => ponte.enviar("SKILL_LIGAR", {nome: linha.modelData.nome, ligar: sim})
                        }
                        Item {
                            width: parent.width; height: 42
                            opacity: linha.modelData.ligada ? 1 : 0.55
                            Celula {
                                x: pagina.xNome; width: pagina.xDescricao - x - 12; anchors.verticalCenter: parent.verticalCenter
                                text: linha.modelData.nome
                                color: "#e8ebf0"; font.weight: Font.DemiBold
                            }
                            Celula {
                                id: resumo
                                x: pagina.xDescricao; width: pagina.xFerramentas - x - 16; anchors.verticalCenter: parent.verticalCenter
                                text: linha.modelData.erro ? "Com erro: " + linha.modelData.erro : linha.modelData.descricao
                                color: linha.modelData.erro ? "#f08a92" : "#a3a9b8"
                            }
                            Celula { x: pagina.xFerramentas; anchors.verticalCenter: parent.verticalCenter; text: linha.modelData.ferramentas.length }
                            Celula {
                                x: pagina.xQuando; anchors.verticalCenter: parent.verticalCenter
                                text: linha.modelData.sempre ? "Sempre" : "Pelo assunto"
                            }
                        }
                        Column {
                            id: detalhes
                            visible: linha.aberta
                            x: pagina.xNome; y: 44
                            width: parent.width - x - 28
                            spacing: 6
                            Celula {
                                visible: resumo.truncated
                                width: parent.width; wrapMode: Text.Wrap
                                text: linha.modelData.erro || linha.modelData.descricao
                                color: linha.modelData.erro ? "#f08a92" : "#d8dbe2"
                            }
                            Repeater {
                                model: linha.aberta ? linha.modelData.ferramentas : []
                                delegate: Item {
                                    id: ferramenta
                                    required property var modelData
                                    width: detalhes.width; height: textoFerramenta.implicitHeight
                                    Celula {
                                        width: pagina.xDescricao - pagina.xNome - 12
                                        text: ferramenta.modelData.nome
                                        color: "#8cc4ff"; font.pixelSize: 12
                                    }
                                    Celula {
                                        id: textoFerramenta
                                        x: pagina.xDescricao - pagina.xNome; width: parent.width - x
                                        wrapMode: Text.Wrap
                                        text: ferramenta.modelData.descricao
                                        font.pixelSize: 12
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
