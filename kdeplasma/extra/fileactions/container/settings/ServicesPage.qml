// Services: Batocera's services (batocera-services), the same as
// EmulationStation > System Settings > Services. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "Services"
    property var backend
    property var services: []
    property string message: ""
    property bool error: false
    property string working: ""

    function load() { page.backend.ask("services.state", {}, r => { if (r.ok) page.services = r.services; else { page.error = true; page.message = r.message } }) }
    function set(name, action) {
        page.working = name
        page.backend.ask("services.set", { name: name, action: action }, r => {
            page.working = ""
            page.error = !r.ok
            page.message = r.message || ""
            if (r.ok) page.services = r.services
        })
    }
    Component.onCompleted: load()

    ColumnLayout {
        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: !!page.message
            type: page.error ? Kirigami.MessageType.Error : Kirigami.MessageType.Positive
            text: page.message
        }
        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "An enabled service starts with Batocera. Switching one on or off here starts or stops it now too, as EmulationStation does."
        }
        Repeater {
            model: page.services
            delegate: Kirigami.AbstractCard {
                id: card
                required property var modelData
                Layout.fillWidth: true
                contentItem: RowLayout {
                    QQC2.Switch {
                        checked: card.modelData.enabled
                        enabled: page.working === "" && !(card.modelData.protected && card.modelData.enabled)
                        onToggled: page.set(card.modelData.name, checked ? "enable" : "disable")
                    }
                    ColumnLayout {
                        spacing: 0
                        Layout.fillWidth: true
                        QQC2.Label { text: card.modelData.name; elide: Text.ElideRight; Layout.fillWidth: true }
                        QQC2.Label {
                            opacity: 0.7
                            text: (card.modelData.enabled ? "Enabled" : "Disabled")
                                  + (card.modelData.user ? " · add-on" : " · Batocera")
                                  + (card.modelData.protected ? " · runs these settings pages" : "")
                        }
                    }
                    QQC2.BusyIndicator { visible: page.working === card.modelData.name; running: visible; Layout.preferredHeight: Kirigami.Units.iconSizes.medium }
                    QQC2.Button {
                        text: "Restart"
                        icon.name: "view-refresh"
                        visible: card.modelData.enabled
                        enabled: page.working === ""
                        onClicked: page.set(card.modelData.name, "restart")
                    }
                }
            }
        }
    }
}
