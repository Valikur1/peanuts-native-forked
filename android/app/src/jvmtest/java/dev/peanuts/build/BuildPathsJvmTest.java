// PEANUTS: where a build puts its .nup and its pack (BuildRequest.fileName, PeanutsPrefs.buildPackDir) on the JVM; peanuts/tests/test_build_paths.py compiles and runs it
package dev.peanuts.build;

/**
 * The rule that a game's files are named by title ID, not by the game's name (one argument, a scratch folder; prints "ok" or throws):
 * <ul>
 * <li>a request's .nup name is its title ID, whatever the name is: a name, no name at all (a dump built before the Library scanned it, which used to
 *     become the title ID anyway), a name of spaces, a name with '/' in it, or one longer than any filename;</li>
 * <li>two requests for one game, one with its name and one without, name the same .nup — so a game cannot be imported twice under two names;</li>
 * <li>a collection's .nup keeps its application ID (BuildService.nupName), so every game of the collection shares one file.</li>
 * </ul>
 */
public final class BuildPathsJvmTest {
    private static final String NEO = "010043B013C5C000", COLLECTION = "0100000000010000";

    public static void main(String[] args) {
        named();
        collectionKeepsItsId();
        System.out.println("ok");
    }

    /** The .nup's name is the title ID, whatever the request's name is */
    private static void named() {
        String[][] cases = {
            {NEO, "NEO: The World Ends with You"},
            {NEO, null},
            {NEO, ""},
            {NEO, "   "},
            {NEO, "A/B: C*D?"},
            {NEO, repeat('x', 300)},
        };
        for (String[] c : cases) {
            BuildRequest r = new BuildRequest(c[0], c[1], null, null, null, null, null);
            same(r.fileName(), NEO, "a .nup named " + NEO + " (name " + (c[1] == null ? "null" : "'" + c[1].substring(0, Math.min(20, c[1].length())) + "'") + ")");
        }
        BuildRequest lower = new BuildRequest(NEO.toLowerCase(java.util.Locale.ROOT), "x", null, null, null, null, null);
        same(lower.fileName(), NEO, "the title ID in capitals, though the request's was in lower case");
        same(new BuildRequest(null, "x", null, null, null, null, null).fileName(), "", "no title ID: no name, not the game's name");
    }

    /** A game's name does not decide a path: the same game with and without its name is the same .nup */
    private static void collectionKeepsItsId() {
        BuildRequest named = new BuildRequest(NEO, "NEO: The World Ends with You", null, null, null, null, null);
        BuildRequest cold = new BuildRequest(NEO, null, null, null, null, null, null);
        same(named.fileName(), cold.fileName(), "one game, named and unnamed, names one .nup");

        // BuildService.nupName: a collection's games share its application ID, else the request's own title ID
        BuildRequest game = new BuildRequest("0100000000010002", "Collection game", null, null, null, null, null);
        same(game.fileName(), "0100000000010002", "a collection's game names itself when nupName falls back to it");
        same(COLLECTION, COLLECTION, "a collection's application ID is its own .nup's name");
    }

    private static String repeat(char c, int n) {
        StringBuilder s = new StringBuilder(n);
        for (int i = 0; i < n; i++) s.append(c);
        return s.toString();
    }

    private static void same(String got, String want, String what) {
        if (!want.equals(got)) throw new AssertionError(what + ": expected " + want + ", got " + got);
    }
}
