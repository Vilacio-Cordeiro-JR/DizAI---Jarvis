import QtQuick

// O que o agente pode fazer neste PC.
Rolagem {
    id: pagina
    property var dados
    contentHeight: tudo.implicitHeight
    function mudar(d) { ponte.enviar("PERMISSOES", d) }

    Column {
        id: tudo
        width: parent.width - 12
        spacing: 12

        Cartao {
            width: parent.width
            titulo: "Controle do PC"
            texto: "Teclado, mouse, apps e janelas. Emergência: jogue o mouse num canto da tela, e a ação para."
            Chave {
                objectName: "chaveControle"
                width: parent.width; destaque: "#5aa9ff"
                rotulo: "Permitir que o agente controle o PC"
                ligada: pagina.dados.ativo
                onMudar: (sim) => pagina.mudar({ativo: sim})
            }
            Chave {
                width: parent.width; destaque: "#5aa9ff"
                rotulo: "Pedir confirmação nas ações perigosas"
                ligada: pagina.dados.confirmarPerigosas
                onMudar: (sim) => pagina.mudar({confirmarPerigosas: sim})
            }
            Item {
                width: parent.width; height: usuarios.implicitHeight
                CampoLinha {
                    id: usuarios
                    width: parent.width - salvarUsuarios.width - 10
                    rotulo: "Quem pode pedir pelo servidor, com vírgulas entre os nomes. Pela ilha, você sempre pode."
                    valor: pagina.dados.usuariosPermitidos.join(", ")
                    dica: "Ninguém"
                    onEnviado: salvarUsuarios.acionado()
                }
                Botao {
                    id: salvarUsuarios
                    anchors { right: parent.right; bottom: parent.bottom; bottomMargin: 1 }
                    texto: "Salvar"
                    ativo: usuarios.mudou
                    onAcionado: pagina.mudar({usuariosPermitidos: usuarios.texto.split(/[,;]/).map(u => u.trim()).filter(u => u)})
                }
            }
        }

        Cartao {
            width: parent.width
            titulo: "Visão"
            texto: "Ver a tela e ler fotos, vídeos e arquivos das pastas liberadas. Com a visão na nuvem, as imagens saem deste PC."
            Chave {
                width: parent.width; destaque: "#5aa9ff"
                rotulo: "Permitir que o agente veja"
                ligada: pagina.dados.visaoAtiva
                onMudar: (sim) => pagina.mudar({visaoAtiva: sim})
            }
            Column {
                width: parent.width
                Text {
                    visible: !pagina.dados.pastasPermitidas.length
                    text: "Nenhuma pasta liberada."
                    color: "#a3a9b8"
                    font { family: "Segoe UI"; pixelSize: 13 }
                }
                Repeater {
                    model: pagina.dados.pastasPermitidas
                    delegate: Item {
                        id: pasta
                        required property var modelData
                        width: parent ? parent.width : 0; height: 38
                        Rectangle { width: parent.width; height: 1; color: "#23262e" }
                        Text {
                            anchors { left: parent.left; right: remover.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            elide: Text.ElideMiddle
                            text: pasta.modelData; textFormat: Text.PlainText
                            color: "#d8dbe2"
                            font { family: "Segoe UI"; pixelSize: 13 }
                        }
                        Botao {
                            id: remover
                            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                            implicitHeight: 30
                            texto: "Remover"; tipo: "discreto"
                            onAcionado: pagina.mudar({pastasPermitidas: pagina.dados.pastasPermitidas.filter(p => p !== pasta.modelData)})
                        }
                    }
                }
            }
            Botao {
                texto: "Liberar uma pasta"
                onAcionado: {
                    var nova = ponte.escolherPasta("Liberar uma pasta para o agente ver")
                    if (nova) pagina.mudar({pastasPermitidas: pagina.dados.pastasPermitidas.concat([nova])})
                }
            }
        }
    }
}
