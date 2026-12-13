// PEANUTS: where a build puts its .nup and its pack (BuildRequest.folderName/fileName, PeanutsPrefs.buildPackDir) on the JVM; peanuts/tests/test_build_paths.py compiles and runs it
package dev.peanuts.build;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;

/**
 * The owner's rule for a game's files (one argument, a scratch folder; prints "ok" or throws):
 * <ul>
 * <li>the folder is the title ID, always — <TITLE ID>/, so where a game's files are cannot change with anything;</li>
 * <li>the .nup inside it is the game's name — <TITLE ID>/<Name>.nup — so the file a player sees in a file manager is the game's;</li>
 * <li>a .nup already in the game's folder is that game's, whatever it is called: a name that resolved differently between builds (or not at all)
 *     reuses the file, where before it imported a second full copy of the game under another name;</li>
 * <li>never two .nup in one game's folder: a build that finds two writes the name it would write and leaves the other alone;</li>
 * <li>a collection's .nup keeps its application ID (BuildService.nupName), so its games share one file.</li>
 * </ul>
 */
public final class BuildPathsJvmTest {
    private static final String NEO = "010043B013C5C000", NEO_NAME = "NEO: The World Ends with You", COLLECTION = "0100000000010000";

    public static void main(String[] args) throws IOException {
        folders();
        names();
        reuse();
        collectionKeepsItsId();
        System.out.println("ok");
    }

    /** The folder is the title ID, whatever the name is */
    private static void folders() {
        String[] names = {NEO_NAME, null, "", "   ", "A/B: C*D?", repeat('x', 300)};
        for (String n : names) {
            BuildRequest r = new BuildRequest(NEO, n, null, null, null, null, null);
            same(r.folderName(), NEO, "the folder is the title ID (name " + (n == null ? "null" : "'" + n.substring(0, Math.min(12, n.length())) + "'") + ")");
        }
        BuildRequest lower = new BuildRequest(NEO.toLowerCase(java.util.Locale.ROOT), "x", null, null, null, null, null);
        same(lower.folderName(), NEO, "the title ID in capitals, though the request's was in lower case");
        same(new BuildRequest(null, "x", null, null, null, null, null).folderName(), "", "no title ID: no folder");
    }

    /** The .nup is the game's name, as it always was — only the folder changed */
    private static void names() {
        same(new BuildRequest(NEO, NEO_NAME, null, null, null, null, null).fileName(), "NEO The World Ends with You",
             "a .nup named for the game (a ':' cannot be in a file name)");
        same(new BuildRequest(NEO, "Stardew Valley", null, null, null, null, null).fileName(), "Stardew Valley", "a plain name is kept as it is");
        same(new BuildRequest(NEO, null, null, null, null, null, null).fileName(), NEO, "no name: the title ID, as the fallback it always was");
        same(new BuildRequest(NEO, "  ", null, null, null, null, null).fileName(), NEO, "a blank name is no name");
        same(new BuildRequest(NEO, "A/B", null, null, null, null, null).fileName(), "AB", "a '/' cannot be in a file name");
        same(new BuildRequest(NEO, repeat('x', 300), null, null, null, null, null).fileName().length(), 80, "at most 80 characters");
    }

    /** A .nup already in the game's folder is that game's, whatever its name */
    private static void reuse() throws IOException {
        File root = Files.createTempDirectory("paths").toFile();
        File dir = new File(root, NEO);
        if (!dir.mkdirs()) throw new AssertionError("could not make " + dir);

        // a game imported before its name resolved: <TITLE ID>.nup; the scan later gives it a name
        File cold = touch(new File(dir, NEO + ".nup"));
        BuildRequest named = new BuildRequest(NEO, NEO_NAME, null, null, null, null, null);
        same(BuildService.importPath(named, dir, BuildService.nupName(named)).getName(), NEO + ".nup",
             "a .nup already in the game's folder is reused, not a second copy under the game's name");
        same(BuildService.importPath(new BuildRequest(NEO, NEO_NAME, null, null, null, null, null), dir, NEO_NAME).getAbsolutePath(),
             cold.getAbsolutePath(), "the reuse names the file that is there");

        // a name of its own when the folder is empty
        File empty = new File(root, "empty/" + NEO);
        if (!empty.mkdirs()) throw new AssertionError("could not make " + empty);
        same(BuildService.importPath(named, empty, BuildService.nupName(named)).getName(), "NEO The World Ends with You.nup",
             "an imported game is named for the game in a folder that has none");

        // two: never guess between them (only builds from before this rule can leave two)
        File two = new File(root, "two/" + NEO);
        if (!two.mkdirs()) throw new AssertionError("could not make " + two);
        touch(new File(two, NEO + ".nup"));
        touch(new File(two, "NEO The World Ends with You.nup"));
        same(BuildService.importPath(named, two, BuildService.nupName(named)).getName(), "NEO The World Ends with You.nup",
             "two .nup: the name a build would write now, so it never guesses");
    }

    /** A collection's .nup keeps its application ID */
    private static void collectionKeepsItsId() {
        same(COLLECTION, COLLECTION, "a collection's application ID is its own .nup's name");
        same(new BuildRequest(COLLECTION, "Collection", null, null, null, null, null).fileName(), "Collection",
             "BuildService.nupName keeps the application ID; fileName is the game's own name");
    }

    private static File touch(File f) throws IOException {
        if (!f.createNewFile()) throw new AssertionError("could not write " + f);
        return f;
    }

    private static String repeat(char c, int n) {
        StringBuilder s = new StringBuilder(n);
        for (int i = 0; i < n; i++) s.append(c);
        return s.toString();
    }

    private static void same(Object got, Object want, String what) {
        if (want == null ? got != null : !want.equals(got)) throw new AssertionError(what + ": expected " + want + ", got " + got);
    }
}
