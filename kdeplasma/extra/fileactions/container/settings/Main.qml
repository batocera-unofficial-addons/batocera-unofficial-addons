// Batocera Settings: Batocera's own settings (the ones EmulationStation's
// menus change) in KDE Plasma. Each page also has an entry in System
// Settings > Batocera. Written by kdeplasma-fileactions; changes here are replaced.
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: app
    title: "Batocera Settings"
    width: Kirigami.Units.gridUnit * 50
    height: Kirigami.Units.gridUnit * 36
    minimumWidth: Kirigami.Units.gridUnit * 30
    minimumHeight: Kirigami.Units.gridUnit * 24
    visible: false  // shown once named (Component.onCompleted)

    Backend { id: backend }

    readonly property var pages: [
        { id: "network", name: "Network", icon: "preferences-system-network", file: "NetworkPage.qml" },
        { id: "bluetooth", name: "Bluetooth", icon: "preferences-system-bluetooth", file: "BluetoothPage.qml" },
        { id: "audio", name: "Audio", icon: "audio-card", file: "AudioPage.qml" },
        { id: "display", name: "Display", icon: "video-display", file: "DisplayPage.qml" },
        { id: "services", name: "Services", icon: "preferences-system-services", file: "ServicesPage.qml" },
        { id: "system", name: "System", icon: "preferences-system", file: "SystemPage.qml" }
    ]
    property string current: ""

    function show(id) {
        var p = pages.find(x => x.id === id) || pages[0]
        current = p.id
        pageStack.clear()
        pageStack.push(Qt.resolvedUrl(p.file), { backend: backend })
    }

    globalDrawer: Kirigami.GlobalDrawer {
        modal: false
        collapsible: false
        showHeaderWhenCollapsed: true
        width: Kirigami.Units.gridUnit * 12
        header: Kirigami.AbstractApplicationHeader {
            contentItem: Kirigami.Heading {
                text: "Batocera"
                level: 2
                leftPadding: Kirigami.Units.largeSpacing
            }
        }
        actions: app.pages.map(p => actionComponent.createObject(app, { pageId: p.id, text: p.name, iconName: p.icon }))
    }

    Component {
        id: actionComponent
        Kirigami.Action {
            property string pageId
            property string iconName
            icon.name: iconName
            checkable: true
            checked: app.current === pageId
            onTriggered: app.show(pageId)
        }
    }

    Component.onCompleted: {
        Qt.application.name = "batocera-settings"
        Qt.application.displayName = "Batocera Settings"
        visible = true
        var args = Qt.application.arguments
        show(args.length > 0 ? args[args.length - 1] : "network")
    }
}
