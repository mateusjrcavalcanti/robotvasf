import QtQuick 2.15
import "../components"
ScreenContext {
    id: page; width:parent.width; spacing:12
    property var errorInfo: ({})
    onScreensChanged: if(screens) errorInfo=screens.selectedError
    Text { width:parent.width; text:page.errorInfo.message || "Falha sem descrição"; color:"#fecaca"; font.pixelSize:18 * page.textScale; font.bold:true; wrapMode:Text.WordWrap }
    PropertyRow { label:"Origem"; value:page.errorInfo.source || "—" }
    PropertyRow { label:"Horário"; value:page.errorInfo.time || "—" }
    TechnicalDetails { value:page.errorInfo.traceback || page.errorInfo }
}
