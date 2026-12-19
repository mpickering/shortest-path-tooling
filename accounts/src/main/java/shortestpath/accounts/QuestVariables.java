package shortestpath.accounts;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import net.runelite.api.Quest;
import net.runelite.api.QuestState;

/**
 * Every quest's progress variable, read from {@code quest-variables.tsv}, which
 * {@code ./gradlew questVariableDump} generates from the OSRS cache. The game counts a quest
 * finished once its variable reaches the finished value, and not started while it holds the
 * not-started value.
 */
final class QuestVariables {
    private static final String RESOURCE = "quest-variables.tsv";

    /** One quest's progress variable. */
    static final class Variable {
        final boolean varplayer;
        final int id;
        final int notStarted;
        final int finished;

        Variable(boolean varplayer, int id, int notStarted, int finished) {
            this.varplayer = varplayer;
            this.id = id;
            this.notStarted = notStarted;
            this.finished = finished;
        }

        /**
         * The value for {@code state}: the not-started value, one past it while in progress (as
         * far as that stays below finished), or {@code finishedValue}.
         */
        int value(QuestState state, int finishedValue) {
            switch (state) {
                case FINISHED: return finishedValue;
                case IN_PROGRESS: return Math.max(notStarted, Math.min(notStarted + 1, finished - 1));
                default: return notStarted;
            }
        }
    }

    private static final Map<Integer, Variable> BY_QUEST_ID = load();

    private QuestVariables() { }

    /** The quest's progress variable, or {@code null} if the table does not list it. */
    static Variable of(Quest quest) {
        return BY_QUEST_ID.get(quest.getId());
    }

    private static Map<Integer, Variable> load() {
        Map<Integer, Variable> result = new HashMap<>();
        try (InputStream in = QuestVariables.class.getResourceAsStream(RESOURCE)) {
            if (in == null) {
                throw new IllegalStateException("missing resource " + RESOURCE);
            }
            BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8));
            String line;
            while ((line = reader.readLine()) != null) {
                if (line.isEmpty() || line.startsWith("#")) {
                    continue;
                }
                String[] f = line.split("\t");
                if (f.length != 6 || !(f[2].equals("varp") || f[2].equals("varbit"))) {
                    throw new IllegalStateException(RESOURCE + ": bad line: " + line);
                }
                result.put(Integer.parseInt(f[0]), new Variable(f[2].equals("varp"),
                    Integer.parseInt(f[3]), Integer.parseInt(f[4]), Integer.parseInt(f[5])));
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        return Collections.unmodifiableMap(result);
    }
}
