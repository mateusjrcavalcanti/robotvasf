import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"
import QtMultimedia
import SER.Media 1.0

Dialog {
    id: viewer
    objectName: "fileViewer"
    parent: Overlay.overlay

    width: parent ? parent.width - 20 : 780
    height: parent ? parent.height - 20 : 460
    modal: true
    padding: 10
    property var file: ({})
    property real zoom: 1
    readonly property var audioStream: player ? player.pcmOutput : null
    readonly property bool isImage: file.kind === "images"
    function openFile(item) {
        file = item
        zoom = 1
        open()
        if (!isImage) {
            player.source = "http://127.0.0.1:8000/api/local/files/" + file.sha256 + "/" + encodeURIComponent(file.name)
            player.play()
        }
    }
    function timeLabel(ms) { var seconds = Math.floor(ms / 1000); return Math.floor(seconds / 60) + ":" + (seconds % 60 < 10 ? "0" : "") + seconds % 60 }
    onClosed: { if (player) { player.stop(); player.source = "" }; if (audioStream) audioStream.stop(); file = ({}); zoom = 1 }
    background: Rectangle { color: "#101c2b"; radius: 10; border.color: "#607189" }
    header: Item {
        implicitHeight: 46
        Text { x: 14; width: parent.width - 66; anchors.verticalCenter: parent.verticalCenter; text: viewer.file.name || ""; color: "white"; font.pixelSize: 16; elide: Text.ElideMiddle }
        IconButton { compact: true; iconName: "close"; description: "Fechar visualizador"; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; onClicked: viewer.close() }
    }
    contentItem: ColumnLayout {
        spacing: 4
        Rectangle {
            objectName: "viewerMediaArea"
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 0
            color: "#090f18"; clip: true
            Flickable {
                id: imageView; anchors.fill: parent; visible: viewer.isImage
                contentWidth: width * viewer.zoom; contentHeight: height * viewer.zoom
                Image {
                    id: fullImage
                    sourceSize.width: 2048; sourceSize.height: 2048
                    width: imageView.contentWidth; height: imageView.contentHeight; fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    source: viewer.isImage && viewer.opened ? "http://127.0.0.1:8000/api/local/files/" + viewer.file.sha256 + "/" + encodeURIComponent(viewer.file.name) : ""
                }
            }
            Text { anchors.centerIn: parent; visible: viewer.isImage && fullImage.status !== Image.Ready; text: fullImage.status === Image.Error ? "Imagem indisponível" : "Carregando imagem…"; color: Theme.muted }
            VideoOutput { id: video; anchors.fill: parent; visible: viewer.file.kind === "videos"; fillMode: VideoOutput.PreserveAspectFit }
            Text { anchors.centerIn: parent; text: "♫"; font.pixelSize: 90; color: "#6ee7b7"; visible: viewer.file.kind === "audio" }
        }
        Row {
            objectName: "viewerZoomControls"
            visible: viewer.isImage; spacing: 4; Layout.alignment: Qt.AlignHCenter
            CompactButton { text: "−"; enabled: viewer.zoom > 1; onClicked: viewer.zoom = Math.max(1, viewer.zoom - 0.5); Accessible.name: "Diminuir imagem" }
            CompactButton { text: "Ajustar"; onClicked: { viewer.zoom = 1; imageView.contentX = 0; imageView.contentY = 0 } }
            CompactButton { text: "+"; enabled: viewer.zoom < 4; onClicked: viewer.zoom += 0.5; Accessible.name: "Ampliar imagem" }
        }
        RowLayout {
            objectName: "viewerPlaybackControls"
            visible: !viewer.isImage; Layout.fillWidth: true; spacing: 8
            IconButton { compact: true; iconName:player && player.playbackState === MediaPlayer.PlayingState ? "pause" : "play"; description:player && player.playbackState === MediaPlayer.PlayingState ? "Pausar" : "Reproduzir";onClicked:player.playbackState === MediaPlayer.PlayingState ? player.pause() : player.play() }
            IconButton { compact: true; iconName:"stop";description:"Parar";onClicked:{player.stop();player.position=0} }
            Slider { id:seekSlider;Layout.fillWidth:true;from:0;to:Math.max(1,player ? player.duration : 0);value:player ? player.position : 0;enabled:player && player.seekable;onMoved:player.position=value;Accessible.name:"Posição da reprodução" }
            IconButton { compact: true; iconName:audioStream && audioStream.muted ? "mute" : "volume";description:audioStream && audioStream.muted ? "Restaurar som" : "Silenciar";onClicked:audioStream.muted=!audioStream.muted }
            Text { text:viewer.timeLabel(player ? player.position : 0) + " / " + viewer.timeLabel(player ? player.duration : 0);color:Theme.muted;font.pixelSize:12 }
        }
        Text { id: mediaError; objectName: "viewerMediaError"; Layout.fillWidth: true; visible: !!text && !viewer.isImage; text: (player ? player.errorString : "") || (audioStream ? audioStream.error : ""); color: "#fca5a5"; font.pixelSize: 12; elide: Text.ElideRight }
    }
    AlsaMediaPlayer {
        id: player; objectName: "fileMediaPlayer"; videoOutput: video
        onPositionChanged: if (seekSlider.pressed) audioStream.stop()
    }
}
