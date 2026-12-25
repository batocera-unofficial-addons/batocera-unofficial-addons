// Bluetooth: Batocera's Bluetooth (batocera-bluetooth and its pairing agent),
// the same as EmulationStation's Bluetooth menu. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "Bluetooth"
    property var backend
    property var bt: ({ paired: [], found: [] })
    property string error: ""
    readonly property bool busy: !!bt.busy

    function typeIcon(t) {
        if (t === "joystick" || t === "gamepad") return "input-gaming"
        if (t === "audio" || t === "headset" || t === "headphones") return "audio-headphones"
        if (t === "keyboard") return "input-keyboard"
        if (t === "mouse") return "input-mouse"
        return "preferences-system-bluetooth"
    }
    function act(args) {
        page.backend.ask("bt.set", args, r => {
            page.error = r.ok ? "" : r.message
            if (r.ok) page.bt = r
        })
    }
    function refresh() { page.backend.ask("bt.state", {}, r => { if (r.ok) page.bt = r }) }

    actions: [
        Kirigami.Action {
            icon.name: page.bt.scanning ? "media-playback-stop" : "edit-find"
            text: page.bt.scanning ? "Stop searching" : "Search for devices"
            enabled: !!page.bt.enabled && !page.busy
            onTriggered: page.act({ action: "scan", on: !page.bt.scanning })
        },
        Kirigami.Action {
            icon.name: "input-gaming"
            text: "Pair a controller"
            tooltip: "Pairs the first controller found in pairing mode, as EmulationStation's \"Pair Bluetooth devices automatically\""
            enabled: !!page.bt.enabled && !page.busy
            onTriggered: page.act({ action: "pair", addr: "input" })
        }
    ]

    Timer {
        interval: page.busy || page.bt.scanning ? 1500 : 3000
        running: true; repeat: true; triggeredOnStart: true
        onTriggered: page.refresh()
    }
    // keep a search going while the page is open (it stops by itself otherwise)
    Timer {
        interval: 60000; running: !!page.bt.scanning; repeat: true
        onTriggered: page.act({ action: "scan", on: true })
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing

        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: page.busy || !!page.bt.message || !!page.error
            type: page.busy ? Kirigami.MessageType.Information
                : (page.error || page.bt.error) ? Kirigami.MessageType.Error : Kirigami.MessageType.Positive
            text: page.busy ? page.bt.busy : (page.error || page.bt.message || "")
        }

        Kirigami.FormLayout {
            Layout.fillWidth: true
            QQC2.Switch {
                Kirigami.FormData.label: "Bluetooth:"
                text: checked ? "On" : "Off"
                checked: !!page.bt.enabled
                enabled: !page.busy && (!!page.bt.adapter || !!page.bt.enabled)
                onToggled: page.act({ action: "enable", on: checked })
            }
            QQC2.Label {
                visible: page.bt.adapter === false && !!page.bt.enabled
                text: "No Bluetooth adapter is answering."
            }
        }

        Kirigami.Heading { level: 3; text: "Paired devices"; visible: !!page.bt.enabled }
        QQC2.Label {
            visible: !!page.bt.enabled && (page.bt.paired || []).length === 0
            opacity: 0.7
            text: "No paired devices yet."
        }
        Repeater {
            model: page.bt.enabled ? (page.bt.paired || []) : []
            delegate: Kirigami.AbstractCard {
                id: card
                required property var modelData
                Layout.fillWidth: true
                contentItem: RowLayout {
                    Kirigami.Icon {
                        source: page.typeIcon(card.modelData.type)
                        Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                        Layout.preferredHeight: Layout.preferredWidth
                    }
                    ColumnLayout {
                        spacing: 0
                        Layout.fillWidth: true
                        QQC2.Label { text: card.modelData.name; font.bold: card.modelData.connected; elide: Text.ElideRight; Layout.fillWidth: true }
                        QQC2.Label { opacity: 0.7; text: (card.modelData.connected ? "Connected" : "Not connected") + " · " + card.modelData.addr }
                    }
                    QQC2.Button {
                        text: card.modelData.connected ? "Disconnect" : "Connect"
                        enabled: !page.busy
                        onClicked: page.act({ action: card.modelData.connected ? "disconnect" : "connect", addr: card.modelData.addr })
                    }
                    QQC2.Button {
                        icon.name: "edit-delete"
                        text: "Forget"
                        display: QQC2.AbstractButton.IconOnly
                        enabled: !page.busy
                        QQC2.ToolTip.text: "Forget this device"
                        QQC2.ToolTip.visible: hovered
                        onClicked: page.act({ action: "remove", addr: card.modelData.addr })
                    }
                }
            }
        }

        Kirigami.Heading { level: 3; text: "Devices nearby"; visible: !!page.bt.scanning }
        RowLayout {
            visible: !!page.bt.scanning && (page.bt.found || []).length === 0
            QQC2.BusyIndicator { running: visible }
            QQC2.Label { text: "Searching… put the device in pairing mode."; opacity: 0.7 }
        }
        Repeater {
            model: page.bt.scanning ? (page.bt.found || []) : []
            delegate: Kirigami.AbstractCard {
                id: fcard
                required property var modelData
                Layout.fillWidth: true
                contentItem: RowLayout {
                    Kirigami.Icon {
                        source: page.typeIcon(fcard.modelData.type)
                        Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                        Layout.preferredHeight: Layout.preferredWidth
                    }
                    ColumnLayout {
                        spacing: 0
                        Layout.fillWidth: true
                        QQC2.Label { text: fcard.modelData.name; elide: Text.ElideRight; Layout.fillWidth: true }
                        QQC2.Label { opacity: 0.7; text: fcard.modelData.addr }
                    }
                    QQC2.Button {
                        text: "Pair"
                        enabled: !page.busy
                        onClicked: page.act({ action: "pair", addr: fcard.modelData.addr })
                    }
                }
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "These are Batocera's Bluetooth settings: devices paired here work in EmulationStation and games too."
        }
    }
}
