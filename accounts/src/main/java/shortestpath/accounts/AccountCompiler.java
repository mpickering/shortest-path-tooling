package shortestpath.accounts;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import net.runelite.api.Quest;
import net.runelite.api.QuestState;
import net.runelite.api.gameval.VarPlayerID;
import net.runelite.api.gameval.VarbitID;

/**
 * Compiles an {@link Account} into the {@link ClientState} the plugin reads. This is the only place
 * an account's facts become varbits and varplayers.
 *
 * <p>Every variable a fact controls is set, to 0 when the fact is absent (a quest not finished, a
 * diary tier not reached, an unlock not unlocked), so an account always describes them completely.
 * The account's raw variables are applied last and override them; tests use that for in-between
 * states no fact describes, such as a quest half done.
 */
public final class AccountCompiler {
    private AccountCompiler() { }

    /**
     * Values some quests' progress variables move on to after the quest ends, past the value the
     * game counts as finished; routing checks some of them (Ardougne teleport: Plague City at 30,
     * Watchtower teleport: Watchtower at 14). Every other quest's variable is set from
     * {@link QuestVariables}.
     */
    private static final Map<Quest, Integer> AFTER_QUEST = Map.of(
        Quest.PLAGUE_CITY, 30,
        Quest.WATCHTOWER, 14,
        Quest.MAKING_FRIENDS_WITH_MY_ARM, 207,
        Quest.THE_LOST_TRIBE, 12);

    /** A variable besides a quest's progress variable that finishing the quest sets. */
    private static final class QuestReward {
        final Quest quest;
        final int varbit;
        final int value;

        QuestReward(Quest quest, int varbit, int value) {
            this.quest = quest;
            this.varbit = varbit;
            this.value = value;
        }
    }

    private static final List<QuestReward> QUEST_REWARDS = List.of(
        new QuestReward(Quest.THE_FORSAKEN_TOWER, VarbitID.LOVAQUEST_REWARD, 1),
        new QuestReward(Quest.ZOGRE_FLESH_EATERS, VarbitID.THZFE_BLOCKING_BARRICADE, 1),
        new QuestReward(Quest.THE_DEPTHS_OF_DESPAIR, VarbitID.HOSIDIUSQUEST_REWARD, 1),
        new QuestReward(Quest.DRAGON_SLAYER_I, VarbitID.DRAGONSLAYER_CRANDOR_FOUND_SECRET_DOOR, 1),
        new QuestReward(Quest.THE_QUEEN_OF_THIEVES, VarbitID.PISCQUEST_REWARD, 1));

    /** Each region's easy, medium, hard and elite completion varbits. */
    private static final Map<Diary, int[]> DIARY_VARBITS = Map.ofEntries(
        Map.entry(Diary.ARDOUGNE, new int[] {VarbitID.ARDOUGNE_DIARY_EASY_COMPLETE, VarbitID.ARDOUGNE_DIARY_MEDIUM_COMPLETE, VarbitID.ARDOUGNE_DIARY_HARD_COMPLETE, VarbitID.ARDOUGNE_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.DESERT, new int[] {VarbitID.DESERT_DIARY_EASY_COMPLETE, VarbitID.DESERT_DIARY_MEDIUM_COMPLETE, VarbitID.DESERT_DIARY_HARD_COMPLETE, VarbitID.DESERT_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.FALADOR, new int[] {VarbitID.FALADOR_DIARY_EASY_COMPLETE, VarbitID.FALADOR_DIARY_MEDIUM_COMPLETE, VarbitID.FALADOR_DIARY_HARD_COMPLETE, VarbitID.FALADOR_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.FREMENNIK, new int[] {VarbitID.FREMENNIK_DIARY_EASY_COMPLETE, VarbitID.FREMENNIK_DIARY_MEDIUM_COMPLETE, VarbitID.FREMENNIK_DIARY_HARD_COMPLETE, VarbitID.FREMENNIK_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.KANDARIN, new int[] {VarbitID.KANDARIN_DIARY_EASY_COMPLETE, VarbitID.KANDARIN_DIARY_MEDIUM_COMPLETE, VarbitID.KANDARIN_DIARY_HARD_COMPLETE, VarbitID.KANDARIN_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.KARAMJA, new int[] {VarbitID.ATJUN_EASY_DONE, VarbitID.ATJUN_MED_DONE, VarbitID.ATJUN_HARD_DONE, VarbitID.KARAMJA_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.KOUREND_KEBOS, new int[] {VarbitID.KOUREND_DIARY_EASY_COMPLETE, VarbitID.KOUREND_DIARY_MEDIUM_COMPLETE, VarbitID.KOUREND_DIARY_HARD_COMPLETE, VarbitID.KOUREND_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.LUMBRIDGE_DRAYNOR, new int[] {VarbitID.LUMBRIDGE_DIARY_EASY_COMPLETE, VarbitID.LUMBRIDGE_DIARY_MEDIUM_COMPLETE, VarbitID.LUMBRIDGE_DIARY_HARD_COMPLETE, VarbitID.LUMBRIDGE_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.MORYTANIA, new int[] {VarbitID.MORYTANIA_DIARY_EASY_COMPLETE, VarbitID.MORYTANIA_DIARY_MEDIUM_COMPLETE, VarbitID.MORYTANIA_DIARY_HARD_COMPLETE, VarbitID.MORYTANIA_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.VARROCK, new int[] {VarbitID.VARROCK_DIARY_EASY_COMPLETE, VarbitID.VARROCK_DIARY_MEDIUM_COMPLETE, VarbitID.VARROCK_DIARY_HARD_COMPLETE, VarbitID.VARROCK_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.WESTERN_PROVINCES, new int[] {VarbitID.WESTERN_DIARY_EASY_COMPLETE, VarbitID.WESTERN_DIARY_MEDIUM_COMPLETE, VarbitID.WESTERN_DIARY_HARD_COMPLETE, VarbitID.WESTERN_DIARY_ELITE_COMPLETE}),
        Map.entry(Diary.WILDERNESS, new int[] {VarbitID.WILDERNESS_DIARY_EASY_COMPLETE, VarbitID.WILDERNESS_DIARY_MEDIUM_COMPLETE, VarbitID.WILDERNESS_DIARY_HARD_COMPLETE, VarbitID.WILDERNESS_DIARY_ELITE_COMPLETE}));

    /** How long ago a "ready" minigame teleport was last used: just past its 20-minute cooldown. */
    private static final int MINIGAME_TELEPORT_READY_MINUTES_AGO = 21;

    public static ClientState compile(Account account) {
        Map<Integer, Integer> varbits = new LinkedHashMap<>();
        Map<Integer, Integer> varplayers = new LinkedHashMap<>();

        for (Quest quest : Quest.values()) {
            QuestVariables.Variable variable = QuestVariables.of(quest);
            if (variable == null) {
                continue;
            }
            int finished = Math.max(variable.finished, AFTER_QUEST.getOrDefault(quest, variable.finished));
            int value = variable.value(account.questState(quest), finished);
            (variable.varplayer ? varplayers : varbits).put(variable.id, value);
        }
        for (QuestReward reward : QUEST_REWARDS) {
            varbits.put(reward.varbit, account.questState(reward.quest) == QuestState.FINISHED ? reward.value : 0);
        }
        for (Diary diary : Diary.values()) {
            int[] tiers = DIARY_VARBITS.get(diary);
            int reached = account.diary(diary).ordinal();
            for (int tier = 0; tier < tiers.length; tier++) {
                varbits.put(tiers[tier], reached > tier ? 1 : 0);
            }
        }
        int quetzalPlatforms = 0;
        for (Unlock unlock : Unlock.values()) {
            if (unlock.kind == Unlock.Kind.SETTING) {
                continue;
            }
            boolean unlocked = account.unlocks().contains(unlock);
            if (unlock.kind == Unlock.Kind.VARPLAYER_BIT) {
                quetzalPlatforms |= unlocked ? unlock.value : 0;
            } else {
                varbits.put(unlock.id, unlocked ? unlock.value : 0);
            }
        }
        varplayers.put(VarPlayerID.QUETZALS_UNLOCKED, quetzalPlatforms);
        varbits.put(VarbitID.SPELLBOOK, account.spellbook().ordinal());
        if (account.poh() != null) {
            varbits.put(VarbitID.POH_HOUSE_LOCATION, account.poh().location.ordinal() + 1);
        }
        varplayers.put(VarPlayerID.SLUG2_REGIONUID, minigameTeleportUsedAt(account));
        varplayers.put(VarPlayerID.QP, account.questPoints());

        varbits.putAll(account.varbits());
        varplayers.putAll(account.varplayers());

        Map<Integer, Integer> inventory = account.inventory();
        if (!account.runePouch().isEmpty()) {
            inventory = inventory == null ? new LinkedHashMap<>() : new LinkedHashMap<>(inventory);
            for (Map.Entry<Integer, Integer> rune : account.runePouch().entrySet()) {
                inventory.merge(rune.getKey(), rune.getValue(), Math::addExact);
            }
        }
        Set<String> trees = null;
        if (account.plantedSpiritTrees() != null) {
            trees = new LinkedHashSet<>();
            for (PlantedSpiritTree tree : account.plantedSpiritTrees()) {
                trees.add(tree.pluginName);
            }
        }
        int totalLevel = account.totalLevel() != null ? account.totalLevel()
            : account.levels().values().stream().mapToInt(Integer::intValue).sum();

        return new ClientState(account.levels(), account.defaultLevel(), totalLevel,
            varbits, varplayers, account.quests(), account.defaultQuestState(),
            inventory, account.equipment(), account.bank(), account.worldTypes(), account.location(),
            account.nowMinutes(), trees, account.boats());
    }

    private static int minigameTeleportUsedAt(Account account) {
        if (account.minigameTeleportUsedAt() != null) {
            return Math.toIntExact(account.minigameTeleportUsedAt());
        }
        // Ready: used just over the cooldown ago, or at time 0 when the clock is the wall clock.
        return account.nowMinutes() == null ? 0
            : Math.toIntExact(account.nowMinutes() - MINIGAME_TELEPORT_READY_MINUTES_AGO);
    }
}
