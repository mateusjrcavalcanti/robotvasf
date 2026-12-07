pragma Singleton
import QtQuick 2.15
QtObject {
    readonly property color background: "#101c2b"
    readonly property color surface: "#1c2e43"
    readonly property color raised: "#29405a"
    readonly property color border: "#476079"
    readonly property color text: "#f1f5f9"
    readonly property color muted: "#afc1d5"
    readonly property color primary: "#287dab"
    readonly property color danger: "#9b3d4c"
    readonly property color success: "#6ee7b7"
    readonly property color warning: "#fbbf24"
    function icon(name) {
        var nativeIcons = {camera:"camera", orientation:"gyroscope", microphone:"microphone", speaker:"speaker", modules:"environment", environment:"environment", infrared:"infrared", stepper:"stepper", servo:"servo"}
        return name ? Qt.resolvedUrl("../assets/" + (nativeIcons[name] ? "modules/" + nativeIcons[name] : "icons/" + name) + ".svg") : ""
    }
    function symbolIcon(symbol) { return ({"◉":"wifi", "ᛒ":"bluetooth", "▣":"device", "♫":"volume", "▤":"display", "▦":"modules", "◎":"camera", "▶":"play", "ⓘ":"info", "⚙":"settings", "!":"warning"})[symbol] || "info" }
}
