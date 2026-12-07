import QtQuick 2.15
import QtQuick.Controls.Basic as Basic
Basic.Button {
    id: control
    implicitHeight: Math.max(46, contentItem.implicitHeight + 16)
    background: Rectangle { radius: 10; color: control.down ? "#365b7b" : control.hovered ? "#304b68" : "#29405a"; border.color: control.activeFocus ? "#7dd3fc" : "#476079"; opacity: control.enabled ? 1 : 0.45 }
}
