"""Where a build puts its .nup and its pack: named by title ID, not by the game's name (BuildRequest.fileName, PeanutsPrefs.buildPackDir).

PEANUTS, 2026-12-13 (owner): the .nup was named after the game (<Name>/<Name>.nup), and its name comes from the Library's scan. A game built before it
was scanned imported as <TITLE ID>/<TITLE ID>.nup, and scanned first as <Name>/<Name>.nup: two full copies of one game, and whichever the game page
found decided what played. The .nup is <TITLE ID>/<TITLE ID>.nup now, and its pack is <TITLE ID>/pack beside it (it was <build folder>/<TITLE ID>/pack,
a sibling of the folder the .nup was in).

The JVM half (BuildPathsJvmTest, android/app/src/jvmtest) runs where a JDK is; the source checks below run always.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / 'android/app/src'
BUILD = APP / 'main/java/dev/peanuts/build'
TEST = APP / 'jvmtest/java/dev/peanuts/build/BuildPathsJvmTest.java'


def read(p):
    return Path(p).read_text(encoding='utf-8')


class Source(unittest.TestCase):
    def test_the_nup_name_is_the_title_id(self):
        src = read(BUILD / 'BuildRequest.java')
        self.assertIn('return titleId == null ? "" : titleId.toUpperCase(java.util.Locale.ROOT);', src,
                      'fileName is the title ID (a name is not a stable identifier: see its docstring)')
        # the old rule built the name out of the request's name; it must not come back
        self.assertNotIn('String n = name == null || name.trim().isEmpty() ? titleId : name.trim();', src,
                         'a game\'s name must not decide its .nup\'s name again')

    def test_a_collection_keeps_its_application_id(self):
        src = read(BUILD / 'BuildService.java')
        self.assertIn('return id.equals(r.titleId) ? r.fileName() : id;', src,
                      'a collection\'s .nup is its application ID, so its games share one file')

    def test_the_pack_goes_beside_the_nup(self):
        src = read(BUILD / 'BuildService.java')
        self.assertNotIn('new File(buildGameDir, "pack")', src,
                         'the pack went to <build folder>/<title ID>/pack, a sibling of the .nup\'s folder')
        self.assertIn('File packVolume = new File(dir, "pack");', src, 'the pack joins the .nup in the game\'s own folder')
        # and `dir` is declared before it is read in the same block (a Java compile catches this; reading it here catches it without a JDK).
        # Each site declares its own `dir`; the import's is "File dir = again ? importDest …", the direct-to-.nup conversion's is
        # "File dir = buildGameDir != null ? buildGameDir : r.base.getParentFile()".
        lines = src.splitlines()
        for ln, line in enumerate(lines):
            if 'File packVolume = new File(dir, "pack");' in line:
                before = '\n'.join(lines[max(0, ln - 12):ln])
                self.assertTrue('File dir = ' in before,
                                'packVolume reads dir before any declaration of it above (line %d)' % (ln + 1))

    def test_the_build_folder_pack_matches_the_nup(self):
        """>build folder>/<TITLE ID> holds both, so a NEW build's pack lands beside a .nup built there"""
        src = read(APP / 'main/java/dev/peanuts/PeanutsPrefs.java')
        self.assertIn('return g == null ? null : new File(g, "pack");', src)
        self.assertIn('"mod-" + m.group(2).toLowerCase(Locale.ROOT) + "/pack"', src, 'a build with mods keeps its own pack')


@unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'no JDK')
class Jvm(unittest.TestCase):
    def test_rules(self):
        src = [BUILD / n for n in ('BuildRequest.java', 'BuildListener.java', 'FileChoice.java')]
        with tempfile.TemporaryDirectory() as d:
            c = subprocess.run(['javac', '-Xlint:all,-serial', '-Werror', '-encoding', 'UTF-8', '-d', d]
                               + [str(s) for s in src] + [str(TEST)], capture_output=True, text=True)
            self.assertEqual(c.returncode, 0, c.stderr)
            r = subprocess.run(['java', '-cp', d, 'dev.peanuts.build.BuildPathsJvmTest'], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), 'ok')


if __name__ == '__main__':
    unittest.main()
