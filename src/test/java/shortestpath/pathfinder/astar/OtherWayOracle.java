package shortestpath.pathfinder.astar;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.function.Predicate;
import java.util.stream.Collectors;
import lombok.Value;
import shortestpath.WorldPointUtil;
import shortestpath.pathfinder.BankVisitState;
import shortestpath.pathfinder.PathStep;
import shortestpath.pathfinder.PathfinderConfig;
import shortestpath.pathfinder.WildernessChecker;
import shortestpath.transport.Transport;

/**
 * Judges the alternative routes offered for a trip by asking the search other questions than the feature does: what
 * the best route is without going to given places, and whether a route could be quicker with only its own journeys.
 * It keeps its own copy of what counts as one place, so that tuning the feature does not move what it is judged by.
 * Trips that start or end at sea are not covered.
 */
public final class OtherWayOracle {
    private static final int PRICED_OUT = 1_000_000;
    private static final int SAME_PLACE_TILES = 8;

    private final RoutingStatic stat;
    private final PathfinderConfig config;
    private final int start;
    private final int end;
    private final PreparedRoutingAccount account;

    /** A route found, its cost and where the journeys it is chosen for land. */
    @Value
    public static class Way {
        int cost;
        List<Integer> places;
        List<PathStep> path;
    }

    public OtherWayOracle(RoutingStatic stat, PathfinderConfig config, int start, int end) {
        this.stat = stat;
        this.config = config;
        this.start = start;
        this.end = end;
        this.account = config.prepareAStarRoutingAccount(true, false, start);
    }

    /** The best route without journeys to any of {@code places}, or null when there is none. */
    public Way avoiding(Collection<Integer> places) {
        return search(transport -> near(places, transport.getDestination()));
    }

    /** The best route with no journeys but those to where {@code path} travels. */
    public Way onlyJourneysOf(List<PathStep> path) {
        List<Integer> places = destinations(AlternativeRoutes.journeys(path));
        return search(transport -> !near(places, transport.getDestination())
            && !AlternativeRoutes.journeys(List.of(new PathStep(transport.getDestination(), BankVisitState.CARRIED, transport))).isEmpty());
    }

    /** Where the journeys {@code path} is chosen for land: those after banking if any, as the rest only reach a bank. */
    public static List<Integer> places(List<PathStep> path) {
        List<Transport> banked = AlternativeRoutes.journeys(path.stream()
            .filter(step -> step.getBankVisitState() == BankVisitState.BANKED).collect(Collectors.toList()));
        return destinations(banked.isEmpty() ? AlternativeRoutes.journeys(path) : banked);
    }

    public static boolean near(Collection<Integer> places, int tile) {
        return places.stream().anyMatch(place -> WorldPointUtil.distanceBetween(place, tile) <= SAME_PLACE_TILES);
    }

    private static List<Integer> destinations(List<Transport> transports) {
        List<Integer> places = new ArrayList<>();
        for (Transport transport : transports) places.add(transport.getDestination());
        return places;
    }

    private Way search(Predicate<Transport> pricedOut) {
        PreparedRoutingAccount costs = account.withExtraCosts(transport -> pricedOut.test(transport) ? PRICED_OUT : 0);
        AStarForwardSearch.Result result = PreparedTarget.prepare(new SiteGraph(stat, costs), config.getMap(), end)
            .search(start, () -> false, 1,
                SearchRestrictions.of(config.isAvoidWilderness() && !WildernessChecker.isInWilderness(end), null),
                AStarForwardSearch.NO_PROGRESS, (tile, banked) -> tile == end, StartOverlay.of(stat, config.getMap(), start));
        return result.reached() && result.cost() < PRICED_OUT ? new Way(result.cost(), places(result.path()), result.path()) : null;
    }
}
