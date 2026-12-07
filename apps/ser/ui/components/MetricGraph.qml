import QtQuick 2.15

Rectangle {
    id: graph
    property string title: ""
    property string value: ""
    property var series: []
    property var colors: ["#38bdf8"]
    property real minimum: 0
    property real maximum: 100
    property string legend: ""
    property var cpuValues: []
    readonly property bool hasCpuValues: cpuValues && cpuValues.length > 0
    property bool showLegend: (cpuValues && cpuValues.length > 0) || legend.length > 0
    radius: 13
    color: "#991e293b"
    border.color: "#607189"
    border.width: 1

    onVisibleChanged: if (visible) plot.requestPaint()
    Text { x: 13; y: 11; width: Math.max(0, valueLabel.x - x - 6); elide: Text.ElideRight; text: graph.title; color: "#e2e8f0"; font.pixelSize: 15; font.bold: true }
    Text { id: valueLabel; anchors.right: parent.right; anchors.rightMargin: 13; y: 9; text: graph.value; color: "white"; font.pixelSize: 18; font.bold: true }
    Canvas {
        id: plot
        x: 13
        y: 38
        width: parent.width - 26
        height: Math.max(8, (graph.hasCpuValues ? cpuLegend.y - 8 : graph.showLegend ? parent.height - 28 : parent.height - 12) - y)
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.lineWidth = 1
            ctx.strokeStyle = "#486078"
            for (var grid = 0; grid <= 2; grid++) {
                var gy = grid * height / 2
                ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(width, gy); ctx.stroke()
            }
            for (var line = 0; line < graph.series.length; line++) {
                var points = graph.series[line]
                if (!points || points.length < 2) continue
                ctx.strokeStyle = graph.colors[line % graph.colors.length]
                ctx.lineWidth = 2
                ctx.beginPath()
                var started = false
                for (var i = 0; i < points.length; i++) {
                    if (points[i] === null || points[i] === undefined) { started = false; continue }
                    var x = (30 - points.length + i) * width / 29
                    var ratio = Math.max(0, Math.min(1, (points[i] - graph.minimum) / (graph.maximum - graph.minimum)))
                    var y = height * (1 - ratio)
                    if (!started) { ctx.moveTo(x, y); started = true } else ctx.lineTo(x, y)
                }
                ctx.stroke()
            }
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: graph; function onSeriesChanged() { if (graph.visible) plot.requestPaint() } }
    }
    Grid {
        id: cpuLegend
        objectName: "cpuLegend"
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - height - 8
        columns: 2; columnSpacing: 12; rowSpacing: 4
        visible: graph.hasCpuValues
        Repeater {
            model: Math.min(graph.cpuValues.length, graph.colors.length)
            Row {
                width: Math.min(60, Math.max(0, (graph.width - 38) / 2)); height: 13
                spacing: 3
                property color coreColor: graph.colors[index]
                Canvas {
                    width: 13; height: 13
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        ctx.strokeStyle = parent.coreColor
                        ctx.lineWidth = 1.2
                        ctx.strokeRect(3, 3, 7, 7)
                        for (var pin = 4; pin <= 8; pin += 4) {
                            ctx.beginPath()
                            ctx.moveTo(pin, 1); ctx.lineTo(pin, 3)
                            ctx.moveTo(pin, 10); ctx.lineTo(pin, 12)
                            ctx.moveTo(1, pin); ctx.lineTo(3, pin)
                            ctx.moveTo(10, pin); ctx.lineTo(12, pin)
                            ctx.stroke()
                        }
                    }
                }
                Text {
                    width: parent.width - 16; horizontalAlignment: Text.AlignHCenter
                    text: graph.cpuValues[index] === null || graph.cpuValues[index] === undefined
                          ? "—" : Number(graph.cpuValues[index]).toFixed(0) + "%"
                    color: parent.coreColor
                    font.pixelSize: 11
                    font.bold: true
                }
            }
        }
    }
    Text {
        x: 13; y: parent.height - 22
        visible: (!graph.cpuValues || graph.cpuValues.length === 0) && graph.legend.length > 0
        text: graph.legend
        color: "#a8b8cb"
        font.pixelSize: 11
        elide: Text.ElideRight
        width: parent.width - 26
    }
}
