import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    id: page; width: parent.width
    StableListModel { id: stableItems; items: ser.modules || []; keyField:"address" }
    ListView {
        width: parent.width; height: page.screens ? page.screens.viewportHeight : 340; clip: true; spacing: 8
        model: stableItems; ScrollBar.vertical: ScrollBar {}
        delegate: MenuRow {
            required property var payload
            property var modelData: payload
            width: ListView.view.width; title: modelData.name
            subtitle: "Endereço 0x" + Number(modelData.address).toString(16).toUpperCase() + " · " + (modelData.capabilities || []).join(", ")
            iconName: (modelData.capabilities || []).indexOf("motor_de_passo") >= 0 ? "stepper" : (modelData.capabilities || []).indexOf("servomotor") >= 0 ? "servo" : (modelData.capabilities || []).indexOf("infravermelho") >= 0 ? "infrared" : "environment"
            accent: "#fdba74"
            onActivated: { page.screens.selectedModule = modelData; page.screens.navigate("Módulo") }
        }
        Label { anchors.centerIn: parent; text: "Nenhum módulo conectado"; color: Theme.muted; visible: !((ser.modules || []).length) }
    }
}
