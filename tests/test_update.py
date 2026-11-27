import os
import ssl
import tempfile
import unittest
import urllib.error

os.environ["LOVI_DATA"] = tempfile.mkdtemp()

from lovi import __version__, appupdate, store  # noqa: E402


def release(tag):
    return f"https://github.com/bgashev/LOVI/releases/tag/{tag}"


class Update(unittest.TestCase):
    def test_newer_only(self):
        self.assertIsNotNone(appupdate.pick(release("v2.20"), "2.19"))
        self.assertIsNotNone(appupdate.pick(release("v3.0"), "2.19"))
        for tag in ("v2.19", "v2.19.0", "v2.9", "мусор"):
            self.assertIsNone(appupdate.pick(release(tag), "2.19"), tag)

    def test_no_releases(self):
        self.assertIsNone(appupdate.pick("https://github.com/bgashev/LOVI/releases", "2.19"))

    def test_links(self):
        found = appupdate.pick(release("v2.20"), "2.19")
        self.assertTrue(found["url"].endswith(f"/releases/download/v2.20/{appupdate.SETUP}"))
        self.assertEqual(found["sum"], found["url"] + ".sha256")

    def test_reasons(self):
        cert = urllib.error.URLError(ssl.SSLCertVerificationError("mismatch"))
        self.assertIn("hosts", appupdate.reason(cert))
        self.assertIn("Нет связи", appupdate.reason(urllib.error.URLError("dns")))
        self.assertIn("503", appupdate.reason(urllib.error.HTTPError("u", 503, "x", {}, None)))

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
