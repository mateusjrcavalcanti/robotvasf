import QtQuick 2.15
import QtQuick.Controls.Basic as Basic
Basic.Switch {
    id: control
    implicitHeight: 46
    indicator: Rectangle {
        implicitWidth: 56; implicitHeight: 32
        x: control.mirrored ? control.width - width - control.rightPadding : control.leftPadding
        y: (control.height - height) / 2; radius: 16
        color: control.checked ? "#287dab" : "#526177"
        opacity: control.enabled ? 1 : 0.45
        Rectangle { x: control.checked ? 27 : 3; y: 3; width: 26; height: 26; radius: 13; color: "#f1f5f9" }
    }
}
