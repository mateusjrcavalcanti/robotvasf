import QtQuick 2.15
import QtQuick.Controls 2.15
Button {
    implicitHeight: Math.max(46, contentItem.implicitHeight + topPadding + bottomPadding)
    leftPadding: 10; rightPadding: 10
    topPadding: 4; bottomPadding: 4
}
