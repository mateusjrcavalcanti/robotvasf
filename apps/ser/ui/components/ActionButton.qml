import QtQuick 2.15
import QtQuick.Controls 2.15
Button {
    id: control
    property string label: ""
    property color accent: Theme.raised
    property string iconName: ""
    signal activated()
    width: parent ? parent.width : 220
    implicitHeight: 46
    text: label
    icon.source: Theme.icon(iconName); icon.color: "white"; icon.width: 20; icon.height: 20
    font.bold: true
    palette.buttonText: Theme.text
    opacity: enabled ? 1 : 0.48
    background: Rectangle { radius: 10; color: control.down ? Qt.lighter(control.accent, 1.2) : control.hovered ? Qt.lighter(control.accent, 1.1) : control.accent; border.color: control.activeFocus ? "#7dd3fc" : Theme.border }
    onClicked: activated()
}
