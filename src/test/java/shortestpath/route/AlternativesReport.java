package shortestpath.route;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ForkJoinPool;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import shortestpath.WorldPointUtil;
import shortestpath.pathfinder.AStarPathfinder;
import shortestpath.pathfinder.BankVisitState;
import shortestpath.pathfinder.PathStep;
import shortestpath.pathfinder.Route;
import shortestpath.pathfinder.astar.AlternativeRoutes;
import shortestpath.pathfinder.astar.OtherWayOracle;
import shortestpath.scenarios.Observation;
import shortestpath.scenarios.Scenario;
import shortestpath.scenarios.ScenarioRunner;
import shortestpath.scenarios.Suites;
import shortestpath.transport.Transport;

/**
 * Finds the alternative routes of a suite's tier and writes them for {@code scripts/alternatives_score.py}: a header
 * line, then one JSON object per scenario. Timings are only comparable between runs with one thread.
 */
public final class AlternativesReport {
    private AlternativesReport() { }

    /** Arguments: suite, comma-separated tiers, output file, threads. */
    public static void main(String[] args) throws Exception {
        List<String> tiers = List.of(args[1].split(","));
        List<Scenario> scenarios = Suites.load(args[0]).stream()
            .filter(scenario -> scenario.getTiers().stream().anyMatch(tiers::contains)).collect(Collectors.toList());
        int threads = Integer.parseInt(args[3]);
        ScenarioRunner runner = new ScenarioRunner(ScenarioRunner.Backend.ASTAR);
        runner.prepare();
        // One thread is for timings: warm the JVM up first
        if (threads == 1) scenarios.stream().limit(100).forEach(scenario -> row(scenario, runner));
        Gson gson = new Gson();
        ForkJoinPool pool = new ForkJoinPool(threads);
        List<String> lines = new ArrayList<>();
        lines.add(gson.toJson(header(args, threads)));
        lines.addAll(pool.submit(() -> IntStream.range(0, scenarios.size()).parallel()
            .mapToObj(i -> gson.toJson(row(scenarios.get(i), runner))).collect(Collectors.toList())).get());
        pool.shutdown();
        Path out = Path.of(args[2]);
        Files.createDirectories(out.toAbsolutePath().getParent());
        Files.write(out, lines);
        System.out.println("Wrote " + scenarios.size() + " scenarios to " + out);
    }

    private static JsonObject header(String[] args, int threads) {
        JsonObject header = new JsonObject();
        header.addProperty("suite", args[0]);
        header.addProperty("tiers", args[1]);
        header.addProperty("threads", threads);
        for (String name : List.of("pluginCommit", "pluginDirty", "toolingCommit", "toolingDirty")) {
            header.addProperty(name, System.getProperty("alternatives." + name, "unknown"));
        }
        JsonObject line = new JsonObject();
        line.add("header", header);
        return line;
    }

    private static JsonObject row(Scenario scenario, ScenarioRunner runner) {
        Observation observation = runner.run(scenario);
        AStarPathfinder search = observation.getAStar();
        long started = System.nanoTime();
        search.findAlternatives();
        double alternativesMs = (System.nanoTime() - started) / 1e6;
        JsonObject row = new JsonObject();
        row.addProperty("scenario", scenario.getName());
        row.addProperty("category", scenario.getCategory());
        row.addProperty("description", scenario.getDescription());
        row.addProperty("profile", scenario.getProfile().name());
        row.addProperty("reached", observation.isReached());
        row.addProperty("firstMs", observation.getTotalNanos() / 1e6);
        row.addProperty("alternativesMs", alternativesMs);
        if (!observation.isReached()) return row;
        // The fastest route, then the alternatives offered
        List<List<PathStep>> paths = new ArrayList<>(List.of(search.getPath()));
        JsonArray routes = new JsonArray();
        routes.add(route(search.getPath(), observation.getResult().getPathCost(), search.getPath()));
        for (Route route : search.getRoutes().subList(Math.min(1, search.getRoutes().size()), search.getRoutes().size())) {
            paths.add(route.getResult().getPathSteps());
            routes.add(route(route.getResult().getPathSteps(), route.getResult().getPathCost(), search.getPath()));
        }
        row.add("routes", routes);
        List<PathStep> fastest = search.getPath();
        if (!fastest.get(0).isSailing() && !fastest.get(fastest.size() - 1).isSailing()) {
            judge(row, routes, paths, new OtherWayOracle(runner.getRoutingStatic(), observation.getAccount().getConfig(),
                scenario.getRouteStart(), fastest.get(fastest.size() - 1).getPackedPosition()));
        }
        return row;
    }

    /** Adds what {@code oracle} finds: the fastest cost, the other ways there are, and each route's own best cost. */
    private static void judge(JsonObject row, JsonArray routes, List<List<PathStep>> paths, OtherWayOracle oracle) {
        // A check on the oracle itself: with nothing avoided it finds the fastest route's cost
        row.addProperty("oracleFastest", oracle.avoiding(Set.of()).getCost());
        List<Integer> fastest = OtherWayOracle.places(paths.get(0));
        List<Integer> offered = paths.stream().flatMap(path -> OtherWayOracle.places(path).stream())
            .collect(Collectors.toList());
        Set<Set<Integer>> avoided = new LinkedHashSet<>();
        for (int place : fastest) avoided.add(Set.of(place));
        avoided.add(new HashSet<>(fastest));
        avoided.add(new HashSet<>(offered));
        JsonArray others = new JsonArray();
        for (Set<Integer> places : avoided) {
            OtherWayOracle.Way way = places.isEmpty() ? null : oracle.avoiding(places);
            if (way == null) continue;
            JsonObject other = route(way.getPath(), way.getCost(), paths.get(0));
            // Whether it goes somewhere the fastest does not, or walks all the way, and somewhere no route offered does
            other.addProperty("differs", isNew(way, fastest));
            other.addProperty("unoffered", isNew(way, offered)
                && !(way.getPlaces().isEmpty() && paths.stream().anyMatch(path -> OtherWayOracle.places(path).isEmpty())));
            others.add(other);
        }
        row.add("otherWays", others);
        for (int i = 1; i < paths.size(); i++) {
            if (paths.get(i).get(paths.get(i).size() - 1).getPackedPosition()
                != paths.get(0).get(paths.get(0).size() - 1).getPackedPosition()) continue;
            routes.get(i).getAsJsonObject().addProperty("ownBest", oracle.onlyJourneysOf(paths.get(i)).getCost());
        }
    }

    private static boolean isNew(OtherWayOracle.Way way, List<Integer> places) {
        return way.getPlaces().isEmpty() || way.getPlaces().stream().anyMatch(place -> !OtherWayOracle.near(places, place));
    }

    private static JsonObject route(List<PathStep> path, int cost, List<PathStep> fastest) {
        JsonObject route = new JsonObject();
        route.addProperty("cost", cost);
        Set<Integer> shared = fastest.stream().map(PathStep::getPackedPosition).collect(Collectors.toSet());
        route.addProperty("tiles", path.size());
        route.addProperty("sharedTiles", path.stream().filter(step -> shared.contains(step.getPackedPosition())).count());
        JsonArray journeys = new JsonArray();
        Set<Transport> taken = Collections.newSetFromMap(new IdentityHashMap<>());
        taken.addAll(AlternativeRoutes.journeys(path));
        for (PathStep step : path) {
            Transport transport = step.getTransport();
            if (transport == null || !taken.contains(transport)) continue;
            JsonObject journey = new JsonObject();
            journey.addProperty("label", label(transport));
            journey.addProperty("banked", step.getBankVisitState() == BankVisitState.BANKED);
            JsonArray to = new JsonArray();
            to.add(WorldPointUtil.unpackWorldX(transport.getDestination()));
            to.add(WorldPointUtil.unpackWorldY(transport.getDestination()));
            to.add(WorldPointUtil.unpackWorldPlane(transport.getDestination()));
            journey.add("to", to);
            journeys.add(journey);
        }
        route.add("journeys", journeys);
        return route;
    }

    private static String label(Transport transport) {
        if (transport.getDisplayInfo() != null && !transport.getDisplayInfo().isEmpty()) return transport.getDisplayInfo();
        return transport.getObjectInfo() == null || transport.getObjectInfo().isEmpty()
            ? transport.getType().name() : transport.getObjectInfo();
    }
}
