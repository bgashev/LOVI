import os
import tempfile
import unittest

os.environ["LOVI_DATA"] = tempfile.mkdtemp()

from lovi import __version__, appupdate, store  # noqa: E402


def release(tag, names=("LOVI-Setup.exe", "LOVI-Setup.exe.sha256")):
    return {"tag_name": tag, "assets": [{"name": n, "browser_download_url": "https://x/" + n}
                                        for n in names]}


class Update(unittest.TestCase):
    def test_newer_only(self):
        self.assertIsNotNone(appupdate.pick(release("v2.20"), "2.19"))
        self.assertIsNotNone(appupdate.pick(release("v3.0"), "2.19"))
        for tag in ("v2.19", "v2.19.0", "v2.9", "мусор"):
            self.assertIsNone(appupdate.pick(release(tag), "2.19"), tag)

    def test_incomplete_release(self):
        self.assertIsNone(appupdate.pick(release("v9", ("LOVI-Setup.exe",)), "2.19"))

    def test_old_downloaders_removed(self):
        libs = store.libs_dir()
        libs.mkdir(parents=True)
        (libs / store.MARKER).write_text("1.0")
        store.activate_libs()
        self.assertFalse(libs.exists())
        libs.mkdir()
        (libs / store.MARKER).write_text(__version__)
        store.activate_libs()
        self.assertTrue(libs.exists())


if __name__ == "__main__":
    unittest.main()
