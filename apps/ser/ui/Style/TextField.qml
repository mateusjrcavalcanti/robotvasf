import QtQuick 2.15
import QtQuick.Controls.Basic as Basic
Basic.TextField {
    id: control
    implicitHeight: 46
    color: "#f1f5f9"; placeholderTextColor: "#afc1d5"; selectionColor: "#287dab"; selectedTextColor: "white"
    background: Rectangle { radius: 8; color: "#142235"; border.color: control.activeFocus ? "#7dd3fc" : "#476079" }
}
