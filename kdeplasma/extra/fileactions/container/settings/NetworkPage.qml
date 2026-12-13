// Network: Batocera's wired and Wi-Fi (ConnMan, batocera-wifi), the same as
// EmulationStation > Network Settings. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "Network"
    property var backend
    property var net: ({ networks: [] })
    property string askPasswordFor: ""
    readonly property bool busy: !!net.busy

    function signalIcon(s) {
        if (s >= 80) return "network-wireless-signal-excellent"
        if (s >= 60) return "network-wireless-signal-good"
        if (s >= 40) return "network-wireless-signal-ok"
        if (s >= 20) return "network-wireless-signal-weak"
        return "network-wireless-signal-none"
    }

    actions: [
        Kirigami.Action {
            icon.name: "view-refresh"
            text: "Look for networks"
            enabled: !!page.net.wifiEnabled && !page.busy
            onTriggered: page.backend.networkRequest({ net: "scan" })
        }
    ]

    Timer {
        interval: page.busy ? 1000 : 2500
        running: true; repeat: true; triggeredOnStart: true
        onTriggered: page.backend.network(n => page.net = n)
    }
    Component.onCompleted: page.backend.networkRequest({ net: "scan" })

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing

        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: page.busy || !!page.net.message
            type: page.busy ? Kirigami.MessageType.Information
                : page.net.error ? Kirigami.MessageType.Error : Kirigami.MessageType.Positive
            text: page.busy ? page.net.busy : (page.net.message || "")
        }

        Kirigami.FormLayout {
            Layout.fillWidth: true
            QQC2.Label {
                Kirigami.FormData.label: "Wired:"
                visible: !!page.net.wired
                text: page.net.wired && page.net.wired.connected
                      ? "Connected" + (page.net.wired.ip ? ", " + page.net.wired.ip : "") : "Cable not connected"
            }
            QQC2.Switch {
                Kirigami.FormData.label: "Wi-Fi:"
                visible: !!page.net.wifiPresent
                text: checked ? "On" : "Off"
                checked: !!page.net.wifiEnabled
                enabled: !page.busy
                onToggled: page.backend.networkRequest({ net: "wifi", on: checked })
            }
            QQC2.Label {
                Kirigami.FormData.label: "Connected to:"
                visible: !!page.net.wifi
                text: page.net.wifi ? page.net.wifi.ssid + (page.net.wifi.ip ? ", " + page.net.wifi.ip : "") : ""
            }
            QQC2.Label {
                visible: !page.net.wifiPresent && page.net.updated !== undefined
                text: "This Batocera has no Wi-Fi adapter."
            }
        }

        Kirigami.Heading {
            level: 3
            text: "Wi-Fi networks"
            visible: !!page.net.wifiEnabled
        }

        Repeater {
            model: page.net.wifiEnabled ? (page.net.networks || []) : []
            delegate: Kirigami.AbstractCard {
                id: card
                required property var modelData
                Layout.fillWidth: true
                readonly property bool asking: page.askPasswordFor === modelData.ssid
                contentItem: ColumnLayout {
                    RowLayout {
                        Kirigami.Icon {
                            source: page.signalIcon(card.modelData.strength)
                            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                            Layout.preferredHeight: Layout.preferredWidth
                        }
                        ColumnLayout {
                            spacing: 0
                            Layout.fillWidth: true
                            QQC2.Label { text: card.modelData.ssid; font.bold: card.modelData.connected; elide: Text.ElideRight; Layout.fillWidth: true }
                            QQC2.Label {
                                opacity: 0.7
                                text: card.modelData.connected ? "Connected" + (card.modelData.ip ? ", " + card.modelData.ip : "")
                                    : card.modelData.saved ? "Saved" : card.modelData.secure ? "Secured" : "Open"
                            }
                        }
                        Kirigami.Icon {
                            visible: card.modelData.secure
                            source: "object-locked"
                            Layout.preferredWidth: Kirigami.Units.iconSizes.small
                            Layout.preferredHeight: Layout.preferredWidth
                        }
                        QQC2.Button {
                            text: card.modelData.connected ? "Disconnect" : "Connect"
                            enabled: !page.busy
                            onClicked: {
                                if (card.modelData.connected)
                                    page.backend.networkRequest({ net: "disconnect", ssid: card.modelData.ssid })
                                else if (card.modelData.secure && !card.modelData.saved)
                                    page.askPasswordFor = card.asking ? "" : card.modelData.ssid
                                else
                                    page.backend.networkRequest({ net: "connect", ssid: card.modelData.ssid })
                            }
                        }
                    }
                    RowLayout {
                        visible: card.asking
                        Kirigami.PasswordField {
                            id: password
                            Layout.fillWidth: true
                            placeholderText: "Password"
                            onVisibleChanged: if (visible) { text = ""; forceActiveFocus() }
                            onAccepted: go.clicked()
                        }
                        QQC2.Button {
                            id: go
                            text: "Connect"
                            enabled: password.text.length >= 5 && !page.busy
                            onClicked: {
                                page.backend.networkRequest({ net: "connect", ssid: card.modelData.ssid, key: password.text })
                                page.askPasswordFor = ""
                            }
                        }
                    }
                }
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "These are Batocera's network settings: a network connected here is saved as Batocera's Wi-Fi network, as in EmulationStation > Network Settings."
        }
    }
}
