// Display: Plasma's scale (applied now, see kdeplasma-apps.py), then
// EmulationStation's screen settings (es.resolution, global.videooutput,
// display.rotate, display.vrr), the same as EmulationStation > System
// Settings > Hardware. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "Display"
    property var backend
    property var st: ({ modes: [], outputs: [], scales: [] })
    property string message: ""
    property bool error: false
    property bool loading: true

    function set(args) {
        page.backend.ask("display.set", args, r => {
            page.error = !r.ok
            page.message = r.message || ""
            if (r.ok) page.st = r
        })
    }
    Component.onCompleted: page.backend.ask("display.state", {}, r => { page.loading = false; if (r.ok) page.st = r; else { page.error = true; page.message = r.message } })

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
            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: "Plasma"
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Scale:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 14
                model: (page.st.scales || []).map(v => ({ id: v, name: Math.round(parseFloat(v) * 100) + "%" }))
                textRole: "name"; valueRole: "id"
                currentIndex: Math.max(0, indexOfValue(page.st.scale))
                onActivated: page.set({ scale: currentValue })
            }
            QQC2.Label {
                Layout.maximumWidth: Kirigami.Units.gridUnit * 20
                wrapMode: Text.Wrap
                opacity: 0.7
                text: "How big Plasma looks. It changes now and is kept for next time. (System Settings' own scale has no effect here.)"
            }
            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: "EmulationStation"
            }
            QQC2.Label {
                Kirigami.FormData.label: "Now:"
                text: page.st.current || "unknown"
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Screen:"
                visible: (page.st.outputs || []).length > 1
                Layout.minimumWidth: Kirigami.Units.gridUnit * 14
                model: page.st.outputs
                currentIndex: Math.max(0, (page.st.outputs || []).indexOf(page.st.output))
                onActivated: page.set({ output: currentText })
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Resolution:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 14
                model: page.st.modes
                textRole: "name"; valueRole: "id"
                currentIndex: Math.max(0, indexOfValue(page.st.mode))
                onActivated: page.set({ mode: currentValue })
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Rotation:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 14
                model: [{ id: "0", name: "Normal" }, { id: "1", name: "90° (right)" },
                        { id: "2", name: "180° (upside down)" }, { id: "3", name: "270° (left)" }]
                textRole: "name"; valueRole: "id"
                currentIndex: Math.max(0, indexOfValue(page.st.rotate))
                onActivated: page.set({ rotate: currentValue })
            }
            QQC2.Switch {
                Kirigami.FormData.label: "Variable refresh rate:"
                checked: !!page.st.vrr
                onToggled: page.set({ vrr: checked })
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "EmulationStation's screen settings are saved now and used from its next start; Plasma keeps the screen as it is meanwhile."
        }
    }
}
