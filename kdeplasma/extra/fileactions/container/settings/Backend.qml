// Talks to Batocera's side (fileactions.py, running while Plasma runs) for the Batocera
// Settings app. Written by kdeplasma-fileactions; changes here are replaced.
import QtQuick
import org.kde.plasma.plasma5support as P5Support

QtObject {
    id: backend

    property int counter: 0
    property var callbacks: ({})

    // base64 of URI-encoded JSON: only [A-Za-z0-9+/=] reach the shell
    function encode(obj) { return Qt.btoa(encodeURIComponent(JSON.stringify(obj))) }

    function run(cmd, cb) {
        counter += 1
        var src = cmd + " # " + counter + "-" + Date.now()
        callbacks[src] = cb
        exec.connectSource(src)
    }

    // ask("audio.state", {}, reply => ...)
    function ask(op, args, cb) {
        var req = Object.assign({ ask: op }, args || {})
        run("/usr/local/bin/batocera-ask " + encode(req), function (stdout) {
            var reply
            try { reply = JSON.parse(stdout) } catch (e) { reply = { ok: false, message: "No answer from Batocera." } }
            if (cb) cb(reply)
        })
    }

    // The network: its state is kept up to date by Batocera's side
    function network(cb) {
        run("cat /var/lib/batocera-file-actions/network.json", function (stdout) {
            try { cb(JSON.parse(stdout)) } catch (e) {}
        })
    }
    function networkRequest(req) { run("/usr/local/bin/batocera-network " + encode(req), null) }

    property P5Support.DataSource exec: P5Support.DataSource {
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            var cb = backend.callbacks[source]
            delete backend.callbacks[source]
            disconnectSource(source)
            if (cb) cb(data["stdout"])
        }
    }
}
