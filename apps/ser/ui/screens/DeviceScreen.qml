import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"
ScreenContext {
    errorKeys: ["settings","device-save"]
    id: page; width: parent.width; spacing: 12; requestKey: "settings"
    property bool dirty: false
    property string savedName: ""
    function applySettings(settings) {
        savedName = settings.hostname || ""
        if (!dirty) deviceName.text = savedName
        if (deviceName.text === savedName) dirty = false
    }
    Text { text: "Nome do SER"; color: Theme.text; font.pixelSize: 16 * page.textScale; font.bold: true }
    RowLayout {
        width: Math.min(parent.width, 520); spacing: 8
        TextField { id: deviceName; objectName: "deviceNameInput"; Layout.fillWidth: true; maximumLength: 16; inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhPreferLowercase; placeholderText: "ser"; onTextEdited: page.dirty = text !== page.savedName; validator: RegularExpressionValidator { regularExpression: /^[a-z0-9]([a-z0-9-]*[a-z0-9])?$/ } }
        Button { text: "Salvar"; enabled: deviceName.acceptableInput && deviceName.text !== page.savedName && !page.loading && !!ser && !ser.busy["device-save"]; onClicked: ser.mutate("device-save", "PATCH", "/api/local/settings", {name:deviceName.text}) }
    }
    Text { width: parent.width; text: "Até 16 letras minúsculas, números ou hífens internos. A alteração pode exigir reconexão do SPW."; color: Theme.muted; font.pixelSize: 12 * page.textScale; wrapMode: Text.WordWrap }
    PropertyRow { label: "Bluetooth"; value: (page.responses.settings || {}).name || "—" }
    PropertyRow { label: "IP"; value: (page.responses.settings || {}).ip || "—" }
    PropertyRow { label: "Plataforma"; value: page.status.platform || "—" }
    PropertyRow { label: "Versão"; value: (page.responses.settings || {}).version || "—" }
}
