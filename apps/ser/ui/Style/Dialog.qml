import QtQuick 2.15
import QtQuick.Controls.Basic as Basic
import QtQuick.Controls 2.15
import QtQuick.Window 2.15
Basic.Dialog {
    id: control
    implicitWidth: 420
    property real keyboardInset: parent && parent.Window.window ? parent.Window.window.keyboardInset || 0 : 0
    x: parent ? (parent.width - width) / 2 : 0
    y: parent ? Math.max(8,(parent.height - keyboardInset - height) / 2) : 0
    header: Label {
        text: control.title; visible: !!text; wrapMode: Text.WordWrap
        font.bold: true; font.pixelSize: 18 * (typeof ser !== "undefined" && ser ? ser.preferences.textScale || 1 : 1)
        leftPadding: 16; rightPadding: 16; topPadding: 14; bottomPadding: 8
    }
    padding: 16
    background: Rectangle { radius: 12; color: "#1c2e43"; border.color: "#607c98" }
}
