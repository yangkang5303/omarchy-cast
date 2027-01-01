import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Bar icon for Audio Cast. The label opens a popup that lists other hosts
// advertising audio receivers on the LAN and lets you route this host's audio
// to one of them, or toggle receiving here. The actual work is done by the
// `omarchy-cast` CLI (see the project README); this widget is a front end.
BarWidget {
  id: root
  moduleName: "yangkang5303.audio-cast"

  // Shape contract for shell.summon/hide/toggle routing: Bar.findPanelWidget
  // requires open/close/opened on the bar-widget root.
  readonly property bool opened: panelLoader.item ? panelLoader.item.opened === true : false
  readonly property bool popoutSwitchClosing: panelLoader.item ? panelLoader.item.popoutSwitchClosing === true : false

  function open() {
    if (panelLoader.item) panelLoader.item.open()
  }

  function close() {
    if (panelLoader.item) panelLoader.item.close()
  }

  function toggle() {
    if (panelLoader.item) panelLoader.item.toggle()
  }

  function closeForPopoutSwitch() {
    if (panelLoader.item) panelLoader.item.closeForPopoutSwitch()
  }

  function injectPanel() {
    var target = panelLoader.item
    if (!target) return
    if ("bar" in target) target.bar = root.bar
    if ("settings" in target) target.settings = root.settings
    if ("anchorItem" in target) target.anchorItem = button
    if ("hostWidget" in target) target.hostWidget = root
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  onBarChanged: injectPanel()
  onSettingsChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  IpcHandler {
    target: "yangkang5303.audio-cast"

    function open(): void { root.open() }
    function close(): void { root.close() }
    function diagnostics(): void {
      if (panelLoader.item) {
        panelLoader.item.details = true
        root.open()
      }
    }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.toggle() }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    readonly property var view: panelLoader.item
    text: view ? view.mark : "󰄘"
    foreground: view ? view.tint : Color.foreground
    tooltipText: view ? "Audio Cast · " + view.summary.replace(/[<>]/g, "").slice(0, 120) : "Audio Cast"
    SequentialAnimation on opacity {
      running: !!button.view && button.view.connecting && Style.duration(200) > 0
      loops: Animation.Infinite
      NumberAnimation { to: 0.55; duration: Style.duration(240); easing.type: Easing.OutCubic }
      NumberAnimation { to: 1; duration: Style.duration(240); easing.type: Easing.OutCubic }
      onStopped: button.opacity = 1
    }
    onPressed: function(buttonCode) {
      if (buttonCode === Qt.RightButton) {
        if (root.bar) root.bar.run("omarchy-cast gui")
      } else {
        root.toggle()
      }
    }
  }
}
