package shortestpath.spirittree;

import java.util.Set;

/** Sets the spirit trees an account has planted, which the plugin otherwise learns from the game. */
public final class PlantedTrees {
    private PlantedTrees() { }

    public static void set(SpiritTreeService service, Set<String> trees) {
        service.setAvailableSpiritTrees(trees);
    }
}
