import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.VirtualKeyboard 2.0
import "components"

ApplicationWindow {
    id: window
    visible: true
    visibility: Window.FullScreen
    width: 800
    height: 480
    minimumWidth: 640
    minimumHeight: 384
    title: "SER"
    color: "#101526"
    font.pixelSize: 14 * ((((ser ? ser.preferences : {}) || {}).textScale) || 1)
    palette.window: "#101c2b"
    palette.base: "#142235"
    palette.button: "#29405a"
    palette.buttonText: "#f1f5f9"
    palette.text: "#f1f5f9"
    palette.windowText: "#f1f5f9"
    palette.highlight: "#287dab"
    palette.highlightedText: "white"
    palette.disabled.buttonText: "#8295aa"
    property string currentScreen: "Início"
    property var deviceStatus: ser ? ser.status : ({})
    property var nativeStatus: ser ? ser.nativeStatus : ({})
    function nativeIndicator(id, name, icon) {
        var state = nativeStatus[id] || ({})
        return {id: "native_" + id, name: name, icon: icon, native: true,
                available: state.available === undefined ? null : state.available, detail: state.detail || ""}
    }
    property var statusIndicators: [
        nativeIndicator("camera", "Câmera", "camera"),
        nativeIndicator("imu", "IMU / giroscópio", "gyroscope"),
        nativeIndicator("microphone", "Microfone", "microphone"),
        nativeIndicator("speaker", "Alto-falante", "speaker"),
        nativeIndicator("display", "Tela", "display")
    ].concat(ser ? ser.modules : [])
    property var pairing: deviceStatus.pairing || ({})
    property var executionState: ser ? ser.executionView : ({})
    property var execution: executionState.execution || {}
    property var metrics: deviceStatus.metrics || {}
    property var chartHistory: ser ? ser.history : ({})
    property bool running: execution.status === "running"
    onRunningChanged: if (!running) currentScreen = "Início"
    readonly property real keyboardInset: keyboard.visible ? keyboard.height : 0
    property real margin: 16
    property real gap: 12
    property real gridUnit: (width - margin * 2 - gap * 2) / 8
    property real iconColumnWidth: (3 * gridUnit - gap) / 2
    property real connectionWidth: 2 * gridUnit
    property real connectionHeight: 104
    property real graphWidth: connectionWidth
    property real graphX: margin
    property real connectionX: graphX + graphWidth + gap
    property real iconX: width - margin - iconColumnWidth
    property real statusHeight: 36
    property real contentY: margin + statusHeight
    property real graphHeight: Math.min(112, (height - contentY - margin - 2 * gap) / 3)
    property var wifiNetwork: deviceStatus.wifi_network || ({})
    property bool spwConnected: deviceStatus.spw_connected === true
    property var bluetoothPeers: deviceStatus.bluetooth_connected || []
    readonly property string pendingPeerLabel: {
        var peer = String(pairing.pending_peer || "")
        var address = peer.substring(peer.lastIndexOf("/dev_") + 5).replace(/_/g, ":")
        if (peer.indexOf("/dev_") < 0) address = peer
        for (var i = 0; i < bluetoothPeers.length; ++i) {
            if (String(bluetoothPeers[i].id || "").toUpperCase() === address.toUpperCase())
                return bluetoothPeers[i].name || address || "Dispositivo Bluetooth"
        }
        return address || "Dispositivo Bluetooth"
    }
    property real idleMinutes: ((ser ? ser.preferences : {}) || {}).idleMinutes || 0
    property double lastInteraction: Date.now()
    property bool dimmed: false

    TapHandler { onTapped: { window.lastInteraction = Date.now(); window.dimmed = false } }
    Timer {
        interval: 30000; repeat: true; running: true
        onTriggered: {
            if (window.idleMinutes > 0 && !window.running && Date.now() - window.lastInteraction >= window.idleMinutes * 60000)
                window.dimmed = true
        }
    }

    Image {
        anchors.fill: parent
        source: wallpaperUrl
        fillMode: Image.PreserveAspectCrop
        opacity: 0.5
        visible: !window.running || !executionView.hasVisual
    }
    Rectangle {
        anchors.fill: parent
        color: "#101526"
        opacity: 0.48
        visible: !window.running || !executionView.hasVisual
    }

    Item {
        visible: !window.running && currentScreen === "Início"
        anchors.fill: parent
        Item {
            id: statusLine
            objectName: "homeStatusLine"
            x: margin; y: 4; width: parent.width - 2 * margin; height: 44
            Text {
                id: clock
                objectName: "statusClock"
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                text: Qt.formatTime(new Date(), "hh:mm"); color: "#cbd5e1"; font.pixelSize: 15
                Timer { interval: 30000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "hh:mm") }
            }
            Flickable {
                anchors.left: parent.left; anchors.right: clock.left; anchors.rightMargin: gap
                anchors.verticalCenter: parent.verticalCenter; height: 44
                contentWidth: moduleIcons.width; contentHeight: height
                clip: true; flickableDirection: Flickable.HorizontalFlick
                interactive: contentWidth > width
                Row {
                    id: moduleIcons; height: 44; spacing: 8
                    Repeater {
                        model: window.statusIndicators
                        ModuleIndicator {
                            required property var modelData; module: modelData
                            onActivated: {
                                if (modelData.native) {
                                    var destinations = {native_camera:"Câmera e IA",native_imu:"Orientação",native_microphone:"Áudio",native_speaker:"Som",native_display:"Tela"}
                                    window.currentScreen = destinations[modelData.id] || "Sistema"
                                } else { screenContainer.selectedModule = modelData; window.currentScreen = "Módulo" }
                            }
                        }
                    }
                }
            }
        }

        Item {
            x: iconX; y: contentY + 40; width: iconColumnWidth; height: 88
            Rectangle {
                width: 52; height: 52; radius: 13; anchors.horizontalCenter: parent.horizontalCenter
                gradient: Gradient {
                    GradientStop { position: 0; color: "#a78bfa" }
                    GradientStop { position: 1; color: "#6d28d9" }
                }
                Canvas {
                    width: 34; height: 30; anchors.centerIn: parent
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.strokeStyle = "white"; ctx.lineWidth = 2.3; ctx.lineJoin = "round"
                        ctx.beginPath(); ctx.moveTo(2, 7); ctx.lineTo(12, 7); ctx.lineTo(16, 11)
                        ctx.lineTo(32, 11); ctx.lineTo(32, 27); ctx.lineTo(2, 27)
                        ctx.closePath(); ctx.stroke()
                    }
                }
            }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: 60; text: "Arquivos"; color: "white"; font.pixelSize: 15; font.bold: true }
            MouseArea { anchors.fill: parent; onClicked: currentScreen = "Arquivos" }
        }
        Item {
            x: iconX; y: contentY + 144; width: iconColumnWidth; height: 88
            Rectangle {
                width: 52; height: 52; radius: 13; anchors.horizontalCenter: parent.horizontalCenter
                gradient: Gradient {
                    GradientStop { position: 0; color: "#38bdf8" }
                    GradientStop { position: 1; color: "#0369a1" }
                }
                Text { anchors.centerIn: parent; text: "⚙"; color: "white"; font.pixelSize: 33 }
            }
            Text { anchors.horizontalCenter: parent.horizontalCenter; y: 60; text: "Sistema"; color: "white"; font.pixelSize: 15; font.bold: true }
            MouseArea { anchors.fill: parent; onClicked: currentScreen = "Sistema" }
        }
        Rectangle {
            x: connectionX; y: contentY; width: connectionWidth; height: connectionHeight; radius: 12
            color: "#991e293b"; border.color: "#806383a1"
            Text { x: 13; y: 11; text: "Bluetooth"; color: "#93c5fd"; font.pixelSize: 15; font.bold: true }
            Item {
                x: 13; y: 34; width: parent.width - 26; height: parent.height - 42
                Column {
                    anchors.centerIn: parent; width: parent.width; spacing: 6
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        text: spwConnected ? "SPW conectado" : pairing.pin ? "Aguardando PIN" :
                              (deviceStatus.ble || {}).status === "ready" ? "Pronto para conectar" :
                              (deviceStatus.ble || {}).status === "starting" ? "Iniciando Bluetooth…" : "Indisponível"
                        color: spwConnected ? "#86efac" : "white"; font.pixelSize: 13
                        wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        text: spwConnected && bluetoothPeers.length ? (bluetoothPeers[0].name || "Computador") :
                              pairing.pin ? "Digite o PIN no SPW" : "Aguardando o SPW"
                        textFormat: Text.PlainText
                        color: "#cbd5e1"; font.pixelSize: 11; elide: Text.ElideRight
                    }
                }
            }
            MouseArea { anchors.fill: parent; onClicked: currentScreen = "Bluetooth" }
        }
        Rectangle {
            x: connectionX; y: contentY + connectionHeight + gap; width: connectionWidth; height: connectionHeight; radius: 12
            color: "#991e293b"; border.color: "#804b8078"
            Text { x: 13; y: 11; text: "Wi-Fi"; color: "#a7f3d0"; font.pixelSize: 15; font.bold: true }
            Item {
                x: 13; y: 34; width: parent.width - 26; height: parent.height - 42
                Column {
                    anchors.centerIn: parent; width: parent.width; spacing: 4
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        text: wifiNetwork.ssid || (deviceStatus.wifi === "indisponível" ? "Indisponível" : "Desconectado")
                        textFormat: Text.PlainText
                        color: wifiNetwork.ssid ? "#86efac" : "white"; font.pixelSize: 13; elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        text: wifiNetwork.ssid ? (wifiNetwork.ip ? "IP " + wifiNetwork.ip : "Obtendo IP…") : "Selecione uma rede"
                        color: "#cbd5e1"; font.pixelSize: 11; elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width; horizontalAlignment: Text.AlignHCenter
                        visible: !!wifiNetwork.ssid && wifiNetwork.signal !== undefined
                        text: "Sinal " + Number(wifiNetwork.signal || 0).toFixed(0) + "%"
                        color: "#cbd5e1"; font.pixelSize: 11
                    }
                }
            }
            MouseArea { anchors.fill: parent; onClicked: currentScreen = "Wi-Fi" }
        }

        MetricGraph {
            objectName: "homeGraph"
            x: graphX; y: contentY; width: graphWidth; height: graphHeight
            title: "CPU"; value: metrics.cpu === null || metrics.cpu === undefined ? "—" : Number(metrics.cpu).toFixed(0) + "%"
            series: chartHistory.cpu || []; colors: ["#38bdf8", "#34d399", "#fbbf24", "#f472b6"]
            cpuValues: metrics.cpus || []
        }
        MetricGraph {
            objectName: "homeGraph"
            x: graphX; y: contentY + graphHeight + gap; width: graphWidth; height: graphHeight
            title: "Memória"; value: metrics.memory === null || metrics.memory === undefined ? "—" : Number(metrics.memory).toFixed(0) + "%"
            series: chartHistory.memory || []; colors: ["#a78bfa"]
        }
        MetricGraph {
            objectName: "homeGraph"
            x: graphX; y: contentY + (graphHeight + gap) * 2; width: graphWidth; height: graphHeight
            title: "Temp"; value: metrics.temperature === null || metrics.temperature === undefined ? "—" : Number(metrics.temperature).toFixed(1) + " °C"
            series: chartHistory.temperature || []; colors: ["#fb923c"]
            minimum: 30; maximum: 80
        }
    }

    Screens {
        id: screenContainer
        objectName: "serScreens"
        visible: !window.running && currentScreen !== "Início"
        anchors.fill: parent
        anchors.margins: 16
        anchors.bottomMargin: keyboard.visible ? keyboard.height + 8 : 16
        currentScreen: window.currentScreen
        status: window.deviceStatus
        onNavigate: target => window.currentScreen = target
        onHome: window.currentScreen = "Início"
    }
    InputPanel {
        id: keyboard
        z: 100
        width: parent.width
        height: window.height * 0.42
        anchors.bottom: parent.bottom
        visible: Qt.inputMethod.visible
    }
    Rectangle {
        z: 110; anchors.fill: parent
        visible: window.dimmed
        color: "#d9000000"
        MouseArea { anchors.fill: parent; onClicked: { window.dimmed = false; window.lastInteraction = Date.now() } }
    }

    Rectangle {
        id: pinOverlay
        objectName: "pinOverlay"
        z: 120
        anchors.fill: parent
        visible: !!window.pairing.pin
        color: "#ef101526"
        MouseArea { anchors.fill: parent }
        Column {
            anchors.centerIn: parent
            width: Math.min(parent.width - 40, 500)
            spacing: 14
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "Conectar ao SER"; color: "white"; font.pixelSize: 28; font.bold: true }
            Text {
                objectName: "pinRequester"
                width: parent.width; horizontalAlignment: Text.AlignHCenter
                text: "Solicitação de " + window.pendingPeerLabel; textFormat: Text.PlainText
                wrapMode: Text.WrapAnywhere; maximumLineCount: 2; elide: Text.ElideRight
                color: "#93c5fd"; font.pixelSize: 18
            }
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "Digite este PIN no SPW"; color: "#cbd5e1"; font.pixelSize: 18 }
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: window.pairing.pin || ""; color: "#fbbf24"; font.family: "monospace"; font.pixelSize: 64; font.bold: true; font.letterSpacing: 8 }
            Text { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "Expira em " + (window.pairing.seconds || 0) + " segundos"; color: "#cbd5e1"; font.pixelSize: 16 }
            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: (ser && ser.busy["pairing-cancel"]) ? "Cancelando…" : "Cancelar conexão"
                enabled: !(ser && ser.busy["pairing-cancel"])
                onClicked: ser.mutate("pairing-cancel", "POST", "/api/connectivity", {action:"bluetooth.cancel"})
            }
        }
    }
    ExecutionView {
        id: executionView
        z: 115
        anchors.fill: parent
        visible: window.running
        status: window.executionState
    }
}
