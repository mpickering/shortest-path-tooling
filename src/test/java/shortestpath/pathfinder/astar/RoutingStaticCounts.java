package shortestpath.pathfinder.astar;

/** Counts of the routing data that the plugin keeps package-private. */
public final class RoutingStaticCounts {
    private RoutingStaticCounts() { }

    /** The separator crossings, which the plugin lists as pairs of sites. */
    public static int crossings(RoutingStatic routing) {
        return routing.crossings.length / 2;
    }
}
