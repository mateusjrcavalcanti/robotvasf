import QtQuick 2.15

Column {
    id: context
    property var observedSettingsRevision: null
    function syncConfiguration() {
        if (!pageActive || requestKey !== "settings") return
        var revision = status.settings_revision
        if (revision !== undefined && revision !== observedSettingsRevision) {
            observedSettingsRevision = revision
            ser.fetch("settings", "/api/local/settings")
        }
    }
    Connections {
        target: context.screens
        function onStatusChanged() { Qt.callLater(context.syncConfiguration) }
        function onCurrentScreenChanged() { Qt.callLater(context.syncConfiguration) }
        function onVisibleChanged() { Qt.callLater(context.syncConfiguration) }
    }
    function formatNumber(value, decimals, unit) { return value === undefined || value === null || !isFinite(Number(value)) ? "—" : Number(value).toFixed(decimals || 0) + (unit ? " " + unit : "") }
    property var screens: null
    property string routeName: ""
    property string requestKey: ""
    readonly property bool pageActive: !!screens && screens.visible && screens.currentScreen === routeName && visible
    property var errorKeys: requestKey ? [requestKey] : []
    readonly property string errorText: {
        if (typeof ser === "undefined" || !ser) return ""
        var errors = ser.errors || {}
        for (var i=0;i<errorKeys.length;++i) if(errors[errorKeys[i]]) return errors[errorKeys[i]]
        return ""
    }
    property bool canRefresh: !!requestKey
    readonly property bool loading: !!requestKey && typeof ser !== "undefined" && !!ser && !!ser.busy[requestKey]
    readonly property string currentScreen: screens ? screens.currentScreen : ""
    readonly property var status: screens ? screens.status : ({})
    readonly property var responses: screens ? screens.responses : ({})
    readonly property var selectedModule: screens ? screens.selectedModule : ({})
    readonly property var selectedNetwork: screens ? screens.selectedNetwork : ({})
    readonly property var selectedError: screens ? screens.selectedError : ({})
    readonly property var selectedExecution: screens ? screens.selectedExecution : ({})
    readonly property real textScale: screens ? screens.textScale : 1
}
