import QtQuick 2.15
import QtQuick.Controls 2.15
import "../components"
ScreenContext {
    id: page; width: parent.width; spacing: 10; requestKey: "orientation"
    property var readings: responses.orientation || ({})
    function refresh() { ser.fetch("orientation", "/api/pi/orientation") }
    onPageActiveChanged: if (pageActive) ser.watchResource("orientation","/api/pi/orientation/events"); else ser.unwatchResource("orientation")
    Component.onDestruction: if (typeof ser !== "undefined" && ser) ser.unwatchResource("orientation")
    Grid {
        width: parent.width; columns: width > 640 ? 3 : 2; spacing: 8
        property real cellWidth: (width - (columns - 1) * spacing) / columns
        MetricCard { width: parent.cellWidth; label: "Inclinação lateral"; value: page.formatNumber(page.readings.roll_deg,1); unit:"°"; accent:"#a5b4fc" }
        MetricCard { width: parent.cellWidth; label: "Inclinação frontal"; value: page.formatNumber(page.readings.pitch_deg,1); unit:"°"; accent:"#67e8f9" }
        MetricCard { width: parent.cellWidth; label: "Giro · eixo Z"; value: page.formatNumber((page.readings.gyroscope_deg_s || [])[2],1); unit:"°/s"; accent:"#c4b5fd" }
    }
    Repeater {
        model: [{label:"Aceleração",field:"acceleration_m_s2",unit:"m/s²"},{label:"Giroscópio",field:"gyroscope_deg_s",unit:"°/s"}]
        PropertyRow { label: modelData.label; value: "X " + page.formatNumber((page.readings[modelData.field] || [])[0],1) + "  ·  Y " + page.formatNumber((page.readings[modelData.field] || [])[1],1) + "  ·  Z " + page.formatNumber((page.readings[modelData.field] || [])[2],1) + " " + modelData.unit }
    }
    TechnicalDetails { value: page.readings }
}
