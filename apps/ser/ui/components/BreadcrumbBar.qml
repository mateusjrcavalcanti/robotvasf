import QtQuick 2.15
import QtQuick.Controls 2.15
Item {
    id: bar
    property var entries: []
    signal activated(int index)
    implicitHeight: 48
    readonly property var displayed: {
        var result = []
        for (var i = 0; i < entries.length; ++i) {
            if (entries.length > 4 && i === 1) { result.push({label:"…", index:-1}); i = entries.length - 3 }
            result.push({label:entries[i], index:i})
        }
        return result
    }
    Flickable {
        anchors.fill: parent; contentWidth: crumbs.width; contentHeight: height; clip: true
        flickableDirection: Flickable.HorizontalFlick
        onContentWidthChanged: contentX = Math.max(0, contentWidth - width)
        Row {
            id: crumbs; height: parent.height; spacing: 2
            Repeater {
                model: bar.displayed
                Row {
                    height: bar.height; spacing: 2
                    Text { text: "›"; visible: index > 0; color: Theme.muted; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 22 }
                    CompactButton {
                        anchors.verticalCenter: parent.verticalCenter; width: Math.min(implicitWidth, bar.width < 500 ? 145 : 200)
                        text: modelData.label; flat: true
                        icon.source: modelData.index === 0 ? Theme.icon("home") : ""
                        icon.color: Theme.text; icon.width: 19; icon.height: 19
                        font.bold: modelData.index === bar.entries.length - 1
                        enabled: modelData.index !== bar.entries.length - 1
                        opacity: 1
                        onClicked: modelData.index < 0 ? ancestors.popup() : bar.activated(modelData.index)
                    }
                }
            }
        }
    }
    Menu {
        id: ancestors
        Repeater { model: bar.entries.length; MenuItem { text: bar.entries[index]; visible: index > 0 && index < bar.entries.length - 2; height: visible ? implicitHeight : 0; onTriggered: bar.activated(index) } }
    }
}
