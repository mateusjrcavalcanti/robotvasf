import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"
ScreenContext {
    errorKeys: ["settings","volume-save","audio-test"]
    id: page; width: parent.width; spacing: 12; requestKey: "settings"
    property bool dirty: false
    property int savedVolume: -1
    property int unmutedVolume: 60
    property bool supported: (responses.settings || {}).volume !== null && (responses.settings || {}).volume !== undefined
    function applySettings(settings) { if (settings.volume !== null && settings.volume !== undefined) { savedVolume = settings.volume; if (!dirty) volumeSlider.value = savedVolume; if (Math.round(volumeSlider.value) === savedVolume) dirty = false; if (savedVolume > 0) unmutedVolume = savedVolume } }
    Text { text: page.supported ? "Volume: " + Math.round(volumeSlider.value) + "%" : "Controle de volume indisponível"; color: Theme.text; font.pixelSize: 18 * page.textScale; font.bold: true }
    RowLayout {
        width: parent.width; spacing: 10
        Slider { id: volumeSlider; Layout.fillWidth: true; from: 0; to: 100; enabled: page.supported; onMoved: page.dirty = true }
        Button { text: "Aplicar"; enabled: page.supported && Math.round(volumeSlider.value) !== page.savedVolume && !page.loading && !ser.busy["volume-save"]; onClicked: { page.dirty = false; ser.mutate("volume-save", "PATCH", "/api/local/settings", {volume:Math.round(volumeSlider.value)}) } }
    }
    Flow {
        width: parent.width; spacing: 8
        Button { text: page.savedVolume === 0 ? "Restaurar som" : "Silenciar"; icon.source: Theme.icon(page.savedVolume === 0 ? "volume" : "mute"); enabled: page.supported && !page.loading && !ser.busy["volume-save"]; onClicked: { page.dirty = false; ser.mutate("volume-save", "PATCH", "/api/local/settings", {volume:page.savedVolume === 0 ? page.unmutedVolume : 0}) } }
        Button { text: ser.busy["audio-test"] ? "Tocando…" : "Testar som"; icon.source: Theme.icon("play"); enabled: (page.status.execution || {}).status !== "running" && !ser.busy["audio-test"]; onClicked: ser.mutate("audio-test", "POST", "/api/pi/audio/tone", {}) }
    }
    MenuRow { title: "Diagnóstico de áudio"; subtitle: "Entrada, saída e teste do microfone"; iconName: "microphone"; accent: "#6ee7b7"; onActivated: page.screens.navigate("Áudio") }
}
