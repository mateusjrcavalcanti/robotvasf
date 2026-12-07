import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    id:page;width:parent.width;spacing:10;requestKey:"executions"
    property var execution:status.execution || ({})
    property var observedRevision:null
    function syncRevision() {var revision=status.execution_revision;if(pageActive && revision !== undefined && revision !== observedRevision){observedRevision=revision;ser.fetch("executions","/api/diagnostics/executions")}}
    onStatusChanged:syncRevision()
    onPageActiveChanged:syncRevision()
    Column {
        id:summary;width:parent.width;spacing:8
        PropertyRow { label:"Programa atual";value:page.execution.program_id === undefined || page.execution.program_id === null ? "Nenhum" : String(page.execution.program_id) }
        PropertyRow { label:"Estado";value:page.execution.status || "—";valueColor:page.execution.status === "running" ? Theme.success : Theme.muted }
        Text { width:parent.width;visible:!!page.execution.error;text:page.execution.error || "";color:"#fca5a5";font.pixelSize:13 * page.textScale;wrapMode:Text.WordWrap }
        Button { visible:page.execution.status === "running";text:"Parar programa";icon.source:Theme.icon("stop");palette.buttonText:"#fecaca";onClicked:ser.stopProgram() }
    }
    Text { id:historyTitle;text:"Histórico";color:Theme.text;font.pixelSize:16 * page.textScale;font.bold:true }
    StableListModel {id:stableItems;items:(page.responses.executions || {}).items || [];keyField:"time"}
    ListView {
        width:parent.width;height:Math.max(100,(page.screens ? page.screens.viewportHeight : 350)-summary.implicitHeight-historyTitle.implicitHeight-20)
        clip:true;spacing:8;model:stableItems;ScrollBar.vertical:ScrollBar {}
        delegate:MenuRow {
            required property var payload;width:ListView.view.width
            title:({completed:"Concluído",failed:"Falhou",cancelled:"Interrompido",running:"Executando",received:"Recebido",started:"Iniciado"})[payload.status || payload.event] || payload.status || payload.event || "Execução"
            subtitle:payload.error || payload.time || "";iconName:"history";accent:payload.status === "failed" ? "#fda4af" : payload.status === "completed" ? Theme.success : "#c4b5fd"
            onActivated:{page.screens.selectedExecution=payload;page.screens.navigate("Execução anterior")}
        }
        Label {anchors.centerIn:parent;visible:!stableItems.count;text:page.loading ? "Consultando histórico…" : "Nenhuma execução registrada";color:Theme.muted}
    }
}
