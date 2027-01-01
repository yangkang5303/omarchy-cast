import os
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from omarchy_cast import language, pulse, service


class LanguageTests(TestCase):
    def test_omarchy_change_overrides_locale(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "language"
            with mock.patch.dict(os.environ, {"OMARCHY_LANGUAGE_FILE": str(path), "LANG": "en_US"}, clear=True):
                self.assertEqual(language.language(), "en")
                path.write_text("zh-CN\n")
                self.assertEqual(language.language(), "zh")
                path.write_text("de")
                self.assertEqual(language.language(), "en")

    def test_locale_fallback(self):
        with mock.patch.dict(os.environ, {"LANG": "zh_TW.UTF-8", "OMARCHY_LANGUAGE_FILE": "/dev/null"}, clear=True):
            self.assertEqual(language.language(), "zh")
            os.environ["LC_MESSAGES"] = "en_US.UTF-8"
            self.assertEqual(language.language(), "en")

    def test_installed_translations(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(service, "APP_HOME", Path(folder)):
            service._copy_package()
            with mock.patch.object(language, "CATALOGS", Path(folder) / "i18n"):
                self.assertEqual(language.catalog("zh")["settings"], "设置")
                self.assertEqual(language.catalog("fr")["settings"], "Settings")

    @mock.patch.object(pulse.util, "pactl")
    @mock.patch.object(pulse, "tunnel_sinks", return_value={"omarchy_cast_room": {"id": "1"}, "other": {"id": "2"}})
    def test_disconnect_all_preserves_unrelated_tunnels(self, sinks, pactl):
        self.assertEqual(pulse.disconnect_all(), 1)
        pactl.assert_called_once_with(["unload-module", "1"], check=False)
