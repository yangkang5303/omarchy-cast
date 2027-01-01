import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Popup for the Audio Cast bar widget. It shells out to the `omarchy-cast`
// CLI: `list --json` to discover hosts, `connect`/`disconnect` to route audio,
// and `enable-receiver`/`disable-receiver` to toggle receiving on this host.
Panel {
  id: root
  moduleName: "yangkang5303.audio-cast"
  ipcTarget: "yangkang5303.audio-cast"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root
  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  function tr(key) { return strings.t(key) }
  property var info: ({})
  property var hosts: []
  property var allowed: []
  property bool restricted: true
  property bool stale: false
  property bool details: false
  property string failure: ""
  property bool scanned: false
  property string scanError: ""
  property string action: ""
  readonly property bool connecting: action === "connect"
  readonly property bool busy: action !== ""
  readonly property var incoming: info.peers || []
  readonly property var outgoing: info.outputs || []
  readonly property string issue: failure || scanError || (info.audio === false ? tr("audioError")
    : info.active && !info.listening ? tr("receiverError")
    : info.assigned === false && info.active ? tr("badIP") : "")
  readonly property string summary: connecting ? tr("working") : issue ? tr("error")
    : outgoing.length ? tr("out").arg(outgoing.join(", "))
    : incoming.length ? tr("in").arg(incoming.join(", "))
    : info.listening ? tr("ready") : tr("off")
  readonly property string mark: connecting ? "󰑓" : issue ? "" : outgoing.length ? "󰁝" : incoming.length ? "󰁅" : "󰄘"
  readonly property bool light: Color.background.hslLightness > 0.55
  readonly property color amber: light ? "#945500" : "#fbbf24"
  readonly property color green: light ? "#087341" : "#4ade80"
  readonly property color tint: connecting ? amber : issue ? Color.urgent
    : outgoing.length ? (light ? "#7632b0" : "#c084fc") : incoming.length ? green
    : info.listening ? (light ? "#145da8" : "#60a5fa") : barForeground
  readonly property string family: bar ? bar.fontFamily : Style.font.family
  readonly property string ip: info.address || ""
  readonly property string endpoint: ip ? ip + ":" + info.port : tr("unknown")
  readonly property var checks: [
    ["PipeWire", info.pipewire], ["PulseAudio API", info.audio],
    ["Avahi · mDNS", info.avahi], [tr("assigned"), info.assigned],
    [tr("active"), info.active, !info.active],
    [tr("listen").arg(info.port || "—"), info.listening, !info.active && !info.listening]
  ]
  function result(row) { return tr(row[2] ? "disabled" : row[1] ? "ok" : "check") }
  function report() {
    let lines = ["Audio Cast · " + info.name, endpoint, summary]
    for (const row of checks) lines.push(row[0] + " · " + result(row))
    return lines.concat([tr("policy").arg(info.port), issue]).join("\n")
  }
  function open() { refresh(); controller.show() }
  function close() { controller.hide() }
  onOpenedChanged: {
    if (!opened) { details = false; scroll.contentY = 0 }
  }
  function toggle() { if (opened) close(); else open() }
  function switchPanel(direction) {
    return bar && bar.switchPanelFrom ? bar.switchPanelFrom(barIdentity, direction) : false
  }
  function refresh() {
    if (busy) return
    failure = ""
    full.running = true
    permissions.running = true
    scan.running = true
  }
  function run(args) {
    if (busy) return
    failure = ""
    scanError = ""
    action = args[0]
    task.command = ["omarchy-cast"].concat(args)
    task.running = true
  }
  function copy(value) {
    if (!value || clipboard.running) return
    clipboard.command = ["wl-copy", "--", value]
    clipboard.running = true
  }
  function update(raw, complete) {
    try {
      const data = JSON.parse(raw)
      info = complete ? data : Object.assign({}, info, data)
    } catch (e) { failure = tr("upgrade") }
  }

  Process {
    id: full
    command: ["omarchy-cast", "diagnostics"]
    stdout: StdioCollector { waitForEnd: true; onStreamFinished: root.update(text, true) }
    onExited: code => { if (code !== 0) root.failure = root.tr("upgrade") }
  }
  Process {
    id: quick
    command: ["omarchy-cast", "diagnostics", "--quick"]
    stdout: StdioCollector { waitForEnd: true; onStreamFinished: root.update(text, false) }
  }
  Process {
    id: permissions
    command: ["omarchy-cast", "allow", "list", "--json"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        try {
          const data = JSON.parse(text)
          root.allowed = data.ips || []
          root.restricted = data.mode !== "all"
          root.stale = !!data.stale
        } catch (e) { root.failure = root.tr("upgrade") }
      }
    }
  }
  Process {
    id: scan
    command: ["omarchy-cast", "list", "--json", "--timeout", "5"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        try {
          root.hosts = JSON.parse(text).slice(0, 64)
          root.scanError = ""
        } catch (e) { root.scanError = root.tr("failed") }
      }
    }
    stderr: StdioCollector { id: scanErr; waitForEnd: true }
    onExited: code => {
      root.scanned = true
      if (code !== 0) root.scanError = scanErr.text.trim().slice(0, 240) || root.tr("failed")
    }
  }
  Process {
    id: task
    stderr: StdioCollector { id: taskErr; waitForEnd: true }
    onExited: code => {
      root.action = ""
      if (code !== 0) root.failure = taskErr.text.trim().slice(0, 300) || root.tr("failed")
      full.running = true
      permissions.running = true
      scan.running = true
    }
  }
  Process {
    id: clipboard
    onExited: code => {
      if (code === 0) copied.restart()
      else root.failure = root.tr("copyError")
    }
  }
  Timer { id: copied; interval: 1600 }
  Timer {
    interval: 3000
    repeat: true
    triggeredOnStart: true
    running: root.opened || (root.hostWidget ? root.hostWidget.setting("liveStatus", true) : true)
    onTriggered: {
      if (root.opened) full.running = true
      else if (!full.running) quick.running = true
    }
  }
  Timer {
    interval: 9000
    repeat: true
    running: root.opened && !root.busy && !root.details
    onTriggered: { scan.running = true; permissions.running = true }
  }

  component LabelText: Text {
    textFormat: Text.PlainText
    font.family: root.family
    font.pixelSize: Style.font.body
    color: root.barForeground
    elide: Text.ElideRight
  }
  component Note: LabelText {
    width: parent.width
    wrapMode: Text.Wrap
    elide: Text.ElideNone
    font.pixelSize: Style.font.bodySmall
  }
  component Action: PanelActionButton {
    foreground: root.barForeground
    fontFamily: root.family
    enabled: !root.busy
  }
  component Rule: Rectangle {
    width: parent.width
    height: 1
    color: root.barForeground
    opacity: 0.16
  }
  component SwitchRow: Item {
    required property string label
    required property bool value
    signal clicked()
    width: parent.width
    height: Math.max(toggleButton.implicitHeight, caption.implicitHeight)
    LabelText {
      id: caption
      anchors.verticalCenter: parent.verticalCenter
      width: parent.width - toggleButton.width - Style.space(8)
      text: parent.label
    }
    ToggleSwitch {
      id: toggleButton
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      foreground: root.barForeground
      checked: parent.value
      busy: root.busy
      onToggled: parent.clicked()
    }
  }
  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    focusTarget: keys
    contentWidth: panel.fittedContentWidth(Style.space(390))
    contentHeight: panel.fittedContentHeight(Math.min(column.implicitHeight, Style.space(570)))
    PanelKeyCatcher {
      id: keys
      anchors.fill: parent
      onCloseRequested: root.close()
      onTextKey: t => { if (t === "r" || t === "R") root.refresh() }
      Flickable {
        id: scroll
        anchors.fill: parent
        clip: true
        contentHeight: column.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        Column {
          id: column
          width: scroll.width
          spacing: Style.space(10)
          Item {
            width: parent.width
            height: Math.max(header.implicitHeight, actions.height)
            Column {
              id: header
              width: parent.width - actions.width - Style.space(8)
              spacing: Style.space(4)
              LabelText {
                width: parent.width
                text: root.details ? root.tr("diagnostics") : (root.info.name || "Audio Cast")
                font.pixelSize: Style.font.subtitle
                font.bold: true
              }
              LabelText {
                width: parent.width
                text: copied.running ? root.tr("copied") : root.endpoint
                font.pixelSize: Style.font.bodySmall
                opacity: 0.85
              }
            }
            Row {
              id: actions
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(5)
              Action {
                iconText: ""
                enabled: !!root.ip
                tooltipText: root.tr("copy")
                onClicked: root.copy(root.ip)
              }
              Action {
                iconText: "󰑓"
                tooltipText: root.tr(root.details ? "run" : "scan")
                onClicked: root.refresh()
              }
              Action {
                iconText: root.details ? "󰁍" : "󰓅"
                tooltipText: root.tr(root.details ? "back" : "diagnostics")
                onClicked: { root.details = !root.details; scroll.contentY = 0; full.running = true }
              }
            }
          }
          LabelText {
            width: parent.width
            text: root.mark + "  " + root.summary
            color: root.tint
          }
          Note {
            visible: root.incoming.length > 0 && root.outgoing.length > 0
            text: root.tr("in").arg(root.incoming.join(", "))
            color: root.green
          }
          Item {
            visible: !!root.issue
            width: parent.width
            height: Math.max(problem.implicitHeight, dismiss.height)
            Note {
              id: problem
              width: parent.width - dismiss.width
              text: root.issue
              color: root.amber
            }
            Action {
              id: dismiss
              visible: !!root.failure || !!root.scanError
              anchors.right: parent.right
              iconText: "󰅖"
              tooltipText: root.tr("close")
              onClicked: { root.failure = ""; root.scanError = "" }
            }
          }
          Rule {}
          Column {
            visible: root.details
            width: parent.width
            spacing: Style.space(10)
            Repeater {
              model: root.checks
              Item {
                required property var modelData
                width: column.width
                height: checkName.implicitHeight
                LabelText { id: checkName; text: parent.modelData[0] }
                LabelText {
                  anchors.right: parent.right
                  text: root.result(parent.modelData)
                  color: parent.modelData[2] ? root.barForeground : parent.modelData[1] ? root.green : root.amber
                }
              }
            }
            Rule {}
            Note { text: root.tr("policy").arg(root.info.port || "—"); color: root.amber }
            Repeater {
              model: [root.tr("report"), root.tr("rules")]
              Item {
                required property string modelData
                required property int index
                width: column.width
                height: Math.max(copyAction.height, copyLabel.implicitHeight)
                Note {
                  id: copyLabel
                  anchors.verticalCenter: parent.verticalCenter
                  width: parent.width - copyAction.width
                  text: parent.index && !(root.info.rules || []).length ? root.tr("noRules") : parent.modelData
                }
                Action {
                  id: copyAction
                  anchors.right: parent.right
                  enabled: !parent.index || (root.info.rules || []).length > 0
                  iconText: ""
                  tooltipText: parent.modelData
                  onClicked: root.copy(parent.index ? root.info.rules.join("\n") : root.report())
                }
              }
            }
          }
          Column {
            visible: !root.details
            width: parent.width
            spacing: Style.space(10)
            SwitchRow {
              label: root.tr("receive")
              value: !!root.info.active
              onClicked: root.run([value ? "disable-receiver" : "enable-receiver"])
            }
            SwitchRow {
              label: root.tr("restrict")
              value: root.restricted
              onClicked: root.run(["allow", "mode", value ? "all" : "specific"])
            }
            Note {
              visible: !root.restricted || !root.allowed.length || root.stale
              text: root.tr(root.stale ? "stale" : root.restricted ? "empty" : "unsafe")
              color: root.amber
            }
            Rule {}
            LabelText {
              width: parent.width
              font.bold: true
              text: root.tr("devices") + (scan.running ? "  ·  " + root.tr("scanning") : "")
            }
            Note {
              visible: !root.hosts.length && !root.scanError && (!scan.running || root.scanned)
              text: root.tr("none")
              opacity: 0.8
            }
            Repeater {
              model: root.hosts
              Item {
                required property var modelData
                readonly property bool trusted: root.allowed.indexOf(modelData.address) !== -1
                width: column.width
                height: Math.max(hostLabel.implicitHeight, buttons.height)
                Column {
                  id: hostLabel
                  width: parent.width - buttons.width - Style.space(8)
                  LabelText { width: parent.width; text: modelData.name }
                  LabelText {
                    width: parent.width
                    text: modelData.address + ":" + modelData.port
                    font.pixelSize: Style.font.bodySmall
                    opacity: 0.75
                  }
                }
                Row {
                  id: buttons
                  anchors.right: parent.right
                  anchors.verticalCenter: parent.verticalCenter
                  spacing: Style.space(8)
                  Action {
                    iconText: trusted ? "" : ""
                    tooltipText: root.tr(trusted ? "remove" : "trust")
                    foreground: trusted ? root.green : root.barForeground
                    onClicked: root.run(["allow", trusted ? "remove" : "add", modelData.address])
                  }
                  Action {
                    iconText: modelData.connected ? "󰅖" : "󰅂"
                    tooltipText: root.tr(modelData.connected ? "disconnect" : "connect")
                    foreground: modelData.connected ? Color.urgent : root.barForeground
                    onClicked: root.run([modelData.connected ? "disconnect" : "connect", "--", modelData.name])
                  }
                }
              }
            }
            Row {
              visible: root.outgoing.length > 0
              spacing: Style.space(8)
              Action {
                iconText: "󰅖"
                tooltipText: root.tr("disconnectAll")
                onClicked: root.run(["disconnect", "--all"])
              }
              LabelText { anchors.verticalCenter: parent.verticalCenter; text: root.tr("disconnectAll") }
            }
          }
        }
      }
    }
  }
}
