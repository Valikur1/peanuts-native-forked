#!/usr/bin/env python3
"""Synthetic checks for the v2.7 overlay; no game files or packs needed."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

APPLY = Path(__file__).resolve().with_name('apply.py')
TITLE = '01002C0008E52000'
OLD = '01007EF00011E000'


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for d in ('dm/games', 'android/app', 'peanuts/tests', 'peanuts/scripts'):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        (self.root / 'FORKED-VERSION').write_text('v2.7\n')
        (self.root / 'peanuts/release-titles.txt').write_text(OLD + '\n')
        (self.root / 'android/app/gradle.properties').write_text('nxGames=' + OLD + '\n')
        (self.root / 'peanuts/games.tsv').write_text(OLD + '\tExisting\n')
        (self.root / 'peanuts/tests/test_address_space.py').write_text(
            "SET = {t: 39 for t in ('010043B013C5C000')}   # title ID:\n"
            "for title in sorted(SET)[:1] + ['01007EF00011E000']:\n    pass\n")
        (self.root / 'peanuts/scripts/games_catalog.py').write_text('print("synthetic catalog")\n')

    def apply(self):
        return subprocess.run([sys.executable, str(APPLY), str(self.root)], capture_output=True, text=True)

    def test_adds_once_and_preserves_existing_title_and_version(self):
        p = self.apply()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.root / 'FORKED-VERSION').read_text(), 'v2.7\n')
        self.assertEqual((self.root / 'peanuts/release-titles.txt').read_text().splitlines(), [OLD, TITLE])
        self.assertIn('nxGames=' + OLD + ',' + TITLE, (self.root / 'android/app/gradle.properties').read_text())
        profile = (self.root / 'dm/games' / TITLE / 'game.tsv').read_text()
        self.assertIn('baseline\t2\n', profile)
        self.assertIn('package\tv131072\n', profile)
        self.assertIn("'" + TITLE + "'", (self.root / 'peanuts/tests/test_address_space.py').read_text())
        before = (self.root / 'peanuts/release-titles.txt').read_bytes()
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertEqual((self.root / 'peanuts/release-titles.txt').read_bytes(), before)

    def test_wrong_fork_version_refused_without_changes(self):
        (self.root / 'FORKED-VERSION').write_text('v2.6\n')
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertFalse((self.root / 'dm/games' / TITLE).exists())
        self.assertEqual((self.root / 'peanuts/release-titles.txt').read_text(), OLD + '\n')

    def test_conflicting_lists_refused(self):
        (self.root / 'android/app/gradle.properties').write_text('nxGames=0100000000000000\n')
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertFalse((self.root / 'dm/games' / TITLE).exists())


if __name__ == '__main__':
    unittest.main()
