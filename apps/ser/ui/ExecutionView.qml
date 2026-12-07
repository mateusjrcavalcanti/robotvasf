import QtQuick 2.15
import QtQuick.Controls 2.15
import SERCamera 1.0

Item {
    id: view
    property var status: ({})
    property var display: status.display || ({})
    property var vision: status.vision || ({})
    property var media: display.media || ({})
    property bool hasCamera: !!display.camera
    property bool hasMedia: !!media.kind
    property var texts: display.texts || (display.text ? [{ text: display.text, position: "center" }] : [])
    property bool hasText: texts.length > 0
    property bool hasVisual: hasCamera || hasMedia || hasText
    property real contentScale: Math.min(width / 800, height / 480)

    Item {
        id: stage
        width: 800; height: 480
        anchors.centerIn: parent
        scale: view.contentScale

        Item {
            id: visualRect
            property real targetWidth: Math.max(1, Math.min(800, Number(view.display.width || 800)))
            property real targetHeight: Math.max(1, Math.min(480, Number(view.display.height || 480)))
            property string position: view.display.position || "center"
            x: position === "custom" ? Math.max(0, Math.min(799, Number(view.display.x || 0)))
               : position.endsWith("left") ? 0 : position.endsWith("right") ? 800 - targetWidth : (800 - targetWidth) / 2
            y: position === "custom" ? Math.max(0, Math.min(479, Number(view.display.y || 0)))
               : position.startsWith("top") ? 0 : position.startsWith("bottom") ? 480 - targetHeight : (480 - targetHeight) / 2
            width: Math.min(targetWidth, 800 - x)
            height: Math.min(targetHeight, 480 - y)

            CameraFrame {
                id: cameraFrame
                objectName: "executionCameraFrame"
                anchors.fill: parent
                visible: (view.hasCamera || view.media.kind === "video") && cameraView.ready
            }
            Image {
                anchors.fill: parent
                visible: view.media.kind === "image"
                source: visible ? "http://127.0.0.1:8000/api/local/files/" + view.media.sha256 + "/" + encodeURIComponent(view.media.name) : ""
                fillMode: Image.PreserveAspectFit
                cache: false
                asynchronous: true
                property int presentationRevision: Number(view.media.revision || 0)
                function reportPresentation() {
                    var expected = "http://127.0.0.1:8000/api/local/files/" + view.media.sha256 + "/" + encodeURIComponent(view.media.name)
                    if (!visible || view.media.kind !== "image" || source.toString() !== expected) return
                    if (status === Image.Ready || status === Image.Error) {
                        ser.mutate("image-presentation", "POST", "/api/local/media/state", {
                            revision: presentationRevision, state: status === Image.Ready ? "completed" : "error"
                        })
                    }
                }
                onStatusChanged: reportPresentation()
                onPresentationRevisionChanged: reportPresentation()
            }
            Repeater {
                model: view.hasCamera && view.display.camera.overlay && cameraView.ready ? cameraView.detections : []
                Rectangle {
                    required property var modelData
                    property var box: modelData.box || ({})
                    x: Number(box.x || 0) * visualRect.width
                    y: Number(box.y || 0) * visualRect.height
                    width: Number(box.width || 0) * visualRect.width
                    height: Number(box.height || 0) * visualRect.height
                    color: "transparent"; border.color: "#43f072"; border.width: 2
                    Text {
                        anchors.bottom: parent.top
                        text: modelData.label + " " + Math.round(Number(modelData.confidence || 0)) + "%"
                        color: "white"; font.pixelSize: 16; font.bold: true
                        style: Text.Outline; styleColor: "black"
                    }
                }
            }
        }

        Repeater {
            model: view.texts
            Rectangle {
                required property var modelData
                property string position: modelData.position || "center"
                width: 250
                height: Math.min(160, label.paintedHeight + 20)
                x: position.endsWith("left") ? 12 : position.endsWith("right") ? 800 - width - 12 : (800 - width) / 2
                y: position.startsWith("top") ? 12 : position.startsWith("bottom") ? 480 - height - 12 : (480 - height) / 2
                radius: 8
                color: view.hasCamera || view.hasMedia ? "#b0000000" : "transparent"
                Text {
                    id: label
                    anchors.fill: parent; anchors.margins: 10
                    text: modelData.text || ""
                    color: "white"; font.pixelSize: 22; font.bold: true
                    wrapMode: Text.Wrap
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }

        Column {
            anchors.centerIn: parent
            visible: !view.hasVisual || ((view.hasCamera || view.media.kind === "video") && !cameraView.ready)
            spacing: 14
            Image {
                anchors.horizontalCenter: parent.horizontalCenter
                source: "assets/logo_quadrada.png"
                width: Math.min(view.width * 0.4, 200); height: width * 0.7
                fillMode: Image.PreserveAspectFit
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: view.hasCamera ? (view.vision.active_mode === "objects" || view.vision.loading ? "Preparando câmera e IA…" : "Preparando câmera…")
                                     : view.media.kind === "video" ? "Preparando vídeo…" : "Executando…"
                color: "white"; font.pixelSize: 24; font.bold: true
            }
            BusyIndicator {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: view.hasCamera || view.media.kind === "video"
                running: visible && parent.visible
            }
        }
        Text {
            visible: view.hasCamera && cameraView && cameraView.ready && !!ser.preferences.showFps
            x: 12; y: 12
            text: (cameraView ? cameraView.fps : 0).toFixed(1) + " FPS"
            color: "white"; font.pixelSize: 16; font.bold: true
            style: Text.Outline; styleColor: "black"
        }
    }
    Button {
        anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12
        text: "Parar"
        onClicked: ser.stopProgram()
    }
}
