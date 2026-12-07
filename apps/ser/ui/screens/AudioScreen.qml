import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    errorKeys: ["audio","audio-test","audio-capture"]
    id: page; width: parent.width; spacing: 10; requestKey: "audio"
    property var audio: responses.audio || ({})
    property bool idle: (status.execution || {}).status !== "running"
    PropertyRow { label:"Saída de áudio"; value: page.audio.playback === undefined ? "—" : page.audio.playback.available ? "Disponível" : "Indisponível"; valueColor: page.audio.playback && page.audio.playback.available ? Theme.success : Theme.muted }
    PropertyRow { label:"Microfone"; value: page.audio.capture === undefined ? "—" : page.audio.capture.available ? "Disponível" : "Indisponível"; valueColor: page.audio.capture && page.audio.capture.available ? Theme.success : Theme.muted }
    Flow {
        width: parent.width; spacing: 8
        Button { text: ser.busy["audio-test"] ? "Tocando…" : "Testar saída"; icon.source: Theme.icon("volume"); enabled: page.idle && !ser.busy["audio-test"] && !ser.busy["audio-capture"]; onClicked: ser.mutate("audio-test","POST","/api/pi/audio/tone",{}) }
        Button { text: ser.busy["audio-capture"] ? "Gravando…" : "Gravar 2 segundos"; icon.source: Theme.icon("microphone"); enabled: page.idle && !ser.busy["audio-capture"] && !ser.busy["audio-test"]; onClicked: ser.mutate("audio-capture","POST","/api/pi/audio/capture",{}) }
    }
    BusyIndicator { visible: !!ser.busy["audio-capture"]; running: visible }
    PropertyRow { visible: !!page.responses["audio-capture"]; label:"Última gravação"; value: page.formatNumber((page.responses["audio-capture"] || {}).samples,0,"amostras") + " · pico " + page.formatNumber((page.responses["audio-capture"] || {}).peak,0) }
    TechnicalDetails { value: page.audio }
}
