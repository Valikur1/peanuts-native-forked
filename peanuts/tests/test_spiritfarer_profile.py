"""Spiritfarer is bundled once, with its upstream-tested update and memory profile."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
TITLE = '0100BD400DC52000'


class SpiritfarerProfile(unittest.TestCase):
    def test_release_and_gradle_register_once(self):
        release = (ROOT / 'peanuts/release-titles.txt').read_text().split()
        rows = [line[len('nxGames='):].split(',') for line in
                (ROOT / 'android/app/gradle.properties').read_text().splitlines()
                if line.startswith('nxGames=')]
        self.assertEqual(len(rows), 1)
        self.assertEqual(release.count(TITLE), 1)
        self.assertEqual(rows[0].count(TITLE), 1)
        self.assertEqual(set(rows[0]), set(release))

    def test_profile_and_shader_metadata(self):
        path = ROOT / 'dm/games' / TITLE
        rows = [line.split('\t') for line in (path / 'game.tsv').read_text().splitlines()
                if line and not line.startswith('#')]
        for key, value in [('build', 'v917504'), ('package', 'v917504'), ('address_space', '39')]:
            self.assertEqual([row[1] for row in rows if row[0] == key], [value])
        for name in ('shader_map.tsv', 'shader_facts.tsv', 'shader_files.tsv', 'shader_pairs.tsv'):
            self.assertGreater((path / name).stat().st_size, 0)

    def test_quad_optimization_is_opt_in(self):
        src = (ROOT / 'dm/gfx/vk_android/vka_draw.c').read_text()
        self.assertIn('g_quad_share = VKA_ENV("DM_VK_QUAD_SHARE", 0); qm_reset();', src)
        self.assertIn('!vka_scr_up', src)
        self.assertIn('memcmp(QM[qi].src, src, 4 * (size_t)count)', src)


if __name__ == '__main__':
    unittest.main()
