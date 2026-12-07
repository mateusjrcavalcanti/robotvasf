import QtQuick 2.15
import QtQuick.Controls 2.15
Column {
    id: details
    property var value: ({})
    property bool expanded: false
    width: parent.width; spacing: 6
    CompactButton { text: (details.expanded ? "▾ " : "▸ ") + "Detalhes técnicos"; onClicked: details.expanded = !details.expanded }
    Text { width: parent.width; visible: details.expanded; text: !details.expanded ? "" : typeof details.value === "string" ? details.value : JSON.stringify(details.value, null, 2); color: Theme.muted; font.family: "monospace"; font.pixelSize: 12; wrapMode: Text.WrapAnywhere }
}
