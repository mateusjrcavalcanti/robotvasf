import QtQuick 2.15
import QtQuick.Controls 2.15

Item {
    id: split
    property Component masterContent
    property Component detailContent
    property real masterFraction: 0.43
    property real gap: 10
    width: parent ? parent.width : 700
    height: 320

    Rectangle {
        x: 0; y: 0; width: Math.round(split.width * split.masterFraction) - split.gap / 2; height: split.height
        radius: 11; color: "#991e293b"; border.color: "#607189"
    }
    Flickable {
        id: masterPane
        x: 1; y: 1; width: Math.round(split.width * split.masterFraction) - split.gap / 2 - 2; height: split.height - 2
        clip: true; contentWidth: width
        contentHeight: masterLoader.item ? masterLoader.item.implicitHeight + 20 : 0
        ScrollBar.vertical: ScrollBar {}
        Loader { id: masterLoader; x: 10; y: 10; width: masterPane.width - 20; sourceComponent: split.masterContent }
    }
    Rectangle {
        x: Math.round(split.width * split.masterFraction) + split.gap / 2; y: 0
        width: split.width - x; height: split.height
        radius: 11; color: "#991e293b"; border.color: "#607189"
    }
    Flickable {
        id: detailPane
        x: Math.round(split.width * split.masterFraction) + split.gap / 2 + 1; y: 1
        width: split.width - x - 1; height: split.height - 2
        clip: true; contentWidth: width
        contentHeight: detailLoader.item ? detailLoader.item.implicitHeight + 20 : 0
        ScrollBar.vertical: ScrollBar {}
        Loader { id: detailLoader; x: 10; y: 10; width: detailPane.width - 20; sourceComponent: split.detailContent }
    }
}
