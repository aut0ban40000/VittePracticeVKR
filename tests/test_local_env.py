from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from muiv.local_env import load_local_env


class LocalSettingsTests(TestCase):
    def write_env(self, folder, data):
        path = Path(folder) / ".env"
        path.write_text(data, encoding="utf-8-sig")
        return path

    def test_reads_windows_bom_without_overwriting_environment(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {"GIGACHAT_MODEL": "override"}, clear=True):
            from os import environ
            path = self.write_env(folder, '# test\nGIGACHAT_MODEL=defaults\nMUIV_AUTHOR="Имя Фамилия"\n')
            load_local_env(path)
            self.assertEqual(environ["GIGACHAT_MODEL"], "override")
            self.assertEqual(environ["MUIV_AUTHOR"], "Имя Фамилия")

    def test_invalid_line_reports_position_without_its_contents(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            path = self.write_env(folder, "# test\nsecret-without-assignment\n")
            with self.assertRaisesRegex(ValueError, r"строке 2") as exc:
                load_local_env(path)
            self.assertNotIn("secret-without-assignment", str(exc.exception))

    def test_host_does_not_read_local_file(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {"DJANGO_LOCAL_MODE": "0"}, clear=True):
            from os import environ
            load_local_env(self.write_env(folder, "MUIV_AUTHOR=local\n"))
            self.assertNotIn("MUIV_AUTHOR", environ)
