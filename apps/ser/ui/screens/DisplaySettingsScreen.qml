import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    id: page; width: parent.width; spacing: 14; requestKey: "settings"
    Text { text: "Tamanho do texto"; color: Theme.text; font.pixelSize: 16 * page.textScale; font.bold: true }
    Flow {
        width: parent.width; spacing: 8
        ButtonGroup { id: textSizes }
        Repeater {
            model: [{name:"Normal",value:1}, {name:"Maior",value:1.2}, {name:"Muito grande",value:1.4}]
            RadioButton { required property var modelData; text: modelData.name; ButtonGroup.group: textSizes; checked: ser.preferences.textScale === modelData.value; onClicked: ser.setPreference("textScale", modelData.value) }
        }
    }
    Text { text: "Escurecer por inatividade"; color: Theme.text; font.pixelSize: 16 * page.textScale; font.bold: true }
    ComboBox { width: Math.min(parent.width, 310); model: ["Nunca", "Após 1 minuto", "Após 5 minutos", "Após 10 minutos"]; currentIndex: [0,1,5,10].indexOf(ser.preferences.idleMinutes); onActivated: ser.setPreference("idleMinutes", [0,1,5,10][currentIndex]) }
    Text { width: parent.width; text: "Durante a execução, a tela permanece ativa. Toque para sair do modo escurecido."; color: Theme.muted; font.pixelSize: 12 * page.textScale; wrapMode: Text.WordWrap }
    Switch { text: "Mostrar FPS durante a execução"; checked: !!ser.preferences.showFps; onClicked: ser.setPreference("showFps", checked) }
    TechnicalDetails { value: {brilho_fisico:(page.responses.settings || {}).backlight_available ? "Controle ainda não implementado" : "Não exposto pelo monitor"} }
}
