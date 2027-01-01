import json
from pathlib import Path
from unittest import TestCase, mock

from omarchy_cast import diagnostics as diag, pulse

ROOT = Path(__file__).resolve().parents[1]


class DiagnosticsTests(TestCase):
    def test_rules_only_for_saved_remote_ipv4(self):
        ips = ["::1", "0.0.0.0", "127.0.0.1", "192.0.2.2", "192.0.2.1", "x; echo"]
        self.assertEqual(diag.firewall_rules(ips, "192.0.2.1", 5490),
                         ["sudo ufw allow proto tcp from 192.0.2.2 to 192.0.2.1 port 5490"])
        self.assertEqual(diag.firewall_rules(ips, "0.0.0.0", 5490), [])
        self.assertEqual(diag.firewall_rules(ips, "192.0.2.1", "1; echo"), [])

    @mock.patch.object(diag, "_read", return_value="ESTAB 0 0 192.0.2.1:4713 192.0.2.2:5678 pid=24,")
    def test_older_receiver_uses_only_its_own_connections(self, read):
        self.assertEqual(diag._peers({"pid": 24, "port": 4713}), ["192.0.2.2"])
        self.assertEqual(diag._peers({"pid": 2, "port": 4713}), [])

    @mock.patch.object(diag.state, "read", return_value={"peers": ["192.0.2.2"], "port": 5010})
    @mock.patch.object(diag, "_read", return_value="1\tomarchy_cast_studio\tPipeWire\n2\tlocal")
    def test_quick_status_no_network_probe(self, read, live):
        data = diag.snapshot()
        self.assertEqual(data["outputs"], ["studio"])
        self.assertEqual(data["peers"], ["192.0.2.2"])
        self.assertEqual(data["port"], 5010)
        read.assert_called_once_with("pactl", "list", "short", "sinks")

    @mock.patch.object(diag.socket, "create_connection")
    def test_connection_diagnosis(self, connect):
        for exc, text in [(TimeoutError(), "timed out"), (ConnectionRefusedError(), "refused"),
                          (OSError(), "Cannot reach"), (None, "allowlist")]:
            connect.side_effect = exc
            self.assertIn(text, diag.connection_error("192.0.2.2", 5000))

    @mock.patch.object(diag, "connection_error", return_value="failed")
    @mock.patch.object(pulse, "modules_of", return_value=[])
    @mock.patch.object(pulse, "wait_for_sink", return_value=False)
    @mock.patch.object(pulse.util, "pactl")
    def test_missing_sink_never_becomes_default(self, pactl, wait, modules, error):
        pactl.return_value.stdout = "123\n"
        with self.assertRaisesRegex(LookupError, "failed"):
            pulse.connect("192.0.2.2", 4713, "studio", True, True)
        pactl.assert_called_with(["unload-module", "123"], check=False)
        self.assertEqual(pactl.call_count, 2)

    def test_panel_catalogs_and_plain_text(self):
        catalogs = [json.loads((ROOT / "i18n" / f"{lang}.json").read_text()) for lang in ("en", "zh")]
        self.assertEqual(catalogs[0].keys(), catalogs[1].keys())
        self.assertIn("textFormat: Text.PlainText", (ROOT / "Panel.qml").read_text())
        self.assertIn('summary.replace(/[<>]/g, "")', (ROOT / "BarWidget.qml").read_text())

    def test_remote_markup_cannot_reach_status_tooltip(self):
        self.assertEqual(pulse.sink_name_for("<img src='https://example.invalid'>"),
                         "omarchy_cast_img_src_https_example_invalid")
