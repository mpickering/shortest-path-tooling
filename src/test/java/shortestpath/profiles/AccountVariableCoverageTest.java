package shortestpath.profiles;

import static org.junit.Assert.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import net.runelite.api.gameval.VarPlayerID;
import net.runelite.api.gameval.VarbitID;
import org.junit.Test;
import shortestpath.accounts.AccountCompiler;
import shortestpath.accounts.ClientState;
import shortestpath.accounts.canonical.CanonicalAccounts;

/**
 * Every varbit and varplayer the plugin's data checks is either set by an account fact (the maxed
 * account sets every fact) or listed here as state that is not part of an account. A new
 * requirement on a variable no fact covers fails this test until it gets a fact or a place in the
 * list.
 */
public class AccountVariableCoverageTest {
    private static final Path RESOURCES = Paths.get("shortest-path", "src", "main", "resources");
    private static final Pattern REQUIREMENT = Pattern.compile("(\\d+)\\D+-?\\d+");

    /** Varbits that describe the moment, not the account, so accounts leave them at 0. */
    private static final Set<Integer> TRANSIENT_VARBITS = Set.of(
        // Settings: the home teleport animation and whether POH teleports land inside.
        VarbitID.POH_TELE_TOGGLE,
        // Daily teleport counters, reset each day.
        VarbitID.ARDOUGNE_CLOAK_LOWBITS, VarbitID.DESERT_NARDAH_TELEPORT, VarbitID.MORYTANIA_LEGS_LAST_TELEPORT,
        VarbitID.ZEAH_BLESSING_WOODLAND_TELEPORT, VarbitID.ZEAH_BLESSING_BRIMSTONE_TELEPORT,
        VarbitID.CHINCHOMPA_TELEPORTS, VarbitID.CA_TELEPORT_COUNT_TROLLHEIM, VarbitID.CA_TELEPORT_COUNT_MORULREK,
        VarbitID.SEERS_SHERLOCK_TELEPORT, VarbitID.WILDERNESS_SWORD_LAST_TELEPORT,
        VarbitID.WESTERN_PISC_TELEPORT, VarbitID.LUMBRIDGE_CABBAGE_TELEPORT, VarbitID.FREMENNIK_BASIC_TELEPORT,
        // Item charges and fees paid for one visit.
        VarbitID.VEOS_MEMOIR_CHARGES, VarbitID.KARAM_DUNGEON_ENTRYFEE, VarbitID.AGILITYARENA_CANENTER,
        VarbitID.AGILITY_ARENA_TELEPORTED_OUT,
        // Where the player is or what they are doing: instances, puzzles, bosses beaten this visit.
        VarbitID.SHADOW_REALM_VISIBILITY, VarbitID.TOBQUEST_IN_INSTANCED_CAVE, VarbitID.SLUG2_NPC_TRACK1,
        VarbitID.PMOON_BOSS_BLUE_DEAD, VarbitID.PMOON_BOSS_BLOOD_DEAD, VarbitID.PMOON_BOSS_ECLIPSE_DEAD,
        VarbitID.DT2_SCAR_MAZE_1, VarbitID.DT2_SCAR_MAZE_2, VarbitID.DT2_SCAR_MAZE_3,
        VarbitID.DT2_SCAR_MAZE_ORDER_GENERATED, VarbitID.DT2_SCAR_MAZE_CHALLENGE_1_DONE,
        VarbitID.DT2_SCAR_MAZE_CHALLENGE_2_DONE, VarbitID.DT2_SCAR_MAZE_CHALLENGE_3_DONE,
        // Wearing the penguin suit on the Iceberg.
        VarbitID.PENG_TRANSMOG,
        // Only checked at 0, a door's state partway through While Guthix Sleeps.
        VarbitID.WGS_SKULL_DOOR,
        // Talked to the Wise Old Man partway through Recipe for Disaster (Sir Amik Varze); the
        // finished quest opens the same rows.
        VarbitID.CHICKENQUEST_WOM_WARNING,
        // The Mogre Camp rocks: a Recipe for Disaster (Pirate Pete) step whose value after the
        // quest is unknown; accounts leave the cavern sealed unless a scenario sets it.
        VarbitID.HUNDRED_PIRATE_ROCKS);

    /** Varplayers that describe the moment, not the account. */
    private static final Set<Integer> TRANSIENT_VARPLAYERS = Set.of(
        VarPlayerID.HOME_TELEPORT_ANIM_TOGGLES, VarPlayerID.AIDE_TELE_TIMER,
        // The current Slayer task.
        VarPlayerID.SLAYER_COUNT, VarPlayerID.SLAYER_TARGET);

    @Test
    public void everyCheckedVariableIsAnAccountFactOrTransient() throws IOException {
        ClientState maxed = AccountCompiler.compile(CanonicalAccounts.account("maxed"));
        Map<String, List<String>> missing = new TreeMap<>();
        for (Path file : tsvFiles()) {
            int varbits = -1;
            int varplayers = -1;
            int lineNumber = 0;
            for (String line : Files.readAllLines(file, StandardCharsets.UTF_8)) {
                lineNumber++;
                String[] fields = line.split("\t", -1);
                if (line.startsWith("#")) {
                    fields[0] = fields[0].replaceFirst("^#+\\s*", "");
                    List<String> header = List.of(fields);
                    if (header.contains("Varbits") || header.contains("VarPlayers")) {
                        varbits = header.indexOf("Varbits");
                        varplayers = header.indexOf("VarPlayers");
                    }
                    continue;
                }
                String where = RESOURCES.relativize(file) + ":" + lineNumber;
                check(fields, varbits, maxed.varbits().keySet(), TRANSIENT_VARBITS, "varbit", where, missing);
                check(fields, varplayers, maxed.varplayers().keySet(), TRANSIENT_VARPLAYERS, "varplayer", where, missing);
            }
        }
        assertTrue("variables no account fact sets and not listed as transient (first use shown):\n"
            + missing.entrySet().stream().map(e -> "  " + e.getKey() + " at " + e.getValue().get(0)
                + (e.getValue().size() > 1 ? " (+" + (e.getValue().size() - 1) + ")" : ""))
                .collect(Collectors.joining("\n")),
            missing.isEmpty());
    }

    private static void check(String[] fields, int column, Set<Integer> set, Set<Integer> transientIds,
            String kind, String where, Map<String, List<String>> missing) {
        if (column < 0 || column >= fields.length || fields[column].isBlank()) {
            return;
        }
        for (String requirement : fields[column].split(";")) {
            Matcher m = REQUIREMENT.matcher(requirement.trim());
            if (!m.matches()) {
                continue;
            }
            int id = Integer.parseInt(m.group(1));
            if (!set.contains(id) && !transientIds.contains(id)) {
                missing.computeIfAbsent(kind + " " + id, k -> new ArrayList<>()).add(where);
            }
        }
    }

    private static List<Path> tsvFiles() throws IOException {
        try (Stream<Path> files = Files.walk(RESOURCES)) {
            return files.filter(p -> p.toString().endsWith(".tsv")).sorted().collect(Collectors.toList());
        }
    }
}
