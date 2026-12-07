import QtQuick 2.15
import QtQuick.Controls 2.15
Rectangle {
    id: row
    property string title: ""
    property string subtitle: ""
    property string symbol: ""
    property string iconName: symbol ? Theme.symbolIcon(symbol) : ""
    property color accent: "#7dd3fc"
    property string trailing: "›"
    property string actionText: ""
    property bool actionEnabled: true
    property bool interactive: true
    signal activated()
    signal actionActivated()
    width: parent ? parent.width : 400
    height: Math.max(60, labels.implicitHeight + 22)
    radius: 10
    color: pointer.pressed ? "#365773" : pointer.containsMouse && interactive ? Theme.raised : Theme.surface
    border.color: Theme.border
    MouseArea { id: pointer; anchors.fill: parent; enabled: row.interactive; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: row.activated() }
    Rectangle {
        x: 12; width: 36; height: 36; radius: 9; anchors.verticalCenter: parent.verticalCenter; visible: !!row.iconName
        color: Qt.rgba(row.accent.r, row.accent.g, row.accent.b, 0.16)
        ToolButton { anchors.fill: parent; padding: 7; icon.source: Theme.icon(row.iconName); icon.color: row.accent; background: Item {}
            enabled: false }
    }
    Column {
        id: labels; x: row.iconName ? 60 : 14; width: Math.max(20, row.width - x - (row.actionText ? rowAction.width + 22 : 35))
        anchors.verticalCenter: parent.verticalCenter; spacing: 4
        Text { text: row.title; color: Theme.text; font.pixelSize: 15 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); font.bold: true; width: parent.width; elide: Text.ElideRight }
        Text { text: row.subtitle; color: Theme.muted; font.pixelSize: 12 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1); visible: !!row.subtitle; width: parent.width; elide: Text.ElideRight }
    }
    Text { anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; text: row.trailing; visible: !row.actionText; color: Theme.muted; font.pixelSize: 24 }
    Button { id: rowAction; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; visible: !!row.actionText; text: row.actionText; enabled: row.actionEnabled; onClicked: row.actionActivated() }
}
