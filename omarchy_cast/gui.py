import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import APP_ID, APP_NAME, config, diagnostics, discovery, language, pulse, service, state


def run_async(func, callback):
    def worker():
        try:
            value = func()
        except Exception as error:
            GLib.idle_add(callback, None, error)
        else:
            GLib.idle_add(callback, value, None)

    threading.Thread(target=worker, daemon=True).start()


def box(*children, vertical=False, gap=10, style=None):
    widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                     spacing=gap)
    if style:
        widget.add_css_class(style)
    for child in children:
        widget.append(child)
    return widget


def label(text="", style=None, expand=False, wrap=False):
    widget = Gtk.Label(label=text, xalign=0, hexpand=expand, wrap=wrap)
    if style:
        widget.add_css_class(style)
    if not wrap and expand:
        widget.set_ellipsize(Pango.EllipsizeMode.END)
    return widget


def button(title, callback, icon=None, style=None):
    widget = Gtk.Button(valign=Gtk.Align.CENTER)
    if icon:
        widget.set_icon_name(icon)
        widget.set_tooltip_text(title)
    else:
        widget.set_label(title)
    if style:
        widget.add_css_class(style)
    widget.connect("clicked", lambda *_: callback())
    return widget


CSS = b"""
.cast-page { padding: 20px; }
.cast-card { background: alpha(currentColor, 0.045); border-radius: 14px;
             border: 1px solid alpha(currentColor, 0.11); padding: 14px; }
.cast-hero { background: alpha(#548bea, 0.12); border-radius: 16px; padding: 16px; }
.cast-title { font-size: 1.25em; font-weight: bold; }
.cast-muted { opacity: 0.78; font-size: 0.94em; }
.cast-symbol { color: #528fe6; }
.cast-note { padding: 8px 20px 14px; }

"""


class CastWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(520, 580)
        self.cfg = config.load()
        self.hosts = []
        self.info = {}
        self.scanning = self.busy = self.polling = self.syncing = False
        self.closed = False
        self.header = Gtk.HeaderBar()
        self.set_titlebar(self.header)
        self.connect("map", lambda *_: GLib.idle_add(self.fit_content))
        self.build()
        self.timer = GLib.timeout_add_seconds(3, self.poll)
        self.connect("close-request", self.on_close)
        self.poll()
        self.scan()

    def on_close(self, *_):
        self.closed = True
        GLib.source_remove(self.timer)
        return False

    def fit_content(self, *_):
        inset = max(0, (self.get_width() - 700) // 2)
        for scroll in self.stack:
            content = scroll.get_child()
            content.set_margin_start(inset)
            content.set_margin_end(inset)
        self.status.set_margin_start(inset)
        self.status.set_margin_end(inset)

    def t(self, key, arg=None):
        text = self.strings.get(key, key)
        return text if arg is None else text.replace("%1", str(arg))

    def build(self):
        self.lang = language.language()
        self.strings = language.catalog(self.lang)
        t = self.t
        self.stack = Gtk.Stack(vexpand=True, transition_type=Gtk.StackTransitionType.CROSSFADE)
        switcher = Gtk.StackSwitcher(stack=self.stack, halign=Gtk.Align.CENTER)
        self.header.set_title_widget(switcher)
        self.status = label("", "cast-note", wrap=True)
        self.set_child(box(self.stack, self.status, vertical=True, gap=0))

        self.name = label("", "cast-title", expand=True)
        self.address = label("", "cast-muted", expand=True)
        self.activity = label("", expand=True, wrap=True)
        self.copy_ip = button(t("copy"), lambda: self.copy(self.info.get("address")), "edit-copy-symbolic", "flat")
        icon = Gtk.Image(icon_name="audio-speakers-symbolic", pixel_size=34)
        icon.add_css_class("cast-symbol")
        self.receiver = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.receiver.connect("notify::active", self.toggle_receiver)
        self.receiver.set_sensitive(False)
        hero = box(box(icon, box(self.name, self.address, vertical=True, gap=3), self.copy_ip),
                   Gtk.Separator(), box(self.activity, label(t("receive")), self.receiver),
                   vertical=True, gap=14, style="cast-hero")
        self.refresh = button(t("scanNow"), self.scan, "view-refresh-symbolic", "flat")
        self.spinner = Gtk.Spinner()
        self.devices = box(vertical=True)
        self.disconnect = button(t("disconnectAll"), lambda: self.act(pulse.disconnect_all))
        self.disconnect.set_visible(False)
        self.page("devices", hero, box(label(t("devices"), "heading", True), self.spinner, self.refresh),
                  self.devices, self.disconnect)

        self.entry = Gtk.Entry(hexpand=True, text=self.cfg["display_name"], max_length=63)
        self.entry.connect("activate", lambda *_: self.save_name())
        self.restrict = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.restrict.connect("notify::active", self.toggle_restriction)
        self.hint = label("", "cast-muted", wrap=True)
        self.default = Gtk.CheckButton(label=t("default"), active=self.cfg["set_default"])
        self.move = Gtk.CheckButton(label=t("move"), active=self.cfg["move_streams"])
        self.page("settings", label(t("name"), "heading"),
                  box(self.entry, button(t("save"), self.save_name, style="suggested-action")),
                  label(t("access"), "heading"),
                  box(box(label(t("restrict"), expand=True), self.restrict), self.hint,
                      vertical=True, style="cast-card"),
                  label(t("options"), "heading"),
                  box(self.default, self.move, label(t("thisConnection"), "cast-muted", wrap=True),
                      vertical=True, style="cast-card"))

        self.checks = box(vertical=True, style="cast-card")
        self.check_values = []
        self.policy = label("", "cast-muted", wrap=True)
        self.rules = button(t("copyRules"), lambda: self.copy("\n".join(self.info.get("rules", []))))
        self.page("diagnostics", box(label(t("diagnostics"), "heading", True),
                                      button(t("run"), self.poll, "view-refresh-symbolic", "flat")),
                  self.checks, self.policy, box(button(t("report"), self.copy_report), self.rules))
        self.fit_content()
        self.render()
        self.render_hosts()

    def page(self, key, *children):
        page = box(*children, vertical=True, gap=14, style="cast-page")
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(page)
        self.stack.add_titled(scroll, key, self.t(key))

    def copy(self, value):
        if value:
            self.get_clipboard().set(value)
            self.message(self.t("copied"))

    def copy_report(self):
        lines = [self.name.get_text(), self.address.get_text(), self.activity.get_text()]
        lines.extend(f"{name} · {value}" for name, value in self.results())
        self.copy("\n".join(lines + [self.policy.get_text()]))

    def message(self, text, error=False):
        self.status.set_text(text)
        if error:
            self.status.add_css_class("error")
        else:
            self.status.remove_css_class("error")

    def poll(self):
        if self.closed:
            return False
        self.fit_content()
        if not self.busy and not self.polling:
            self.polling = True
            self.poll_outdated = False
            run_async(lambda: (diagnostics.snapshot(full=True), config.load()), self.after_poll)
        return True

    def after_poll(self, result, error):
        self.polling = False
        if self.closed or self.busy or self.poll_outdated:
            return
        if error:
            self.message(str(error), True)
            return
        old = self.info.get("outputs"), self.cfg["allowed_ips"]
        self.info, self.cfg = result
        if not self.entry.has_focus() and self.entry.get_text() == self.name.get_text():
            self.entry.set_text(self.cfg["display_name"])
        if self.lang != language.language():
            page, draft = self.stack.get_visible_child_name(), self.entry.get_text()
            options = self.default.get_active(), self.move.get_active()
            self.build()
            self.stack.set_visible_child_name(page)
            self.entry.set_text(draft)
            self.default.set_active(options[0])
            self.move.set_active(options[1])
        else:
            self.render()
            if old != (self.info["outputs"], self.cfg["allowed_ips"]):
                self.render_hosts()

    def results(self):
        i = self.info
        for key, title in [("pipewire", "PipeWire"), ("audio", "PulseAudio API"), ("avahi", "Avahi · mDNS"),
                           ("assigned", self.t("assigned")), ("active", self.t("active")),
                           ("listening", self.t("listen", i.get("port", "—")))]:
            off = key in ("active", "listening") and not i.get("active") and not i.get(key)
            yield title, self.t("disabled" if off else "ok" if i.get(key) else "check")

    def render(self):
        i, t = self.info, self.t
        self.name.set_text(self.cfg["display_name"])
        self.address.set_text(f"{i['address']}:{i['port']}" if i.get("address") else t("unknown"))
        self.copy_ip.set_sensitive(bool(i.get("address")))
        activity = []
        if i.get("outputs"):
            activity.append(t("out", ", ".join(i["outputs"])))
        if i.get("peers"):
            activity.append(t("in", ", ".join(i["peers"])))
        if not i:
            activity.append(t("loading"))
        elif not i["audio"]:
            activity.append(t("audioError"))
        elif i["active"] and not i["listening"]:
            activity.append(t("receiverError"))
        self.activity.set_text("\n".join(activity) or t("ready" if i.get("listening") else "off"))
        self.syncing = True
        self.receiver.set_active(bool(i.get("active")))
        self.receiver.set_sensitive(bool(i) and service.UNIT_PATH.exists())
        if not service.UNIT_PATH.exists():
            self.receiver.set_tooltip_text(t("install"))
        restricted = self.cfg["allow_mode"] == "specific"
        self.restrict.set_active(restricted)
        self.syncing = False
        count = len(self.cfg["allowed_ips"])
        hint = t("trusted", count) if count else t("empty")
        if not restricted:
            hint = t("unsafe")
        if i.get("active") and state.stale_receiver(active=True):
            hint += " " + t("stale")
        self.hint.set_text(hint)
        self.policy.set_text(t("policy", i.get("port", self.cfg["port"])))
        self.rules.set_sensitive(bool(i.get("rules")))
        self.rules.set_tooltip_text(t("rules" if i.get("rules") else "noRules"))
        self.disconnect.set_visible(bool(i.get("outputs")))
        checks = list(self.results())
        if checks == self.check_values:
            return
        self.check_values = checks
        self.clear(self.checks)
        for name, value in checks:
            style = "success" if value == t("ok") else "warning" if value == t("check") else "dim-label"
            self.checks.append(box(label(name, expand=True), label(value, style)))

    @staticmethod
    def clear(container):
        while child := container.get_first_child():
            container.remove(child)

    def scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.message("")
        self.render_hosts()
        run_async(discovery.discover, self.after_scan)

    def after_scan(self, hosts, error):
        if self.closed:
            return
        self.scanning = False
        if error:
            self.message(str(error), True)
        else:
            self.hosts = hosts[:64]
        self.render_hosts()

    def render_hosts(self):
        self.clear(self.devices)
        self.spinner.set_spinning(self.scanning)
        self.refresh.set_sensitive(not self.scanning)
        if not self.hosts:
            self.devices.append(label(self.t("scanning" if self.scanning else "none"), "cast-muted", wrap=True))
        for host in self.hosts:
            name, ip = host["name"], host["address"]
            connected = pulse.slug(name) in self.info.get("outputs", [])
            allowed = ip in self.cfg["allowed_ips"]
            trust = Gtk.CheckButton(label=self.t("allow"), active=allowed)
            trust.set_tooltip_text(self.t("remove" if allowed else "trustedHint"))
            change = config.allow_remove if allowed else config.allow_add
            trust.connect("toggled", lambda _, fn=change, addr=ip: self.act(lambda: fn(addr)))
            action = button(self.t("disconnect" if connected else "connect"),
                            lambda h=host, on=connected: self.route(h, on),
                            style="destructive-action" if connected else "suggested-action")
            address = label(f"{ip}:{host['port']}", "cast-muted", expand=True)
            self.devices.append(box(box(label(name, "heading", True), address, vertical=True, gap=3),
                                    trust, action, style="cast-card"))

    def route(self, host, connected):
        if connected:
            self.act(lambda: pulse.disconnect(host["name"]))
        else:
            default, move = self.default.get_active(), self.move.get_active()
            self.act(lambda: pulse.connect(host["address"], host["port"], host["name"], default, move),
                     "working")

    def toggle_receiver(self, switch, _prop):
        if not self.syncing:
            change = service.enable if switch.get_active() else service.disable
            self.act(lambda: change(now=True))

    def toggle_restriction(self, switch, _prop):
        if not self.syncing:
            mode = "specific" if switch.get_active() else "all"
            self.act(lambda: config.set_allow_mode(mode))

    def save_name(self):
        value = self.entry.get_text().strip()
        if value:
            self.act(lambda: config.set_value("display_name", value))
        else:
            self.message(self.t("invalid"), True)

    def act(self, action, progress="updating"):
        if self.busy:
            return
        self.busy = True
        self.poll_outdated = True
        self.stack.set_sensitive(False)
        self.message(self.t(progress))

        def apply():
            action()
            return diagnostics.snapshot(full=True), config.load()

        run_async(apply, self.after_action)

    def after_action(self, result, error):
        if self.closed:
            return
        self.busy = False
        self.stack.set_sensitive(True)
        if not error:
            self.info, self.cfg = result
        self.render()
        self.render_hosts()
        self.message(str(error) if error else self.t("done"), bool(error))


class CastApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self):
        window = self.get_active_window()
        if not window:
            provider = Gtk.CssProvider()
            provider.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            window = CastWindow(self)
        window.present()


def main():
    return CastApp().run([])
