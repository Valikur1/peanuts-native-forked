"""The v2.8 Vesperia profile belongs to the normal bundled-game build."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
TITLE = '01002C0008E52000'


class VesperiaProfile(unittest.TestCase):
    def test_release_and_gradle_register_the_title_once(self):
        release = (ROOT / 'peanuts/release-titles.txt').read_text().split()
        lines = (ROOT / 'android/app/gradle.properties').read_text().splitlines()
        rows = [line[len('nxGames='):].split(',') for line in lines if line.startswith('nxGames=')]
        self.assertEqual(len(rows), 1)
        self.assertEqual(release.count(TITLE), 1)
        self.assertEqual(rows[0].count(TITLE), 1)
        self.assertEqual(set(rows[0]), set(release))

    def test_only_the_tested_update_is_registered(self):
        profile = ROOT / 'dm/games' / TITLE
        rows = [line.split('\t') for line in (profile / 'game.tsv').read_text().splitlines()
                if line and not line.startswith('#')]
        self.assertEqual([r[1] for r in rows if r[0] == 'package'], ['v131072'])
        self.assertEqual([r[1] for r in rows if r[0] == 'build'], ['v131072'])
        self.assertEqual([r[1] for r in rows if r[0] == 'baseline'], ['2'])
        self.assertEqual([r[1] for r in rows if r[0] == 'address_space'], ['39'])
        self.assertTrue((profile / 'shader_map.tsv').is_file())


if __name__ == '__main__':
    unittest.main()
