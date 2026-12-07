import QtQuick 2.15
Rectangle {
    id: card
    property string label: ""
    property string value: "—"
    property string unit: ""
    property color accent: "#7dd3fc"
    width: parent.width; height: Math.max(92, labels.implicitHeight + 26); radius: 10; color: Theme.surface; border.color: Theme.border
    Rectangle { x: 0; y: 14; width: 3; height: parent.height - 28; radius: 1; color: card.accent }
    Column { id: labels; x: 14; width: parent.width - 28; anchors.verticalCenter: parent.verticalCenter; spacing: 7
        Text { width: parent.width; text: card.label; color: Theme.muted; font.pixelSize: 13 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); elide: Text.ElideRight }
        Text { width: parent.width; text: card.value + (card.unit && card.value !== "—" ? " " + card.unit : ""); color: card.accent; font.pixelSize: 23 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); font.bold: true; elide: Text.ElideRight }
    }
}
