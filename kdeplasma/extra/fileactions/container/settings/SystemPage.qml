// System: Batocera's host name, time zone and keyboard layout, the same as
// in EmulationStation's System Settings. Written by kdeplasma-fileactions.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ScrollablePage {
    id: page
    title: "System"
    property var backend
    property var st: ({ timezones: [], layouts: [] })
    property var variants: [{ id: "", name: "Default" }]
    property string message: ""
    property bool error: false
    property bool loading: true

    function apply(r) {
        page.error = !r.ok
        page.message = r.message || ""
        if (r.ok) {
            page.st = r
            loadVariants(r.layout)
        }
    }
    function loadVariants(layout) {
        page.backend.ask("system.variants", { layout: layout }, r => { if (r.ok) page.variants = r.variants })
    }
    function set(args) { page.backend.ask("system.set", args, apply) }
    Component.onCompleted: page.backend.ask("system.state", {}, r => { page.loading = false; page.apply(r); page.message = r.ok ? "" : r.message })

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
            RowLayout {
                Kirigami.FormData.label: "Host name:"
                QQC2.TextField {
                    id: host
                    text: page.st.hostname || ""
                    validator: RegularExpressionValidator { regularExpression: /[A-Za-z0-9][A-Za-z0-9-]{0,62}/ }
                    onAccepted: page.set({ hostname: text })
                }
                QQC2.Button {
                    text: "Apply"
                    enabled: host.text !== page.st.hostname && host.acceptableInput
                    onClicked: page.set({ hostname: host.text })
                }
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Time zone:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 16
                model: page.st.timezones
                currentIndex: (page.st.timezones || []).indexOf(page.st.timezone)
                onActivated: page.set({ timezone: currentText })
            }
            QQC2.ComboBox {
                id: layoutBox
                Kirigami.FormData.label: "Keyboard layout:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 16
                model: page.st.layouts
                textRole: "name"; valueRole: "id"
                currentIndex: indexOfValue(page.st.layout)
                onActivated: page.set({ layout: currentValue, variant: "" })
            }
            QQC2.ComboBox {
                Kirigami.FormData.label: "Variant:"
                Layout.minimumWidth: Kirigami.Units.gridUnit * 16
                model: page.variants
                textRole: "name"; valueRole: "id"
                currentIndex: Math.max(0, indexOfValue(page.st.variant || ""))
                onActivated: page.set({ layout: page.st.layout, variant: currentValue })
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            opacity: 0.7
            text: "These are Batocera's own settings, the same as in EmulationStation. The host name is used from the next restart."
        }
    }
}
