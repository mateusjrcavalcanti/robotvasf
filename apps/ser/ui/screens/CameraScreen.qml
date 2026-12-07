import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    errorKeys: ["camera","detect-test"]
    id: page; width: parent.width; spacing: 10; requestKey: "camera"
    property var camera: responses.camera || ({})
    PropertyRow { label: "Câmera"; value: page.camera.model || "—" }
    PropertyRow { label: "Estado"; value: page.loading && page.camera.available === undefined ? "Consultando…" : page.camera.available ? "Disponível" : "Indisponível"; valueColor: page.camera.available === undefined ? Theme.muted : page.camera.available ? Theme.success : "#fca5a5" }
    PropertyRow { label: "Modo ativo"; value: page.camera.active_mode || "Nenhum" }
    PropertyRow { label: "Modelos instalados"; value: (page.camera.installed_modes || []).join(", ") || "Nenhum" }
    Button { text: ser.busy["detect-test"] ? "Detectando…" : "Testar detecção de objetos"; icon.source: Theme.icon("camera"); enabled: (page.status.execution || {}).status !== "running" && page.camera.available === true && !ser.busy["detect-test"]; onClicked: ser.mutate("detect-test", "POST", "/api/pi/camera/detect", {}) }
    Repeater { model: (page.responses["detect-test"] || {}).detections || []; MenuRow { title: modelData.label; subtitle: Math.round(modelData.confidence * 100) + "% de confiança"; iconName: "eye"; accent: Theme.success; trailing: ""; interactive: false } }
    Text { visible: !!page.responses["detect-test"] && !((page.responses["detect-test"] || {}).detections || []).length; text: "Nenhum objeto detectado no teste."; color: Theme.muted; font.pixelSize: 13 * page.textScale }
    TechnicalDetails { value: page.camera }
}
