import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

ScreenContext {
    errorKeys: ["wifi","wifi-change"]
    id: page
    width: parent.width; spacing: 8; requestKey: "wifi"
    readonly property var networkDialog: details
    property var pendingNetwork: ({})
    property bool changing: !!(ser && ser.busy["wifi-change"])
    property var networks: {
        var items = ((responses.wifi || {}).networks || []).map(function(item) {
            var copy = Object.assign({},item)
            if (page.status.wifi !== undefined) copy.connected = !!page.status.wifi_network && page.status.wifi_network.ssid === item.ssid
            return copy
        })
        items.sort(function(a,b) { return Number(!!b.connected)-Number(!!a.connected) || b.signal-a.signal })
        return items
    }
    function refresh() { ser.fetch("wifi", "/api/connectivity/wifi") }
    function connectNetwork(network) {
        pendingNetwork = network
        if (network.secured && !network.saved) details.openFor(network, true)
        else submit(network, "")
    }
    function submit(network, password) {
        pendingNetwork = network
        details.errorText = ""
        ser.mutate("wifi-change", "POST", "/api/connectivity", {action:network.connected ? "wifi.disconnect" : "wifi.connect", ssid:network.ssid, password:password})
    }
    Connections {
        target: ser
        function onRequestFinished(key, success) {
            if (key !== "wifi-change") return
            if (success) { details.close(); page.refresh() }
            else {
                if (!details.opened) details.openFor(page.pendingNetwork, !page.pendingNetwork.connected && !!page.pendingNetwork.secured)
                details.errorText = ser.error
            }
        }
    }
    Text { width: parent.width; text: page.loading ? "Buscando redes…" : (page.status.wifi_network || {}).ssid ? "Conectado a " + page.status.wifi_network.ssid : "Selecione uma rede para conectar"; color: Theme.muted; font.pixelSize: 13 * page.textScale; elide: Text.ElideRight }
    StableListModel { id: stableItems; items: page.networks; keyField:"id" }
    ListView {
        width: parent.width; height: Math.max(120, (page.screens ? page.screens.viewportHeight : 350) - 32)
        clip: true; spacing: 7; model: stableItems; cacheBuffer: 160
        ScrollBar.vertical: ScrollBar {}
        delegate: MenuRow {
            required property var payload
            property var modelData: payload
            objectName: "wifiRow_" + modelData.id
            width: ListView.view.width
            title: modelData.ssid
            subtitle: (modelData.connected ? "Conectada · " : modelData.saved ? "Salva · " : "") + modelData.signal + "% · " + (modelData.secured ? "Protegida" : "Aberta")
            iconName: "wifi"; accent: modelData.connected ? Theme.success : "#7dd3fc"
            actionText: page.changing && page.pendingNetwork.id === modelData.id ? "Aguarde…" : modelData.connected ? "Desconectar" : "Conectar"
            actionEnabled: !page.changing
            onActivated: details.openFor(modelData, false)
            onActionActivated: modelData.connected ? page.submit(modelData, "") : page.connectNetwork(modelData)
        }
        Label { anchors.centerIn: parent; visible: !page.networks.length; text: page.loading ? "Buscando redes…" : page.responses.wifi ? "Nenhuma rede encontrada" : "Redes ainda não disponíveis"; color: Theme.muted }
    }
    Dialog {
        id: details; parent: Overlay.overlay;
        width: Math.min(440, parent.width - 32); modal: true
        property var network: ({})
        property bool passwordRequired: false
        property string errorText: ""
        property bool passwordVisible: false
        title: network.ssid || "Rede Wi-Fi"
        function openFor(value, askPassword) {
            if (network.id !== value.id) password.text = ""
            network = value; passwordRequired = askPassword; errorText = ""; open()
            if (askPassword) password.forceActiveFocus()
        }
        contentItem: Column {
            spacing: 10
            Label { width: parent.width; visible: !(details.passwordRequired && Qt.inputMethod.visible); text: details.network.connected ? "Rede conectada" : details.network.saved ? "Rede salva" : "Rede disponível"; color: details.network.connected ? Theme.success : Theme.muted }
            Label { width: parent.width; visible: !(details.passwordRequired && Qt.inputMethod.visible); text: "Sinal: " + (details.network.signal === undefined ? "—" : details.network.signal + "%") + " · " + (details.network.secured ? "Protegida" : "Aberta"); wrapMode: Text.WordWrap }
            Label { width: parent.width; visible: !!details.network.connected; text: "IP: " + ((page.status.wifi_network || {}).ip || "Obtendo endereço…"); wrapMode: Text.WrapAnywhere }
            RowLayout {
                width: parent.width; visible: details.passwordRequired; spacing: 6
                TextField { id:password; objectName:"wifiPasswordInput"; Layout.fillWidth:true; placeholderText:"Senha da rede"; echoMode:details.passwordVisible ? TextInput.Normal : TextInput.Password; maximumLength:64; enabled:!page.changing; onAccepted:if(!page.changing)page.submit(details.network,text) }
                IconButton { iconName:"eye";description:details.passwordVisible ? "Ocultar senha" : "Mostrar senha";onClicked:details.passwordVisible=!details.passwordVisible }
            }
            Label { width: parent.width; visible: !!details.errorText; text: details.errorText; color: "#fca5a5"; wrapMode: Text.WordWrap }
        }
        footer: DialogButtonBox {
            Button { text: "Fechar"; DialogButtonBox.buttonRole: DialogButtonBox.RejectRole; onClicked: details.close() }
            Button {
                text: page.changing ? "Aguarde…" : details.network.connected ? "Desconectar" : "Conectar"
                enabled: !page.changing
                onClicked: {
                    if (details.network.secured && !details.network.saved && !details.passwordRequired && !details.network.connected) { details.passwordRequired = true; password.forceActiveFocus() }
                    else page.submit(details.network, password.text)
                }
            }
        }
    }
}
