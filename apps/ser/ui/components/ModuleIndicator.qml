import QtQuick 2.15
import QtQuick.Controls 2.15

Item {
    id: indicator
    objectName: "moduleIndicator_" + (module.id || module.address)
    property var module: ({})
    signal activated()
    property bool available: module.available !== false && module.available !== null
    property string iconName: {
        if (module.icon) return module.icon
        var capabilities = module.capabilities || []
        if (capabilities.indexOf("ambiental") >= 0) return "environment"
        if (capabilities.indexOf("infravermelho") >= 0) return "infrared"
        if (capabilities.indexOf("motor_de_passo") >= 0) return "stepper"
        if (capabilities.indexOf("servomotor") >= 0) return "servo"
        return ""
    }
    width: 44; height: 44
    opacity: module.available === null ? 0.55 : 1
    Rectangle {
        anchors.fill: parent; radius: 5
        visible: module.available === false
        color: "#4c1018"; border.color: "#f87171"; border.width: 1
    }
    ToolButton {
        id: pointer
        anchors.fill: parent; padding: 10
        Accessible.name: module.name || "Módulo"
        onClicked: indicator.activated()
        background: Item {}
        icon.source: indicator.iconName ? "../assets/modules/" + indicator.iconName + ".svg" : ""
        icon.width: 20; icon.height: 20
        icon.color: module.available === false ? "#ff5555" : "white"
    }

    Text { visible: module.available === false; text: "!"; color: "#ffffff"; font.bold: true; font.pixelSize: 12; anchors.right: parent.right; anchors.top: parent.top }
    ToolTip.visible: pointer.hovered || pointer.down
    ToolTip.text: (module.name || "Módulo") + (module.native ? " · nativo" : " · 0x" + Number(module.address || 0).toString(16).toUpperCase()) + (module.available === null ? " · verificando…" : available ? " · disponível" : " · indisponível") + (module.detail ? " · " + module.detail : "")
}
