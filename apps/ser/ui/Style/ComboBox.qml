import QtQuick 2.15
import QtQuick.Controls.Basic as Basic
Basic.ComboBox {
    id: control
    implicitHeight: 46
    background: Rectangle { radius: 10; color: "#29405a"; border.color: control.activeFocus ? "#7dd3fc" : "#476079" }
}
