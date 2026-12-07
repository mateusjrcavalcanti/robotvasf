import QtQuick 2.15
import "../components"
ScreenContext {
    id:page; width:parent.width; spacing:12
    property var record:({})
    onScreensChanged:if(screens)record=screens.selectedExecution
    PropertyRow { label:"Resultado";value:({completed:"Concluído",failed:"Falhou",cancelled:"Interrompido",running:"Executando"})[page.record.status] || page.record.status || page.record.event || "—" }
    PropertyRow { label:"Programa";value:page.record.program_id === undefined ? "—" : String(page.record.program_id) }
    PropertyRow { label:"Execução";value:page.record.execution_id === undefined ? "—" : String(page.record.execution_id) }
    PropertyRow { label:"Horário";value:page.record.time || "—" }
    Text { width:parent.width;visible:!!page.record.error;text:page.record.error || "";color:"#fca5a5";font.pixelSize:14 * page.textScale;wrapMode:Text.WordWrap }
    TechnicalDetails { value:page.record }
}
