import QtQuick

// Os apps do agente. O Calendário abre na sua própria janela; o Monitor do PC e o Relógio ligam aqui e se
// configuram em PaginaMonitor.qml e PaginaRelogio.qml. O Escritório tem os dois: o interruptor e a janela.
Item {
    id: pagina
    property var apps
    property var monitor
    property var relogio
    property string aberto: ""                 // "monitor" ou "relogio": a página dele, dentro desta aba

    Rolagem {
        anchors.fill: parent
        visible: pagina.aberto === ""
        contentHeight: tudo.implicitHeight

        Flow {
            id: tudo
            width: parent.width - 12
            spacing: 12
            Chave {
                objectName: "appsDentro"
                width: parent.width
                rotulo: "Abrir os apps dentro da ilha. Desligado, cada um abre numa janela"
                ligada: pagina.apps.dentro !== false
                onMudar: (sim) => ponte.enviar("APPS_DENTRO", {ligar: sim})
            }
            Repeater {
                model: pagina.apps.lista.length          // e não a lista: ligar um app refaria todos, e o teclado perderia o lugar
                delegate: Cartao {
                    id: app
                    required property int index
                    readonly property var modelData: pagina.apps.lista[index] || ({id: "", nome: "", descricao: ""})
                    width: 300
                    titulo: modelData.nome
                    texto: modelData.descricao
                    Botao {
                        visible: !app.modelData.chave
                        objectName: "abrir_" + app.modelData.id
                        texto: "Abrir"
                        Accessible.name: "Abrir " + app.modelData.nome
                        onAcionado: ponte.enviar("APP_ABRIR", {app: app.modelData.id})
                    }
                    Item {
                        visible: !!app.modelData.chave
                        width: parent.width; height: 34
                        Chave {
                            objectName: "ligar_" + app.modelData.id
                            anchors { left: parent.left; right: configurar.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            destaque: "#4cc38a"
                            rotulo: !app.modelData.ligado ? "Desligado" : app.modelData.abre ? "Ligado" : "Na tela"
                            Accessible.name: app.modelData.nome + (app.modelData.abre ? "" : " na tela")
                            ligada: !!app.modelData.ligado
                            onMudar: (sim) => ponte.enviar(app.modelData.id.toUpperCase() + "_LIGAR", {ligar: sim})
                        }
                        Botao {                     // o Escritório não tem página: o botão dele abre a sala
                            id: configurar
                            objectName: "configurar_" + app.modelData.id
                            anchors.right: parent.right
                            texto: app.modelData.abre ? "Abrir" : "Configurar"
                            Accessible.name: texto + " " + app.modelData.nome
                            onAcionado: if (app.modelData.abre) ponte.enviar("APP_ABRIR", {app: app.modelData.id}); else pagina.aberto = app.modelData.id
                        }
                    }
                }
            }
        }
    }

    PaginaMonitor {
        objectName: "paginaMonitor"
        anchors.fill: parent
        visible: pagina.aberto === "monitor"
        dados: pagina.monitor
        onVoltar: pagina.aberto = ""
    }

    PaginaRelogio {
        objectName: "paginaRelogio"
        anchors.fill: parent
        visible: pagina.aberto === "relogio"
        dados: pagina.relogio
        onVoltar: pagina.aberto = ""
    }
}
