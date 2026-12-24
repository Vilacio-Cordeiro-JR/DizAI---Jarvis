# QML e Qt Quick (PySide6)

- **Estado no Python, tela no QML.** O QML mostra propriedades e emite sinais. Regra de negócio, rede e arquivo ficam fora dele.
- **Bindings:** `width: parent.width` é um binding; um `width = 10` em JavaScript o apaga. Para refazê-lo, use `Qt.binding(() => ...)`. Laço de binding no console é erro para corrigir, não aviso.
- **Vetores e objetos em `property var`** só avisam a mudança quando a propriedade é trocada inteira: `lista = lista.concat(novo)`, e não `lista.push(novo)`.
- **Âncoras ou Layout, nunca os dois** no mesmo item. Dentro de `RowLayout` e `ColumnLayout`, use `Layout.fillWidth` e `Layout.preferredHeight`.
- **Texto de fora** (e-mail, site, usuário): `textFormat: Text.PlainText`. O padrão, `AutoText`, interpreta HTML.
- **Listas longas:** `ListView`, que só cria o que aparece, e não `Repeater`. No delegate, declare `required property`.
- **Threads:** só a thread da interface toca em QObjects da tela. Do Python, emita um sinal; a conexão entre threads vai pela fila.
- **Vida dos objetos:** guarde em Python uma referência ao engine, à janela e aos objetos expostos, ou o coletor os apaga.
- **`Connections`:** use a forma `function onSinal(arg) {}`.
- **Animação:** `Behavior` e `NumberAnimation`, parados quando a janela some. Um `Timer` curto ligado o tempo todo gasta CPU.
- **Acessibilidade:** `Accessible.role`, `Accessible.name`, `activeFocusOnTab` e teclas nos controles próprios.
- **Teste sem tela:** `QT_QPA_PLATFORM=offscreen`. Carregue o componente e falhe se houver erros ou avisos do QML.
