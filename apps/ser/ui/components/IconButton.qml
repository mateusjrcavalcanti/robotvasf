import QtQuick 2.15
import QtQuick.Controls 2.15
Button {
    id: control
    property string iconName: ""
    property string description: ""
    property bool compact: false
    implicitWidth: 46; implicitHeight: 46
    padding: compact ? 6 : 10
    icon.source: Theme.icon(iconName); icon.color: Theme.text; icon.width: 22; icon.height: 22
    display: AbstractButton.IconOnly
    Accessible.name: description
    ToolTip.visible: hovered || down
    ToolTip.text: description
    background: Rectangle { radius: 10; color: control.down ? "#365b7b" : control.hovered ? Theme.raised : Theme.surface; border.color: control.activeFocus ? "#7dd3fc" : Theme.border }
}
