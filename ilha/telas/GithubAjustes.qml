import QtQuick

// Os dois tokens e o que o Jarvis pode. O token vai para o agente, que confere e guarda fechado pelo Windows.
Item {
    id: pagina
    property var estado
    property string ocupado: ""                // "repos" ou "notificacoes": o token que está sendo conferido
    property string trocando: ""
    property int digitados: 0                  // quantos campos têm um token digitado e ainda não enviado
    readonly property bool temToken: digitados > 0
    function ligou(tipo) { ocupado = ""; trocando = "" }
    readonly property var tokens: [
        {tipo: "repos", titulo: "Token de repositórios", texto: "Para ver a lista e deixar o Jarvis ver e mexer nos que você liberar.",
         passos: "1. Abra a página do GitHub.\n2. Em Repository access, escolha Only select repositories e marque os repositórios.\n3. Aperte Generate token, copie e cole aqui.",
         pagina: "https://github.com/settings/personal-access-tokens/new?name=Jarvis&expires_in=90&contents=write&issues=write&pull_requests=write", dica: "github_pat_..."},
        {tipo: "notificacoes", titulo: "Token de notificações", texto: "É outro porque o GitHub só mostra as notificações a um token clássico.",
         passos: "1. Abra a página do GitHub.\n2. Marque só notifications, e mais nada.\n3. Aperte Generate token, copie e cole aqui.",
         pagina: "https://github.com/settings/tokens/new?scopes=notifications&description=Jarvis", dica: "ghp_..."}]

    Rolagem {
        anchors.fill: parent
        contentHeight: tudo.implicitHeight + 60
        Column {
            id: tudo
            width: parent.width - 12
            spacing: 12
            Text { text: "Ajustes"; color: "#e8ebf0"; font { family: "Segoe UI"; pixelSize: 17; weight: Font.DemiBold } }
            Repeater {
                model: pagina.tokens
                delegate: Cartao {
                    id: bloco
                    required property var modelData
                    readonly property string tipo: modelData.tipo
                    readonly property string conta: pagina.estado.contas[tipo]
                    readonly property bool aberto: conta === "" || pagina.trocando === tipo
                    readonly property bool digitado: aberto && campo.texto.trim() !== ""
                    onDigitadoChanged: pagina.digitados += digitado ? 1 : -1
                    property bool certeza: false
                    onContaChanged: certeza = false
                    width: tudo.width
                    color: "#1a1d24"
                    titulo: modelData.titulo
                    texto: modelData.texto
                    Text {
                        visible: bloco.conta !== ""
                        width: parent.width; elide: Text.ElideRight
                        text: "Ligado na conta " + bloco.conta; textFormat: Text.PlainText
                        color: "#4cc38a"; font { family: "Segoe UI"; pixelSize: 13 }
                    }
                    Text {
                        visible: bloco.aberto
                        width: parent.width; wrapMode: Text.Wrap; lineHeight: 1.2
                        text: bloco.modelData.passos
                        color: "#d8dbe2"; font { family: "Segoe UI"; pixelSize: 13 }
                    }
                    Botao { objectName: "pagina_" + bloco.tipo; visible: bloco.aberto; texto: "Abrir a página do GitHub"; onAcionado: ponte.enviar("GITHUB_ABRIR", {pagina: bloco.modelData.pagina}) }
                    CampoLinha { id: campo; objectName: "token_" + bloco.tipo; visible: bloco.aberto; width: parent.width; senha: true; dica: bloco.modelData.dica; ativo: pagina.ocupado === "" }
                    Flow {
                        width: parent.width
                        spacing: 8
                        Botao {
                            objectName: "ligar_" + bloco.tipo
                            visible: bloco.aberto
                            tipo: "principal"
                            texto: pagina.ocupado === bloco.tipo ? "Conferindo..." : "Ligar token"
                            ativo: pagina.ocupado === "" && campo.texto.trim() !== ""
                            onAcionado: { pagina.ocupado = bloco.tipo; ponte.enviar("GITHUB_LIGAR", {tipo: bloco.tipo, token: campo.texto.trim()}); campo.texto = "" }
                        }
                        Botao { visible: bloco.conta !== "" && !bloco.aberto && !bloco.certeza; texto: "Trocar token"; onAcionado: pagina.trocando = bloco.tipo }
                        Botao {
                            objectName: "remover_" + bloco.tipo
                            visible: bloco.conta !== "" && !bloco.aberto
                            texto: bloco.certeza ? "Sim, remover deste PC" : "Remover"
                            destaque: "#f08a92"; tipo: bloco.certeza ? "principal" : "normal"
                            onAcionado: { if (bloco.certeza) ponte.enviar("GITHUB_REMOVER", {tipo: bloco.tipo}); else bloco.certeza = true }
                        }
                        Botao { visible: bloco.conta !== "" && (bloco.aberto || bloco.certeza); tipo: "discreto"; texto: "Cancelar"; onAcionado: { bloco.certeza = false; pagina.trocando = ""; campo.texto = "" } }
                    }
                    Text {
                        visible: bloco.certeza
                        width: parent.width; wrapMode: Text.Wrap
                        text: (bloco.tipo === "repos" ? "Todos os repositórios voltam a ficar fechados para o Jarvis. " : "") + "No GitHub o token continua valendo até você apagar lá, em Settings > Developer settings."
                        color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                    }
                }
            }
            Cartao {
                width: parent.width
                color: "#1a1d24"
                titulo: "O que o Jarvis pode"
                Chave {
                    objectName: "chave_notificacoes"
                    width: parent.width
                    ativa: pagina.estado.contas.notificacoes !== ""
                    rotulo: "O Jarvis pode ver as notificações"
                    ligada: pagina.estado.notificacoes
                    onMudar: (sim) => ponte.enviar("GITHUB_PERMITIR", {chave: "notificacoes", sim: sim})
                }
                Chave {
                    objectName: "chave_nuvem"
                    width: parent.width
                    rotulo: width < 330 ? "A nuvem pode ler o conteúdo" : "Modelos da nuvem podem ler o conteúdo"
                    Accessible.name: "Modelos da nuvem podem ler o conteúdo"
                    ligada: pagina.estado.nuvem
                    onMudar: (sim) => ponte.enviar("GITHUB_PERMITIR", {chave: "nuvem", sim: sim})
                }
                Text {
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Desligado, o Gemini e a Groq só veem nomes e títulos quando você pede uma lista. O texto dos arquivos, das issues e dos PRs fica para o modelo Local. O acesso a cada repositório fica em Repositórios."
                    color: "#a3a9b8"; font { family: "Segoe UI"; pixelSize: 12 }
                }
            }
        }
    }
}
