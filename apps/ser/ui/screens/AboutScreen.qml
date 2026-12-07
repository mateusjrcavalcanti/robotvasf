import QtQuick 2.15
import "../components"
ScreenContext {
    id:page;width:parent.width;spacing:12;requestKey:"settings"
    Row { spacing:14
        Image { source:"../assets/logo_quadrada.png";width:80;height:60;fillMode:Image.PreserveAspectFit }
        Text { anchors.verticalCenter:parent.verticalCenter;text:"RobotVASF SER";color:Theme.text;font.pixelSize:21 * page.textScale;font.bold:true }
    }
    PropertyRow { label:"Nome";value:(page.responses.settings || {}).name || "—" }
    PropertyRow { label:"Versão";value:(page.responses.settings || {}).version || "—" }
    PropertyRow { label:"Plataforma";value:page.status.platform || "—" }
    PropertyRow { label:"IP";value:(page.responses.settings || {}).ip || "—" }
    MenuRow { title:"Diagnóstico";subtitle:"Estado, testes e falhas do SER";iconName:"info";onActivated:page.screens.navigate("Diagnóstico") }
}
