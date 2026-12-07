import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"

ScreenContext {
    errorKeys: ["bluetooth","bluetooth-change"]
    id: page
    width: parent.width; spacing: 10; requestKey: "bluetooth"
    readonly property bool accepting: (status.pairing || {}).accepting === true
    readonly property bool changing: !!(ser && ser.busy["bluetooth-change"])
    property var devices: {
        var items = ((responses.bluetooth || {}).devices || []).slice()
        items.sort(function(a,b) { return Number(!!b.connected)-Number(!!a.connected) || a.name.localeCompare(b.name) })
        return items
    }
    property string peerSignature: ""
    function syncPeers() {
        var signature=JSON.stringify(status.bluetooth_connected || [])
        if(pageActive && signature !== peerSignature) { peerSignature=signature; refresh() }
    }
    onStatusChanged:syncPeers()
    onPageActiveChanged:syncPeers()
    function refresh() { ser.fetch("bluetooth", "/api/connectivity/bluetooth") }
    Connections { target: ser; function onRequestFinished(key, success) { if (key === "bluetooth-change" && success) page.refresh() } }
    Rectangle {
        id: accessCard
        width: parent.width; height: Math.max(82, connectionLabels.implicitHeight + 22); radius: 10; color: Theme.surface; border.color: Theme.border
        Column {
            id: connectionLabels; x: 14; width: parent.width - connectionSwitch.width - 40; anchors.verticalCenter: parent.verticalCenter; spacing: 5
            Text { width: parent.width; text: "Permitir novos acessos ao SPW"; color: Theme.text; font.pixelSize: 15 * page.textScale; font.bold: true; wrapMode: Text.WordWrap }
            Text { width: parent.width; text: page.changing ? "Alterando disponibilidade…" : page.accepting ? "Ativado · novos clientes usam PIN" : "Desativado · sessões autorizadas são mantidas"; color: page.accepting ? Theme.success : Theme.muted; font.pixelSize: 12 * page.textScale; wrapMode: Text.WordWrap }
        }
        Switch {
            id: connectionSwitch; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter
            checked: page.accepting; enabled: !page.changing && (page.status.ble || {}).status === "ready"
            Accessible.name: "Permitir novos acessos ao SPW"
            onClicked: { var desired = checked; checked = Qt.binding(function() { return page.accepting }); ser.mutate("bluetooth-change", "POST", "/api/connectivity", {action:desired ? "bluetooth.accept" : "bluetooth.reject"}) }
        }
    }
    Text { id:radioStatus; width: parent.width; text: ((page.responses.bluetooth || {}).adapter || {}).powered === false ? "Adaptador Bluetooth desligado" : (page.status.ble || {}).status === "ready" ? "Servidor BLE ativo · " + (page.status.spw_connected ? "SPW autorizado" : "Sem sessão SPW") : (page.status.ble || {}).status === "starting" ? "Iniciando Bluetooth…" : "Bluetooth indisponível"; color: Theme.muted; font.pixelSize: 13 * page.textScale; wrapMode: Text.WordWrap }
    StableListModel { id: stableItems; items: page.devices; keyField:"id" }
    ListView {
        width: parent.width; height: Math.max(100, (page.screens ? page.screens.viewportHeight : 350) - accessCard.height - radioStatus.implicitHeight - 20); clip: true; spacing: 7
        model: stableItems; ScrollBar.vertical: ScrollBar {}
        delegate: MenuRow {
            required property var payload
            property var modelData: payload
            width: ListView.view.width; title: modelData.name
            subtitle: modelData.connected ? "Enlace Bluetooth ativo" : modelData.paired ? "Pareado no sistema" : "Conhecido pelo adaptador"
            iconName: "bluetooth"; accent: modelData.connected ? Theme.success : "#93c5fd"
            trailing: ""; actionText: modelData.connected ? "Desconectar" : ""
            actionEnabled: !page.changing
            onActionActivated: ser.mutate("bluetooth-change", "POST", "/api/connectivity", {action:"bluetooth.disconnect", device_id:modelData.id})
            onActivated: { deviceDetails.value = modelData; deviceDetails.open() }
        }
        Label { anchors.centerIn: parent; visible: !page.devices.length; text: page.loading ? "Consultando dispositivos…" : "Nenhum dispositivo encontrado"; color: Theme.muted }
    }
    Dialog {
        id: deviceDetails; parent: Overlay.overlay;  width: Math.min(440, parent.width - 32)
        property var value: ({})
        title: value.name || "Dispositivo Bluetooth"; modal: true; standardButtons: Dialog.Close
        Label { width: parent.width; text: "Identificador: " + (deviceDetails.value.id || "—") + "\nEnlace: " + (deviceDetails.value.connected ? "conectado" : "desconectado") + "\nPareamento nativo: " + (deviceDetails.value.paired ? "sim" : "não"); wrapMode: Text.WrapAnywhere }
    }
}
