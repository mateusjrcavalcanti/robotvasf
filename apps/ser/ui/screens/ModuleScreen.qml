import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"
ScreenContext {
    id: page; width: parent.width; spacing: 10
    property var moduleInfo: ({})
    requestKey: moduleInfo.address ? "module-" + moduleInfo.address : ""
    property var readings: responses[requestKey] || ({})
    property string actionKey: "module-action-" + moduleInfo.address
    property string stopKey: "module-stop-" + moduleInfo.address
    property bool actuatorsEnabled: (status.execution || {}).status !== "running" && !ser.busy[actionKey] && !ser.busy[stopKey]
    function has(capability) { return (moduleInfo.capabilities || []).indexOf(capability) >= 0 }
    function refresh() { if (moduleInfo.address) ser.fetch(requestKey, "/api/modules/" + moduleInfo.address + "/readings") }
    function command(action, value) { ser.mutate(action === "stepper.stop" ? stopKey : actionKey, "POST", "/api/modules/" + moduleInfo.address + "/action", {action:action, value:value || 0}) }
    onScreensChanged: if (screens) { moduleInfo = screens.selectedModule; refresh() }
    Connections { target: ser; function onRequestFinished(key, success) { if ((key === page.actionKey || key === page.stopKey) && success) page.refresh() } }
    errorKeys: [requestKey,actionKey,stopKey]
    function updateFeed() { if (pageActive && moduleInfo.address) ser.watchResource(requestKey,"/api/local/module-readings/" + moduleInfo.address + "/events"); else ser.unwatchResource(requestKey) }
    onPageActiveChanged: updateFeed()
    onModuleInfoChanged: updateFeed()
    Component.onDestruction: if (typeof ser !== "undefined" && ser) ser.unwatchResource(requestKey)
    PropertyRow { label: "Endereço"; value: "0x" + Number(page.moduleInfo.address || 0).toString(16).toUpperCase() }
    Grid {
        width: parent.width; columns: width > 620 ? 3 : 2; spacing: 8; visible: page.has("ambiental")
        property real cellWidth: (width - (columns - 1) * spacing) / columns
        MetricCard { width: parent.cellWidth; label: "Temperatura"; value: page.formatNumber(page.readings.temperature_c,1); unit: "°C"; accent: "#fdba74" }
        MetricCard { width: parent.cellWidth; label: "Umidade"; value: page.formatNumber(page.readings.humidity_percent,0); unit: "%"; accent: "#7dd3fc" }
        MetricCard { width: parent.cellWidth; label: "Luminosidade"; value: page.formatNumber(page.readings.light_percent,0); unit: "%"; accent: "#fde68a" }
    }
    Repeater { model: page.has("infravermelho") ? page.readings.infrared || [] : []; MenuRow { title: "Infravermelho · canal " + (index + 1); subtitle: modelData === null ? "Sem leitura" : modelData ? "Detectou" : "Livre"; iconName: "infrared"; accent: modelData === null ? Theme.muted : modelData ? Theme.warning : Theme.success; trailing: ""; interactive: false } }
    Column {
        width: parent.width; spacing: 8; visible: page.has("motor_de_passo")
        PropertyRow { label: "Motor de passo"; value: page.readings.stepper_running === undefined ? "—" : page.readings.stepper_running ? "Em movimento" : "Parado" }
        PropertyRow { label: "Posição"; value: page.formatNumber(page.readings.step_position,0,"passos") }
        RowLayout {
            width: parent.width; spacing: 8
            TextField { id: steps; Layout.preferredWidth: Math.min(170, parent.width * 0.3); text: "32"; placeholderText: "Passos"; inputMethodHints: Qt.ImhFormattedNumbersOnly; validator: IntValidator { bottom: -100000; top: 100000 } }
            Button { objectName: "moduleMove"; text: "Mover"; enabled: page.actuatorsEnabled && !page.readings.stepper_running && steps.acceptableInput; onClicked: page.command("stepper.move",Number(steps.text)) }
            Button { objectName: "moduleStop"; text: "Parar / desenergizar"; palette.buttonText: "#fecaca"; icon.source: Theme.icon("stop"); enabled: !ser.busy[page.stopKey]; onClicked: page.command("stepper.stop",0) }
        }
        Text { width: parent.width; text: "Valores positivos e negativos definem o sentido do movimento."; color: Theme.muted; font.pixelSize: 12 * page.textScale; wrapMode: Text.WordWrap }
    }
    Column {
        width: parent.width; spacing: 8; visible: page.has("servomotor")
        PropertyRow { label: "Servo atual"; value: page.formatNumber(page.readings.servo_degrees,0,"°") }
        RowLayout {
            width: parent.width; spacing: 8
            Slider { id: servo; Layout.fillWidth: true; from: 0; to: 180; value: 90; stepSize: 1 }
            SpinBox { id: angle; from: 0; to: 180; value: Math.round(servo.value); editable: true; onValueModified: servo.value = value }
            Button { text: "Posicionar"; enabled: page.actuatorsEnabled; onClicked: page.command("servo.position",Math.round(servo.value)) }
        }
    }
    Text { visible: (page.status.execution || {}).status === "running"; text: "Pare o programa para realizar comandos manuais."; color: Theme.warning; font.pixelSize: 12 * page.textScale }
    TechnicalDetails { value: page.readings }
}
