"""Where a build puts its .nup and its pack: the folder is the title ID, the .nup is the game's name.

PEANUTS (owner, 2026-12-13): "folder as TitleID then the nup is the original game name", and the pack beside the .nup:

    <game folder>/<TITLE ID>/<Name>.nup      the .nup named for the game, under a folder that never changes
    <game folder>/<TITLE ID>/pack            the pack next to it (it was <build folder>/<TITLE ID>/pack, a sibling)

The folder is the title ID because it decides WHERE a game's files are: it used to be the game's name, which the app fills from the Library's scan, so a
game built before it was scanned went to <TITLE ID>/ and, scanned first, to <Name>/ — two full copies of one game, with whichever the game page found
deciding what played. The .nup keeps the game's name, which is what a player sees in a file manager; a name that resolved differently between builds is
reused rather than duplicated, because a .nup already in the game's folder is that game's (BuildRequest.nupIn).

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
    def test_the_folder_is_the_title_id(self):
        src = read(BUILD / 'BuildRequest.java')
        self.assertIn('String folderName() {\n        return titleId == null ? "" : titleId.toUpperCase(java.util.Locale.ROOT);', src,
                      'folderName is the title ID (where a game\'s files are cannot depend on its name)')
        # the folder must not be built out of the name again
        self.assertNotIn('new File(r.gameDir, nupName(r))', read(BUILD / 'BuildService.java'),
                         'the .nup\'s folder came from its name: the two full copies of one game came from that')

    def test_the_nup_keeps_the_games_name(self):
        src = read(BUILD / 'BuildRequest.java')
        self.assertIn('String n = name == null || name.trim().isEmpty() ? titleId : name.trim();', src,
                      'fileName is the game\'s name, with the title ID only when there is no name')
        # and the name no longer decides the folder
        self.assertIn('File dir = again ? importDest : buildGameDir != null ? buildGameDir : new File(r.gameDir, r.folderName());',
                      read(BUILD / 'BuildService.java')),
        'the import builds its folder from the title ID'

    def test_an_existing_nup_is_reused(self):
        svc, req = read(BUILD / 'BuildService.java'), read(BUILD / 'BuildRequest.java')
        # the rule itself lives in BuildRequest.nupIn, which is pure and so can be run (BuildService is a Service: the JVM test cannot compile it)
        self.assertIn('static File nupIn(File dir, String name)', req, 'nupIn: a .nup already in the game\'s folder is reused')
        self.assertIn('return BuildRequest.nupIn(dir, name);', svc, 'BuildService.importPath is the name the build code calls it by')
        self.assertIn('static File importPath(BuildRequest r, File dir, String name)', svc, 'importPath stays the call site')
        self.assertEqual(svc.count('importPath(r, dir, nupName(r))'), 3,
                         'every site that names a .nup uses it: stepImport, the direct-to-.nup conversion, and importPart (the .part beside it)')

    def test_a_collection_keeps_its_application_id(self):
        self.assertIn('return id.equals(r.titleId) ? r.fileName() : id;', read(BUILD / 'BuildService.java'),
                      'a collection\'s .nup is its application ID, so its games share one file')

    def test_the_pack_goes_beside_the_nup(self):
        src = read(BUILD / 'BuildService.java')
        self.assertNotIn('new File(buildGameDir, "pack")', src,
                         'the pack went to <build folder>/<title ID>/pack, a sibling of the .nup\'s folder')
        self.assertIn('File packVolume = new File(dir, "pack");', src, 'the pack joins the .nup in the game\'s own folder')
        # `dir` is declared before it is read in the same block (a Java compile catches this; this reads it without a JDK)
        lines = src.splitlines()
        for ln, line in enumerate(lines):
            if 'File packVolume = new File(dir, "pack");' in line:
                before = '\n'.join(lines[max(0, ln - 12):ln])
                self.assertIn('File dir = ', before, 'packVolume reads dir before any declaration of it above (line %d)' % (ln + 1))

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
            r = subprocess.run(['java', '-cp', d, 'dev.peanuts.build.BuildPathsJvmTest', d], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), 'ok')


if __name__ == '__main__':
    unittest.main()
