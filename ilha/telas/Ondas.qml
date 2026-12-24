import QtQuick

// Barrinhas da conversa por voz. Mexem quando alguém fala; paradas, o agente está ouvindo.
Row {
    id: ondas
    property string fase: "ouvindo"            // ouvindo / escutando (a pessoa fala) / falando (o agente fala)
    readonly property bool viva: fase !== "ouvindo" && visible
    spacing: 2
    height: 14
    Repeater {
        model: 4
        delegate: Rectangle {
            id: barra
            required property int index
            width: 3; radius: 1.5
            height: 4
            anchors.verticalCenter: parent.verticalCenter
            color: ondas.fase === "escutando" ? "#4cc38a" : "#a78bfa"
            SequentialAnimation on height {
                running: ondas.viva
                loops: Animation.Infinite
                onStopped: barra.height = 4
                NumberAnimation { to: 6 + (barra.index * 5 + 4) % 9; duration: 180 + barra.index * 40; easing.type: Easing.InOutSine }
                NumberAnimation { to: 4; duration: 200 + barra.index * 30; easing.type: Easing.InOutSine }
            }
        }
    }
}
