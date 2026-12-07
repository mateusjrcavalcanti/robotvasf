import QtQuick 2.15
import QtQuick.Layouts 1.15
RowLayout {
    id: row
    property string label: ""
    property string value: "—"
    property color valueColor: Theme.text
    width: parent.width; spacing: 12
    Text { Layout.preferredWidth: Math.min(150, row.width * 0.34); Layout.alignment: Qt.AlignTop; text: row.label; color: Theme.muted; font.pixelSize: 13 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); wrapMode: Text.WordWrap }
    Text { Layout.fillWidth: true; text: row.value; color: row.valueColor; font.pixelSize: 14 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); wrapMode: Text.WrapAnywhere }
}
