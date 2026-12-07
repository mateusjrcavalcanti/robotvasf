import QtQuick 2.15
import QtQuick.Controls 2.15

Item {
    id: preview
    property url mediaSource
    property int positionMs: 0
    property bool playing: true
    width: parent ? parent.width : 640
    height: 210

    Image {
        id: picture
        anchors.fill: parent
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        cache: false
        source: preview.mediaSource ? preview.mediaSource + "?at_ms=" + preview.positionMs : ""
    }
    Timer {
        interval: 500
        repeat: true
        running: preview.visible && preview.playing && !!preview.mediaSource
        onTriggered: preview.positionMs += 500
    }
    Text {
        anchors.centerIn: parent
        visible: picture.status !== Image.Ready
        text: picture.status === Image.Error ? "Prévia indisponível" : "Preparando vídeo…"
        color: "white"
    }
    Button {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 8
        text: preview.playing ? "Pausar" : "Reproduzir"
        onClicked: preview.playing = !preview.playing
    }
}
