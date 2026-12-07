import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Window 2.15
import "components"

Item {
    id: screens
    property string currentScreen: ""
    property var status: ({})
    property var responses: ser ? ser.responses : ({})
    property var selectedModule: ({})
    property var selectedNetwork: ({})
    property var selectedError: ({})
    property var selectedExecution: ({})
    property string browserPath: ""
    property var fileClipboard: ({})
    property bool browserGrid: true
    property string connectionOrigin: ""
    property string confirmAction: ""
    property string notice: ""
    property bool restoringNavigation: false
    property double navigationStarted: 0
    property string measuredRoute: ""
    property bool firstFrameMeasured: false
    property bool feedbackMeasured: false
    property var activeLoader: null
    readonly property var activePage: activeLoader ? activeLoader.item : null
    readonly property real viewportHeight: scroll.height
    readonly property real textScale: ((ser ? ser.preferences : {}) || {}).textScale || 1
    readonly property bool browsingFiles: ["Arquivos", "Programas", "Imagens", "Vídeos", "Áudios", "Arquivo", "Projeto"].indexOf(currentScreen) >= 0
    readonly property string bridgeError: (activePage ? activePage.errorText : "") || (ser ? ser.connectionError || "" : "")
    readonly property var breadcrumbEntries: {
        var entries = ["Início"]
        for (var i = 0; i < routes.count; ++i) {
            var name = routes.get(i).screenName
            entries.push(i === routes.count - 1 && screens.browsingFiles ? "Arquivos" : name === "Módulo" ? (screens.selectedModule.name || name) : name)
        }
        if (browsingFiles && browserPath) {
            var labels = {programs:"Programas", images:"Imagens", videos:"Vídeos", audio:"Áudios"}
            browserPath.split("/").forEach(function(part) { entries.push(labels[part] || part) })
        }
        return entries
    }
    signal navigate(string target)
    signal home()
    ListModel { id: routes }
    function componentForScreen(name) {
        var components = {
            "Sistema": "SystemScreen",
            "Conexões": "ConnectionsScreen",
            "Arquivos": "FilesScreen",
            "Programas": "ProgramsScreen",
            "Imagens": "ImagesScreen",
            "Vídeos": "VideosScreen",
            "Áudios": "AudiosScreen",
            "Projeto": "ProjectScreen",
            "Arquivo": "FileScreen",
            "Wi-Fi": "WifiScreen",
            "Rede Wi-Fi": "WifiNetworkScreen",
            "Bluetooth": "BluetoothScreen",
            "Dispositivo": "DeviceScreen",
            "Som": "SoundScreen",
            "Tela": "DisplaySettingsScreen",
            "Módulos": "ModulesScreen",
            "Módulo": "ModuleScreen",
            "Câmera e IA": "CameraScreen",
            "Orientação": "OrientationScreen",
            "Áudio": "AudioScreen",
            "Execução": "ExecutionScreen",
            "Execução anterior": "ExecutionDetailScreen",
            "Diagnóstico": "DiagnosticsScreen",
            "Falha": "ErrorScreen",
            "Sobre": "AboutScreen",
            "Manutenção": "MaintenanceScreen"
        }
        return components[name] ? "screens/" + components[name] + ".qml" : ""
    }

    function ensureFocusVisible() {
        var window = screens.Window.window
        var field = window ? window.activeFocusItem : null
        var ancestor = field
        while (ancestor && ancestor !== activePage) ancestor = ancestor.parent
        if (!field || !ancestor) return
        var point = field.mapToItem(scroll,0,0)
        if (point.y + field.height > scroll.height - 8) scroll.contentY += point.y + field.height - scroll.height + 8
        else if (point.y < 4) scroll.contentY = Math.max(0,scroll.contentY + point.y - 4)
    }
    onViewportHeightChanged: Qt.callLater(ensureFocusVisible)
    function setActive() { activeLoader = pages.itemAt(routes.count - 1) }
    function rememberOffset() { if (routes.count) routes.setProperty(routes.count - 1, "scrollOffset", scroll.contentY) }
    function go(index) {
        if (!index) { home(); return }
        if (index > routes.count) return
        rememberOffset()
        if (index < routes.count) routes.remove(index, routes.count - index)
        restoringNavigation = true
        navigate(routes.get(index - 1).screenName)
        setActive()
        Qt.callLater(function() { restoringNavigation = false; scroll.contentY = routes.get(index - 1).scrollOffset })
    }
    function breadcrumbClick(index) {
        if (browsingFiles && index >= routes.count) {
            browserPath = browserPath.split("/").slice(0, index - routes.count).join("/")
        } else go(index)
    }
    function back() {
        if (browsingFiles && browserPath) { browserPath = browserPath.indexOf("/") >= 0 ? browserPath.substring(0, browserPath.lastIndexOf("/")) : ""; return }
        go(routes.count - 1)
    }
    function requestConfirm(action) { confirmAction = action; confirmDialog.open() }
    function loadScreen() {
        if (currentScreen === "Wi-Fi" || currentScreen === "Rede Wi-Fi") ser.fetch("wifi", "/api/connectivity/wifi")
        else if (currentScreen === "Bluetooth") ser.fetch("bluetooth", "/api/connectivity/bluetooth")
        else if (["Dispositivo", "Som", "Tela", "Manutenção", "Sobre"].indexOf(currentScreen) >= 0) ser.fetch("settings", "/api/local/settings")

        else if (currentScreen === "Câmera e IA") ser.fetch("camera", "/api/pi/camera")
        else if (currentScreen === "Orientação") ser.fetch("orientation", "/api/pi/orientation")
        else if (currentScreen === "Áudio") ser.fetch("audio", "/api/pi/audio")
        else if (currentScreen === "Diagnóstico") { ser.fetch("errors", "/api/diagnostics/errors"); ser.fetch("timing", "/api/diagnostics/timing") }
        else if (currentScreen === "Execução") ser.fetch("executions", "/api/diagnostics/executions")
    }
    function refreshActive() { if (activePage && activePage.refresh) activePage.refresh(); else loadScreen() }
    onCurrentScreenChanged: {
        notice = ""
        navigationStarted = Date.now()
        measuredRoute = currentScreen
        firstFrameMeasured = false
        feedbackMeasured = false
        ser.setActiveScreen(currentScreen)
        if (restoringNavigation) { Qt.callLater(setActive); return }
        rememberOffset()
        if (!currentScreen || currentScreen === "Início") { routes.clear(); activeLoader = null; return }
        if (browsingFiles) {
            var paths = {"Programas":"programs", "Imagens":"images", "Vídeos":"videos", "Áudios":"audio"}
            browserPath = paths[currentScreen] || ""
        }
        for (var existing=0; existing<routes.count; ++existing) {
            if (routes.get(existing).screenName === currentScreen) {
                if (existing + 1 < routes.count) routes.remove(existing+1, routes.count-existing-1)
                Qt.callLater(function() { screens.setActive(); scroll.contentY = routes.get(routes.count-1).scrollOffset })
                return
            }
        }
        activeLoader = null
        routes.append({screenName:currentScreen, scrollOffset:0})
        scroll.contentY = 0
        Qt.callLater(setActive)
        loadScreen()
    }
    Connections {
        target: screens.Window.window
        function onActiveFocusItemChanged() { if (Qt.inputMethod.visible) Qt.callLater(screens.ensureFocusVisible) }
        function onFrameSwapped() {
            if (screens.visible && !screens.feedbackMeasured && screens.measuredRoute === screens.currentScreen) {
                screens.feedbackMeasured = true
                ser.observeUi("page." + screens.currentScreen + ".feedback", Date.now() - screens.navigationStarted)
            }
            if (screens.visible && screens.activePage && !screens.firstFrameMeasured && screens.measuredRoute === screens.currentScreen) {
                screens.firstFrameMeasured = true
                ser.observeUi("page." + screens.currentScreen + ".first_frame", Date.now() - screens.navigationStarted)
            }
        }
    }
    Connections {
        target: ser
        function onRequestFinished(key, success) {
            if (!success) return
            if (key === "settings" && screens.activePage && screens.activePage.applySettings) screens.activePage.applySettings(screens.responses.settings || {})
            if (key === "device-save" || key === "volume-save") { if (screens.activePage && screens.activePage.applySettings) screens.activePage.applySettings(screens.responses.settings || {}); screens.notice = "Configuração salva"; ser.fetch("settings", "/api/local/settings") }
            else if (key === "module-action") ser.fetch("moduleReadings", "/api/modules/" + screens.selectedModule.address + "/readings")
            else if (key === "stop") screens.notice = "Programa interrompido"
        }
    }
    Timer { interval: 4000; running: !!screens.notice; onTriggered:screens.notice="" }
    Rectangle { anchors.fill: parent; radius: 13; color: "#ed18283b"; border.color: Theme.border }
    Row {
        id: header; x: 12; y: 8; width: parent.width - 24; height: 48; spacing: 6
        IconButton { compact: true; iconName: "back"; description: "Voltar"; onClicked: screens.back() }
        BreadcrumbBar { width: parent.width - 104; height: 48; entries: screens.breadcrumbEntries; onActivated: function(index) { screens.breadcrumbClick(index) } }
        IconButton { compact: true; iconName: "refresh"; description: "Atualizar"; visible: !!screens.activePage && screens.activePage.canRefresh; enabled: !screens.activePage || !screens.activePage.loading; onClicked: screens.refreshActive() }
    }
    Rectangle { x: 12; y: 62; width: parent.width - 24; height: 1; color: Theme.border }
    Text {
        id: banner; x: 14; y: 68; width: parent.width - 28
        visible: !!screens.notice || !!screens.bridgeError
        text: screens.notice || screens.bridgeError; color: screens.bridgeError ? "#fca5a5" : Theme.success
        font.pixelSize: 12 * screens.textScale; wrapMode: Text.Wrap; maximumLineCount:2; elide:Text.ElideRight; height: visible ? Math.min(52, implicitHeight) : 0
    }
    Flickable {
        id: scroll; x: 14; y: 72 + (banner.visible ? banner.height + 6 : 0); width: parent.width - 28; height: parent.height - y - 12
        clip: true; contentWidth: width; contentHeight: screens.activePage ? screens.activePage.implicitHeight : 0
        interactive: contentHeight > height + 1
        ScrollBar.vertical: ScrollBar {}
        Column {
            width: scroll.width
            Repeater {
                id: pages; model: routes
                onItemAdded: Qt.callLater(screens.setActive)
                onItemRemoved: Qt.callLater(screens.setActive)
                Loader {
                    width: parent.width; visible: index === routes.count - 1
                    source: screens.componentForScreen(screenName)
                    asynchronous: true
                    objectName: "screenLoader_" + screenName
                    onLoaded: {
                        item.routeName = screenName
                        item.screens = screens
                        if (item.requestKey === "settings" && screens.status.settings_revision !== undefined) item.observedSettingsRevision = screens.status.settings_revision
                        if (item.applySettings && screens.responses.settings) item.applySettings(screens.responses.settings)
                        screens.setActive()
                        if (screenName === screens.currentScreen) ser.observeUi("page." + screenName + ".loaded", Date.now() - screens.navigationStarted)
                    }
                }
            }
        }
    }
    Column {
        anchors.centerIn: parent; spacing: 8
        visible: screens.visible && routes.count > 0 && !screens.activePage
        BusyIndicator { anchors.horizontalCenter: parent.horizontalCenter; running: parent.visible }
        Label { text:"Carregando…";color:Theme.muted;anchors.horizontalCenter:parent.horizontalCenter }
    }
    Dialog {
        id: confirmDialog; parent: Overlay.overlay;
        width: Math.min(parent.width - 40, 430); modal: true; title: "Confirmar ação"
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { width: parent.width; text: screens.confirmAction === "reboot" ? "Reiniciar o Raspberry Pi?" : "Desligar o Raspberry Pi?"; wrapMode: Text.WordWrap }
        onAccepted: ser.mutate("maintenance", "POST", "/api/local/maintenance", {action:screens.confirmAction})
    }
}
