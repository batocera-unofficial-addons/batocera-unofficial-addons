// Batocera Network: Batocera's wired and Wi-Fi state in Plasma's system tray,
// with Wi-Fi on/off, scanning and connecting through Batocera's own network
// settings (the same ones as EmulationStation > Network Settings).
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

    property var net: ({ networks: [] })
    property bool loaded: false
    property string askPasswordFor: ""

    readonly property string statusFile: "/var/lib/batocera-file-actions/network.json"
    readonly property bool wifiOn: !!net.wifiEnabled
    readonly property bool busy: !!net.busy
    readonly property var wired: net.wired || null
    readonly property var wifi: net.wifi || null
    readonly property bool online: (wired && wired.connected) || !!wifi

    function signalIcon(s) {
        if (s >= 80) return "network-wireless-signal-excellent"
        if (s >= 60) return "network-wireless-signal-good"
        if (s >= 40) return "network-wireless-signal-ok"
        if (s >= 20) return "network-wireless-signal-weak"
        return "network-wireless-signal-none"
    }
    function statusText() {
        if (!loaded) return "Waiting for Batocera…"
        var parts = []
        if (wired && wired.connected) parts.push("Wired: connected" + (wired.ip ? " (" + wired.ip + ")" : ""))
        if (wifi) parts.push("Wi-Fi: " + wifi.ssid + (wifi.ip ? " (" + wifi.ip + ")" : ""))
        else if (net.wifiPresent) parts.push(wifiOn ? "Wi-Fi: not connected" : "Wi-Fi: off")
        if (busy) parts.push(net.busy)
        return parts.length ? parts.join("\n") : "Not connected"
    }
    function send(req) {
        // base64 of URI-encoded JSON: only [A-Za-z0-9+/=] reach the shell
        exec.connectSource("/usr/local/bin/batocera-network "
                           + Qt.btoa(encodeURIComponent(JSON.stringify(req)))
                           + " # " + Date.now())
    }
    function refresh() { exec.connectSource("cat " + statusFile + " # " + Date.now()) }

    Plasmoid.icon: !loaded ? "network-offline"
                 : (wired && wired.connected) ? "network-wired-activated"
                 : wifi ? signalIcon(wifi.strength)
                 : busy ? "network-wireless-acquiring"
                 : wifiOn ? "network-wireless-disconnected" : "network-offline"
    Plasmoid.status: PlasmaCore.Types.ActiveStatus
    toolTipMainText: "Network"
    toolTipSubText: statusText()

    onExpandedChanged: () => {
        if (root.expanded) {
            refresh()
            if (wifiOn) send({ net: "scan" })
        } else {
            askPasswordFor = ""
        }
    }

    P5Support.DataSource {
        id: exec
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            if (source.indexOf("cat " + root.statusFile) === 0) {
                try {
                    root.net = JSON.parse(data["stdout"])
                    root.loaded = true
                } catch (e) {}
            }
            disconnectSource(source)
        }
    }

    Timer {
        interval: root.expanded || root.busy ? 1000 : 4000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: root.refresh()
    }

    compactRepresentation: Kirigami.Icon {
        source: Plasmoid.icon
        active: compactMouse.containsMouse
        MouseArea {
            id: compactMouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: root.expanded = !root.expanded
        }
    }

    fullRepresentation: PlasmaExtras.Representation {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 20
        Layout.minimumHeight: Kirigami.Units.gridUnit * 22
        collapseMarginsHint: true

        header: PlasmaExtras.PlasmoidHeading {
            RowLayout {
                anchors.fill: parent
                PlasmaComponents3.Switch {
                    text: "Wi-Fi"
                    visible: !!root.net.wifiPresent
                    checked: root.wifiOn
                    enabled: !root.busy
                    onToggled: root.send({ net: "wifi", on: checked })
                }
                Item { Layout.fillWidth: true }
                PlasmaComponents3.BusyIndicator {
                    visible: root.busy
                    running: visible
                    Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                    Layout.preferredWidth: Layout.preferredHeight
                }
                PlasmaComponents3.ToolButton {
                    icon.name: "view-refresh"
                    enabled: root.wifiOn && !root.busy
                    visible: !!root.net.wifiPresent
                    onClicked: root.send({ net: "scan" })
                    PlasmaComponents3.ToolTip { text: "Look for Wi-Fi networks" }
                }
            }
        }

        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing

            // Wired
            RowLayout {
                visible: !!root.wired
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                Kirigami.Icon {
                    source: root.wired && root.wired.connected ? "network-wired-activated" : "network-wired-disconnected"
                    Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                    Layout.preferredHeight: Layout.preferredWidth
                }
                ColumnLayout {
                    spacing: 0
                    Layout.fillWidth: true
                    PlasmaComponents3.Label { text: "Wired"; font.bold: true }
                    PlasmaComponents3.Label {
                        text: root.wired && root.wired.connected ? "Connected" + (root.wired.ip ? ", " + root.wired.ip : "") : "Cable not connected"
                        opacity: 0.7
                    }
                }
            }

            // Last result or what is going on
            PlasmaComponents3.Label {
                Layout.fillWidth: true
                Layout.leftMargin: Kirigami.Units.smallSpacing
                Layout.rightMargin: Kirigami.Units.smallSpacing
                visible: text !== ""
                wrapMode: Text.Wrap
                text: root.busy ? root.net.busy : (root.net.message || "")
                color: root.net.error && !root.busy ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
            }

            Kirigami.Separator { Layout.fillWidth: true; visible: !!root.net.wifiPresent }

            PlasmaComponents3.ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: root.wifiOn

                contentItem: ListView {
                    id: list
                    model: root.wifiOn ? (root.net.networks || []) : []
                    spacing: Kirigami.Units.smallSpacing
                    clip: true

                    delegate: PlasmaComponents3.ItemDelegate {
                        id: row
                        required property var modelData
                        width: ListView.view.width
                        readonly property bool asking: root.askPasswordFor === modelData.ssid
                        hoverEnabled: true
                        onClicked: {
                            if (modelData.connected) return
                            if (modelData.secure && !modelData.saved) root.askPasswordFor = asking ? "" : modelData.ssid
                            else root.send({ net: "connect", ssid: modelData.ssid })
                        }

                        contentItem: ColumnLayout {
                            RowLayout {
                                Layout.fillWidth: true
                                Kirigami.Icon {
                                    source: root.signalIcon(row.modelData.strength)
                                    Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                                    Layout.preferredHeight: Layout.preferredWidth
                                }
                                ColumnLayout {
                                    spacing: 0
                                    Layout.fillWidth: true
                                    PlasmaComponents3.Label {
                                        text: row.modelData.ssid
                                        font.bold: row.modelData.connected
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    PlasmaComponents3.Label {
                                        opacity: 0.7
                                        text: row.modelData.connected ? "Connected" + (row.modelData.ip ? ", " + row.modelData.ip : "")
                                            : row.modelData.saved ? "Saved in Batocera's network settings"
                                            : row.modelData.secure ? "Secured" : "Open"
                                    }
                                }
                                Kirigami.Icon {
                                    visible: row.modelData.secure
                                    source: "object-locked"
                                    Layout.preferredWidth: Kirigami.Units.iconSizes.small
                                    Layout.preferredHeight: Layout.preferredWidth
                                }
                                PlasmaComponents3.Button {
                                    text: row.modelData.connected ? "Disconnect" : "Connect"
                                    enabled: !root.busy
                                    onClicked: {
                                        if (row.modelData.connected) root.send({ net: "disconnect", ssid: row.modelData.ssid })
                                        else row.clicked()
                                    }
                                }
                            }
                            RowLayout {
                                visible: row.asking
                                Layout.fillWidth: true
                                PlasmaExtras.PasswordField {
                                    id: password
                                    Layout.fillWidth: true
                                    placeholderText: "Password"
                                    onVisibleChanged: if (visible) { text = ""; forceActiveFocus() }
                                    onAccepted: go.clicked()
                                }
                                PlasmaComponents3.Button {
                                    id: go
                                    text: "Connect"
                                    enabled: password.text.length >= 5 && !root.busy
                                    onClicked: {
                                        root.send({ net: "connect", ssid: row.modelData.ssid, key: password.text })
                                        root.askPasswordFor = ""
                                    }
                                }
                            }
                        }
                    }
                }
            }

            PlasmaExtras.PlaceholderMessage {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !!root.net.wifiPresent && !root.wifiOn
                iconName: "network-wireless-disconnected"
                text: "Wi-Fi is off"
                explanation: "Turn it on above, as in EmulationStation > Network Settings."
            }

            PlasmaComponents3.Label {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.smallSpacing
                wrapMode: Text.Wrap
                font: Kirigami.Theme.smallFont
                opacity: 0.6
                text: "Uses Batocera's network settings: a network connected here is saved there too."
            }
        }
    }
}
