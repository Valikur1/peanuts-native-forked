"""peanuts/scripts/apk-package.sh: the package id of an APK, as the build workflow reports it.

The manifest in an APK is binary XML; the script reads the UTF-16 string pool, where the package
name sits beside the class names it prefixes. Getting this wrong is not cosmetic: the report is
how a build says which app it made, and "package conflicts with an existing package" on the phone
is about exactly this string (2026-12-13: the workflow built the test app for days without saying so).
"""
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / 'peanuts/scripts/apk-package.sh'


def package_of(names):
    """An APK whose binary manifest holds these strings, as its string pool would (UTF-16)."""
    with tempfile.TemporaryDirectory() as d:
        apk = Path(d) / 'x.apk'
        with zipfile.ZipFile(apk, 'w') as z:
            z.writestr('AndroidManifest.xml', ''.join(names).encode('utf-16-le'))
        r = subprocess.run(['sh', str(SCRIPT), str(apk)], capture_output=True, text=True)
        return r.returncode, r.stdout.strip()


class Package(unittest.TestCase):
    def test_the_test_app(self):
        self.assertEqual(package_of(['dev.nxnative.android.GameActivity', 'dev.nxnative.android.MainActivity', 'dev.nxnative.android.NxApp']),
                         (0, 'dev.nxnative.android'))

    def test_the_peanuts_app(self):
        self.assertEqual(package_of(['dev.nxnative.android.peanuts.Launch', 'dev.nxnative.android.peanuts.Open', 'dev.nxnative.android.peanuts.buildlog',
                                     'dev.nxnative.android.GameActivity']),
                         (0, 'dev.nxnative.android.peanuts'))

    def test_a_pforked_build(self):
        self.assertEqual(package_of(['dev.nxnative.android.pforked.AddMod', 'dev.nxnative.android.pforked.Launch', 'dev.nxnative.android.GameActivity'])[1],
                         'dev.nxnative.android.pforked')

    def test_a_pnxappid_build_installs_beside(self):
        self.assertEqual(package_of(['dev.nxnative.android.dev.GameActivity', 'dev.nxnative.android.dev.MainActivity', 'dev.nxnative.android.GameActivity'])[1],
                         'dev.nxnative.android.dev')


if __name__ == '__main__':
    unittest.main()
