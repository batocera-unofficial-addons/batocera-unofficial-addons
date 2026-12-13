// Batocera Bluetooth: Batocera's Bluetooth in Plasma's system tray (on/off,
// paired devices); pairing new ones opens Batocera Settings > Bluetooth.
// Written by kdeplasma-fileactions (Batocera side); changes here are replaced.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents3
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    property var bt: ({ paired: [] })
    property bool loaded: false
    property int counter: 0
    property var callbacks: ({})
    readonly property bool busy: !!bt.busy
    readonly property var connected: (bt.paired || []).filter(d => d.connected)

    function run(cmd, cb) {
        counter += 1
        var src = cmd + " # " + counter + "-" + Date.now()
        callbacks[src] = cb
        exec.connectSource(src)
    }
    function ask(op, args) {
        run("/usr/local/bin/batocera-ask " + Qt.btoa(encodeURIComponent(JSON.stringify(Object.assign({ ask: op }, args || {})))),
            function (stdout) {
                try { var r = JSON.parse(stdout); if (r.ok) { root.bt = r; root.loaded = true } } catch (e) {}
            })
    }
    function typeIcon(t) {
        if (t === "joystick" || t === "gamepad") return "input-gaming"
        if (t === "audio" || t === "headset" || t === "headphones") return "audio-headphones"
        if (t === "keyboard") return "input-keyboard"
        if (t === "mouse") return "input-mouse"
        return "preferences-system-bluetooth"
    }

    Plasmoid.icon: !loaded || !bt.enabled ? "network-bluetooth-inactive"
                 : connected.length > 0 ? "network-bluetooth-activated" : "network-bluetooth"
    Plasmoid.status: loaded && bt.adapter === false && !bt.enabled ? PlasmaCore.Types.PassiveStatus : PlasmaCore.Types.ActiveStatus
    toolTipMainText: "Bluetooth"
    toolTipSubText: !loaded ? "" : !bt.enabled ? "Off"
                  : connected.length ? connected.map(d => d.name).join("\n") : "On, nothing connected"

    P5Support.DataSource {
        id: exec
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            var cb = root.callbacks[source]
            delete root.callbacks[source]
            disconnectSource(source)
            if (cb) cb(data["stdout"])
        }
    }
    Timer {
        interval: root.expanded || root.busy ? 2000 : 8000
        running: true; repeat: true; triggeredOnStart: true
        onTriggered: root.ask("bt.state")
    }

    fullRepresentation: PlasmaExtras.Representation {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 18
        Layout.minimumHeight: Kirigami.Units.gridUnit * 16
        collapseMarginsHint: true

        header: PlasmaExtras.PlasmoidHeading {
            RowLayout {
                anchors.fill: parent
                PlasmaComponents3.Switch {
                    text: "Bluetooth"
                    checked: !!root.bt.enabled
                    enabled: !root.busy
                    onToggled: root.ask("bt.set", { action: "enable", on: checked })
                }
                Item { Layout.fillWidth: true }
                PlasmaComponents3.BusyIndicator {
                    visible: root.busy; running: visible
                    Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                    Layout.preferredWidth: Layout.preferredHeight
                }
                PlasmaComponents3.ToolButton {
                    icon.name: "list-add"
                    text: "Add device…"
                    enabled: !!root.bt.enabled
                    onClicked: { root.run("/usr/local/bin/batocera-settings bluetooth >/dev/null 2>&1 &", null); root.expanded = false }
                }
            }
        }

        contentItem: ColumnLayout {
            PlasmaComponents3.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                visible: text !== ""
                wrapMode: Text.Wrap
                text: root.busy ? root.bt.busy : (root.bt.message || "")
                color: root.bt.error && !root.busy ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
            }
            PlasmaComponents3.ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !!root.bt.enabled
                contentItem: ListView {
                    model: root.bt.enabled ? (root.bt.paired || []) : []
                    spacing: Kirigami.Units.smallSpacing
                    delegate: PlasmaComponents3.ItemDelegate {
                        id: row
                        required property var modelData
                        width: ListView.view.width
                        contentItem: RowLayout {
                            Kirigami.Icon {
                                source: root.typeIcon(row.modelData.type)
                                Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                                Layout.preferredHeight: Layout.preferredWidth
                            }
                            ColumnLayout {
                                spacing: 0
                                Layout.fillWidth: true
                                PlasmaComponents3.Label { text: row.modelData.name; font.bold: row.modelData.connected; elide: Text.ElideRight; Layout.fillWidth: true }
                                PlasmaComponents3.Label { opacity: 0.7; text: row.modelData.connected ? "Connected" : "Not connected" }
                            }
                            PlasmaComponents3.Button {
                                text: row.modelData.connected ? "Disconnect" : "Connect"
                                enabled: !root.busy
                                onClicked: root.ask("bt.set", { action: row.modelData.connected ? "disconnect" : "connect", addr: row.modelData.addr })
                            }
                        }
                    }
                }
            }
            PlasmaExtras.PlaceholderMessage {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: root.loaded && (!root.bt.enabled || (root.bt.paired || []).length === 0)
                iconName: root.bt.enabled ? "preferences-system-bluetooth" : "network-bluetooth-inactive"
                text: root.bt.enabled ? "No paired devices" : "Bluetooth is off"
                explanation: root.bt.enabled ? "Add one with \"Add device…\"." : "Turn it on above, as in EmulationStation."
            }
        }
    }
}
