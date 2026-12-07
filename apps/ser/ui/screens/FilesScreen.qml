import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

ScreenContext {
    property var observedRevision: null
    function syncRevision() {
        var revision = status.library_revision
        if (pageActive && revision !== undefined && revision !== observedRevision) { observedRevision=revision; refresh() }
    }
    onStatusChanged: syncRevision()
    onPageActiveChanged: syncRevision()

    errorKeys: ["browser","file-action","file-run"]
    id: browser
    objectName: "fileBrowser"
    canRefresh: true
    width: parent.width; spacing: 6
    focus: true
    property string directory: screens ? screens.browserPath : ""
    property bool gridMode: screens ? screens.browserGrid : true
    property var selected: ({})
    property var pendingAction: ({})
    property var clipboard: screens ? screens.fileClipboard : ({})
    property bool locked: !!(ser && (ser.busy["file-action"] || ser.busy["file-run"])) || (status.execution || {}).status === "running"
    property var labels: ({"programs": "Programas", "images": "Imagens", "videos": "Vídeos", "audio": "Áudios"})
    property var entries: {
        var response = responses.browser || {}
        var items = response.directory === directory ? (response.items || []) : []
        var query = search.text.toLowerCase()
        items = items.filter(function(item) { return item.name.toLowerCase().indexOf(query) >= 0 })
        items.sort(function(a, b) {
            if ((a.kind === "folder") !== (b.kind === "folder")) return a.kind === "folder" ? -1 : 1
            return sortBox.currentIndex === 1 ? (b.size || 0) - (a.size || 0) || a.name.localeCompare(b.name) : a.name.localeCompare(b.name)
        })
        return items
    }
    property real cellWidth: (fileArea.width - 10) / Math.max(1, Math.floor((fileArea.width - 10) / 122))

    function refresh() { if (screens) ser.fetch("browser", "/api/local/browser?directory=" + encodeURIComponent(directory)) }
    function enter(path) { screens.browserPath = path }
    function up() { enter(directory.indexOf("/") >= 0 ? directory.substring(0, directory.lastIndexOf("/")) : "") }
    function icon(item) { return item.kind === "folder" ? "▰" : item.kind === "images" ? "▧" : item.kind === "videos" ? "▷" : item.kind === "audio" ? "♫" : "▣" }
    function accent(item) { return item.kind === "folder" ? "#fbbf24" : item.kind === "programs" ? "#c4b5fd" : item.kind === "audio" ? "#6ee7b7" : "#7dd3fc" }
    function sizeLabel(size) { return size < 1048576 ? (size / 1024).toFixed(1) + " KiB" : (size / 1048576).toFixed(1) + " MiB" }
    function primaryLabel() { return selected.kind === "programs" ? "Executar" : selected.kind === "images" ? "Visualizar" : selected.kind === "audio" || selected.kind === "videos" ? "Reproduzir" : "Abrir" }
    function openEntry(item) {
        selected = item
        if (item.kind === "folder") enter(item.path)
        else if (item.kind === "programs") {
            if (!locked) ser.mutate("file-run", "POST", "/api/local/projects/" + encodeURIComponent(item.id) + "/run", {})
        } else viewer.openFile(item)
    }
    function remember(action) { screens.fileClipboard = {action: action, key: selected.key, name: selected.name} }
    function paste() { if (clipboard.key && !locked) mutate(clipboard.action, clipboard.key, "", directory) }
    function mutate(action, key, name, destination) {
        pendingAction = {action: action, key: key}
        ser.mutate("file-action", "POST", "/api/local/browser/action", {action: action, key: key || "", name: name || "", destination: destination || ""})
    }
    function rename() { if (selected.key && !selected.protected && !locked) { nameDialog.creating = false; nameInput.text = selected.name; nameDialog.open() } }
    function remove() { if (selected.key && !selected.protected && !locked) deleteDialog.open() }
    onDirectoryChanged: { selected = ({}); search.text = ""; refresh() }
    onScreensChanged: refresh()
    onVisibleChanged: if (!visible) viewer.close()
    Component.onCompleted: refresh()
    Connections {
        target: ser
        function onRequestFinished(key, success) {
            if (key === "browser" && success && (browser.responses.browser || {}).directory !== browser.directory) browser.refresh()
            if (key === "file-action" && success) {
                if (browser.pendingAction.key === browser.clipboard.key && ["move", "rename", "delete"].indexOf(browser.pendingAction.action) >= 0) browser.screens.fileClipboard = ({})
                browser.selected = ({})
                browser.refresh()
            }
        }
    }
    Keys.onPressed: function(event) {
        var step = event.key === Qt.Key_Left ? -1 : event.key === Qt.Key_Right ? 1 : event.key === Qt.Key_Up ? -(gridMode ? Math.max(1, Math.floor((fileArea.width - 10) / 122)) : 1) : event.key === Qt.Key_Down ? (gridMode ? Math.max(1, Math.floor((fileArea.width - 10) / 122)) : 1) : 0
        if (event.modifiers & Qt.AltModifier && event.key === Qt.Key_Up) { up(); event.accepted = true }
        else if (step && entries.length) {
            var index = entries.findIndex(function(item) { return item.key === selected.key })
            selected = entries[Math.max(0, Math.min(entries.length - 1, index < 0 ? 0 : index + step))]
            event.accepted = true
        }
        else if (event.key === Qt.Key_Escape) { selected = ({}); event.accepted = true }
        else if (event.key === Qt.Key_F2) { rename(); event.accepted = true }
        else if (event.key === Qt.Key_Delete) { remove(); event.accepted = true }
        else if (event.modifiers & Qt.ControlModifier) {
            if (event.key === Qt.Key_C && selected.key && !selected.protected) { remember("copy"); event.accepted = true }
            else if (event.key === Qt.Key_X && selected.key && !selected.protected) { remember("move"); event.accepted = true }
            else if (event.key === Qt.Key_V) { paste(); event.accepted = true }
        } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && selected.key) { openEntry(selected); event.accepted = true }
    }

    RowLayout {
        width: parent.width; height: 46; spacing: 6
        TextField { id: search; Layout.fillWidth: true; placeholderText:"Buscar nesta pasta" }
        ComboBox { id:sortBox; Layout.preferredWidth: Math.min(145,parent.width * .25); model:["Nome A–Z","Tamanho ↓"]; Accessible.name:"Ordenar arquivos" }
        IconButton { compact: true; iconName:"folder-plus";description:"Nova pasta";enabled:!browser.locked;onClicked:{nameDialog.creating=true;nameInput.text="";nameDialog.open()} }
        IconButton { compact: true; iconName:"paste";description:"Colar";enabled:!!browser.clipboard.key && !browser.locked;onClicked:browser.paste() }
        IconButton { compact: true; iconName:browser.gridMode ? "list" : "grid";description:browser.gridMode ? "Mostrar lista" : "Mostrar ícones";onClicked:browser.screens.browserGrid=!browser.gridMode }
    }
    Rectangle {
        id: fileArea
        width: parent.width
        height: Math.max(100, (browser.screens ? browser.screens.viewportHeight : 370) - 104)
        color: "#172638"; radius: 8; border.color: "#43586f"
        Loader {
            anchors.fill: parent; anchors.margins: 5
            sourceComponent: browser.gridMode ? gridComponent : listComponent
        }
        Column {
            anchors.centerIn: parent; width: parent.width - 30; spacing: 8
            visible: browser.entries.length === 0
            Text { anchors.horizontalCenter: parent.horizontalCenter; text: ser && ser.busy["browser"] ? "Carregando…" : search.text ? "Nenhum arquivo encontrado" : "Pasta vazia"; color: "#b9c7d7"; font.pixelSize: 15 * browser.textScale }
        }
    }
    RowLayout {
        width: parent.width; height: 46; spacing: 6
        Text {
            Layout.fillWidth:true
            text:browser.selected.key ? browser.selected.name : browser.entries.length + " itens" + (browser.clipboard.key ? " · " + browser.clipboard.name + (browser.clipboard.action === "move" ? " para mover" : " para copiar") : "")
            color:Theme.muted;font.pixelSize:12 * browser.textScale;elide:Text.ElideMiddle
        }
        Button { text:browser.primaryLabel();enabled:!!browser.selected.key && !browser.locked;onClicked:browser.openEntry(browser.selected) }
        IconButton { compact: true; iconName:"more";description:"Ações do item";enabled:!!browser.selected.key;onClicked:actions.popup() }
    }
    StableListModel { id: stableItems; items: browser.entries }
    Component {
        id: gridComponent
        GridView { clip: true; model: stableItems; cellWidth: browser.cellWidth; cellHeight: 108; delegate: entryDelegate; ScrollBar.vertical: ScrollBar {} }
    }
    Component {
        id: listComponent
        ListView { clip: true; model: stableItems; spacing: 2; delegate: entryDelegate; ScrollBar.vertical: ScrollBar {} }
    }
    Component {
        id: entryDelegate
        Rectangle {
            id: entry
            required property var payload
            property var file: payload
            property bool chosen: browser.selected.key === file.key
            width: browser.gridMode ? browser.cellWidth - 7 : fileArea.width - 12
            height: browser.gridMode ? 102 : 52; radius: 7
            opacity: browser.clipboard.action === "move" && browser.clipboard.key === file.key ? 0.5 : 1
            color: chosen ? "#2a4d6a" : pointer.containsMouse ? "#253a50" : "transparent"
            border.color: chosen ? "#7dd3fc" : "transparent"
            Item {
                visible: entry.file.kind === "folder"
                x: browser.gridMode ? (parent.width - width) / 2 : 12
                y: browser.gridMode ? 13 : 8
                width: browser.gridMode ? 42 : 31; height: browser.gridMode ? 38 : 30
                Rectangle { x: 1; y: 0; width: parent.width * 0.46; height: 12; radius: 3; color: "#d99b19" }
                Rectangle { y: 7; width: parent.width; height: parent.height - 7; radius: 4; color: "#fbbf24" }
                Rectangle { x: 3; y: 11; width: parent.width - 6; height: 2; radius: 1; color: "#fde68a"; opacity: 0.65 }
            }
            Image {
                id: thumbnail
                visible: browser.gridMode && entry.file.kind === "images"
                x: (parent.width - width) / 2; y: 8; width: 64; height: 45
                fillMode: Image.PreserveAspectFit; asynchronous: true; sourceSize.width: 96; sourceSize.height: 72
                source: visible ? "http://127.0.0.1:8000/api/local/files/" + entry.file.sha256 + "/" + encodeURIComponent(entry.file.name) : ""
            }
            Text {
                x: browser.gridMode ? (parent.width - width) / 2 : 12; y: browser.gridMode ? 8 : 9
                visible: entry.file.kind !== "folder" && (!thumbnail.visible || thumbnail.status === Image.Error)
                text: browser.icon(entry.file); color: browser.accent(entry.file); font.pixelSize: browser.gridMode ? 40 : 27
            }
            Text {
                x: browser.gridMode ? 7 : 53; y: browser.gridMode ? 59 : 8
                width: browser.gridMode ? parent.width - 14 : parent.width - 190
                text: entry.file.name; color: "white"; font.pixelSize: 13 * browser.textScale
                horizontalAlignment: browser.gridMode ? Text.AlignHCenter : Text.AlignLeft
                elide: Text.ElideMiddle
            }
            Text {
                x: browser.gridMode ? 7 : 53; y: browser.gridMode ? 81 : 29; width: browser.gridMode ? parent.width - 14 : parent.width - 190
                text: entry.file.kind === "folder" ? entry.file.count + " itens" : browser.gridMode ? browser.sizeLabel(entry.file.size) : (browser.labels[entry.file.kind] || "Arquivo")
                color: "#a8bcd1"; font.pixelSize: 10 * browser.textScale; horizontalAlignment: browser.gridMode ? Text.AlignHCenter : Text.AlignLeft
                elide: Text.ElideRight
            }
            Text { visible: !browser.gridMode && entry.file.kind !== "folder"; anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: browser.sizeLabel(entry.file.size || 0); color: "#b9c7d7"; font.pixelSize: 12 * browser.textScale }
            MouseArea {
                id: pointer; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: function(mouse) {
                    browser.forceActiveFocus()
                    browser.selected = entry.file
                    if (mouse.button === Qt.RightButton) actions.popup()
                    else if (entry.file.kind === "folder") browser.enter(entry.file.path)
                }
                onDoubleClicked: if (entry.file.kind !== "folder") browser.openEntry(entry.file)
                onPressAndHold: { browser.selected = entry.file; actions.popup() }
            }
        }
    }
    Menu {
        id: actions
        MenuItem { text: browser.primaryLabel(); enabled: !browser.locked; onTriggered: browser.openEntry(browser.selected) }
        MenuSeparator {}
        MenuItem { text: "Renomear"; enabled: !browser.selected.protected && !browser.locked; onTriggered: browser.rename() }
        MenuItem { text: "Recortar"; enabled: !browser.selected.protected && !browser.locked; onTriggered: browser.remember("move") }
        MenuItem { text: "Copiar"; enabled: !browser.selected.protected && !browser.locked; onTriggered: browser.remember("copy") }
        MenuItem { text: "Remover"; enabled: !browser.selected.protected && !browser.locked; onTriggered: browser.remove() }
        MenuSeparator {}
        MenuItem { text: "Propriedades"; onTriggered: propertiesDialog.open() }
    }
    Dialog {
        id: nameDialog; parent: Overlay.overlay;
        property bool creating: false
        title: creating ? "Nova pasta" : "Renomear"; modal: true; width: Math.min(420, parent.width - 40)
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: { nameInput.forceActiveFocus(); nameInput.selectAll() }
        onAccepted: browser.mutate(creating ? "mkdir" : "rename", creating ? "" : browser.selected.key, nameInput.text, browser.directory)
        TextField { id: nameInput; width: parent.width; placeholderText: "Nome"; maximumLength: 96; onAccepted: nameDialog.accept() }
    }
    Dialog {
        id: deleteDialog; parent: Overlay.overlay;
        title: "Remover item"; modal: true; width: Math.min(420, parent.width - 40)
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { width: parent.width; text: "Remover permanentemente “" + (browser.selected.name || "") + "”?" + (browser.selected.kind === "folder" ? " Todos os itens dentro da pasta também serão removidos." : ""); wrapMode: Text.WordWrap }
        onAccepted: browser.mutate("delete", browser.selected.key)
    }
    Dialog {
        id: propertiesDialog; parent: Overlay.overlay;
        title: "Propriedades"; modal: true; width: Math.min(440, parent.width - 40); standardButtons: Dialog.Close
        Label { width: parent.width; wrapMode: Text.WrapAnywhere; text: (browser.selected.name || "") + "\n\nTipo: " + (browser.selected.kind === "folder" ? "Pasta" : browser.labels[browser.selected.kind] || "Arquivo") + "\nLocal: Arquivos/" + browser.directory + (browser.selected.size !== undefined ? "\nTamanho: " + browser.sizeLabel(browser.selected.size) : "") + (browser.selected.updatedAt ? "\nModificado: " + browser.selected.updatedAt : "") }
    }
    FileViewer { id: viewer }
}
