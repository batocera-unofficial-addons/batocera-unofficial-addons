// Opens Plasma's folder picker; prints "PICKED:<folder>" on stderr when one is chosen.
// The dialog is the root object on purpose: inside a hidden Window it closes at once.
import QtQuick
import QtQuick.Dialogs

FolderDialog {
    id: dialog
    title: "Create hard link in which folder?"
    currentFolder: {
        const args = Qt.application.arguments
        const start = args.length > 0 ? args[args.length - 1] : ""
        return start.startsWith("/") ? "file://" + encodeURI(start) : ""
    }
    onAccepted: {
        const url = selectedFolder.toString()
        console.warn("PICKED:" + decodeURIComponent(url.replace(/^file:\/\//, "")))
        Qt.quit()
    }
    onRejected: Qt.quit()
    Component.onCompleted: open()
}
