import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"
ScreenContext {
    id: page; width: parent.width; spacing: 10; requestKey: "errors"
    property var observedRevision: null
    function syncRevision() { var revision=status.errors_revision; if(pageActive && revision !== undefined && revision !== observedRevision) {observedRevision=revision;ser.fetch("errors","/api/diagnostics/errors")} }
    onStatusChanged:syncRevision()
    onPageActiveChanged:syncRevision()
    function refresh() { ser.fetch("errors","/api/diagnostics/errors"); ser.fetch("timing","/api/diagnostics/timing") }
    Text { id:healthText; width:parent.width;text:page.status.hardware_error || "SER online";color:page.status.hardware_error ? "#fca5a5" : Theme.success;font.pixelSize:15 * page.textScale;wrapMode:Text.WordWrap }
    Flow {
        id:tools; width:parent.width;spacing:8
        Button { text:"Áudio";icon.source:Theme.icon("volume");onClicked:page.screens.navigate("Áudio") }
        Button { text:"Câmera";icon.source:Theme.icon("camera");onClicked:page.screens.navigate("Câmera e IA") }
        Button { text:"Orientação";icon.source:Theme.icon("orientation");onClicked:page.screens.navigate("Orientação") }
        Button { text:"Sobre";icon.source:Theme.icon("info");onClicked:page.screens.navigate("Sobre") }
    }
    RowLayout {
        id:historyTitle;width:parent.width
        Text { Layout.fillWidth:true;text:"Falhas registradas";color:Theme.text;font.pixelSize:16 * page.textScale;font.bold:true }
        Button { text:"Desempenho";onClicked:{ser.fetch("timing","/api/diagnostics/timing");performance.open()} }
    }
    StableListModel { id:stableItems;items:(page.responses.errors || {}).errors || [];keyField:"time" }
    ListView {
        width:parent.width;height:Math.max(100,(page.screens ? page.screens.viewportHeight : 350)-healthText.implicitHeight-tools.height-historyTitle.height-30)
        clip:true;spacing:8;model:stableItems;ScrollBar.vertical:ScrollBar {}
        delegate:MenuRow { required property var payload;width:ListView.view.width;title:payload.message || "Falha";subtitle:(payload.source || "") + " · " + (payload.time || "");iconName:"warning";accent:"#fda4af";onActivated:{page.screens.selectedError=payload;page.screens.navigate("Falha")} }
        Label { anchors.centerIn:parent;visible:!stableItems.count;text:page.loading ? "Consultando falhas…" : "Nenhuma falha registrada";color:Theme.muted }
    }
    Dialog {
        id:performance;parent:Overlay.overlay;width:Math.min(640,parent.width-32);height:Math.min(420,parent.height-32);title:"Desempenho";modal:true;standardButtons:Dialog.Close
        contentItem:Flickable {
            clip:true;contentWidth:width;contentHeight:performanceContent.implicitHeight;ScrollBar.vertical:ScrollBar {}
            Column { id:performanceContent;width:parent.width;spacing:12
                Label { text:"Interface · tempos medidos";font.bold:true }
                Repeater { model:Object.keys(ser.uiTimings || {});PropertyRow { label:modelData.replace("page.","").replace("request.","Consulta · ").replace(".first_frame"," · primeiro quadro").replace(".loaded"," · estrutura").replace(".feedback"," · resposta visual");value:"p95 " + Number(ser.uiTimings[modelData].p95_ms).toFixed(1) + " ms" } }
                Label { width:parent.width;visible:!Object.keys(ser.uiTimings || {}).length;text:"Navegue pelas telas para registrar medições.";wrapMode:Text.WordWrap }
                TechnicalDetails { value:page.responses.timing || {} }
            }
        }
    }
}
