// Audio: Batocera's output device, profile and volume (batocera-audio), the
// same as EmulationStation > Sound Settings. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "Audio"
    property var backend
    property var st: ({ devices: [], profiles: [] })
    property string message: ""
    property bool error: false
    property bool loading: true

    function set(args) {
        page.backend.ask("audio.set", args, r => {
            page.error = !r.ok
            page.message = r.ok ? "" : r.message
            if (r.ok) page.st = r
        })
    }
    Component.onCompleted: page.backend.ask("audio.state", {}, r => { page.loading = false; if (r.ok) page.st = r; else { page.error = true; page.message = r.message } })

    ColumnLayout {
        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: !!page.message
            type: page.error ? Kirigami.MessageType.Error : Kirigami.MessageType.Positive
            text: page.message
        }
        QQC2.BusyIndicator { visible: page.loading; running: visible; Layout.alignment: Qt.AlignHCenter }

        Kirigami.FormLayout {
            Layout.fillWidth: true
            visible: !page.loading
            QQC2.ComboBox {
                Kirigami.FormData.label: "Output device:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 18
                model: page.st.devices
                textRole: "name"; valueRole: "id"
                currentIndex: indexOfValue(page.st.device)
                onActivated: page.set({ device: currentValue })
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Profile:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 18
                model: page.st.profiles
                textRole: "name"; valueRole: "id"
                currentIndex: indexOfValue(page.st.profile)
                onActivated: page.set({ profile: currentValue })
            }
            RowLayout {
                Kirigami.FormData.label: "Volume:"
                QQC2.Slider {
                    id: vol
                    from: 0; to: 100; stepSize: 1
                    value: page.st.volume || 0
                    Layout.minimumWidth: Kirigami.Units.gridUnit * 14
                    onMoved: volTimer.restart()
                }
                QQC2.Label { text: Math.round(vol.value) + "%"; Layout.minimumWidth: Kirigami.Units.gridUnit * 2 }
                Timer { id: volTimer; interval: 250; onTriggered: page.set({ volume: Math.round(vol.value) }) }
            }
            QQC2.CheckBox {
                Kirigami.FormData.label: "Mute:"
                checked: !!page.st.mute
                onToggled: page.set({ mute: checked })
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "These are Batocera's sound settings, the same as in EmulationStation: they apply to Plasma, EmulationStation and games."
        }
    }
}
