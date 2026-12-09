package shortestpath.pathfinder.sailing;

import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.util.*;
import java.util.concurrent.*;
import shortestpath.WorldPointUtil;
import shortestpath.pathfinder.CollisionMap;
import shortestpath.sailing.BoatSpeed;

/**
 * Builds the sailing layer's {@link SeaFlags#NEARBY} entry: for each patch of sea {@link SeaFlags#PATCH} tiles a side
 * and each boat kind, the {@link SeaFlags#NEARBY_MOORINGS} moorings a boat of the kind with every part reaches
 * quickest from some tile of the patch. Each mooring's times come from one {@link SeaFlood} from its cast-off tiles at
 * the fastest hull speed; steps cost the same both ways, so they are the times to the mooring too.
 */
final class NearbyMooringsBuilder
{
	private NearbyMooringsBuilder()
	{
	}

	/** The entry for {@code sea}'s tiles, sailed on {@code flags}. */
	static byte[] build(CollisionMap map, SeaFlags flags, Collection<Integer> sea, List<SailingMooring> moorings, int threads)
		throws Exception
	{
		int[] tiles = sea.stream().mapToInt(Integer::intValue).toArray();
		// Each tile's patch, numbered in order of the patch keys
		SortedMap<Integer, Integer> numbers = new TreeMap<>();
		for (int tile : tiles) numbers.put(patch(tile), 0);
		int count = 0;
		for (Map.Entry<Integer, Integer> number : numbers.entrySet()) number.setValue(count++);
		int[] patchOf = new int[tiles.length];
		for (int i = 0; i < tiles.length; i++) patchOf[i] = numbers.get(patch(tiles[i]));
		SailingVessel.Kind[] kinds = SailingVessel.Kind.values();
		int size = moorings.stream().mapToInt(SailingMooring::id).max().orElse(-1) + 1;
		// Per kind, each patch's least ticks to each mooring, at patch * size + id
		int[][] least = new int[kinds.length][count * size];
		for (int[] row : least) Arrays.fill(row, SeaFlood.UNREACHED);
		ExecutorService pool = Executors.newFixedThreadPool(threads);
		try
		{
			List<Future<?>> tasks = new ArrayList<>();
			for (SailingVessel.Kind kind : kinds)
			{
				SailingVessel boat = SailingVessel.of(kind, BoatSpeed.FASTEST).fullyFitted();
				for (SailingMooring mooring : moorings)
				{
					if (!mooring.fits(boat)) continue;
					// Each task writes only its own mooring's places
					tasks.add(pool.submit(() ->
					{
						SeaFlood flood = SeaFlood.from(map, flags, boat, flags.castOff(mooring, boat));
						int[] row = least[kind.ordinal()];
						for (int i = 0; i < tiles.length; i++)
						{
							int at = flood.at(tiles[i]), place = patchOf[i] * size + mooring.id();
							if (at < row[place]) row[place] = at;
						}
						return null;
					}));
				}
			}
			for (Future<?> task : tasks) task.get();
		}
		finally
		{
			pool.shutdownNow();
		}
		ByteArrayOutputStream bytes = new ByteArrayOutputStream();
		DataOutputStream out = new DataOutputStream(bytes);
		out.writeInt(count);
		for (Map.Entry<Integer, Integer> number : numbers.entrySet())
		{
			out.writeShort(number.getKey() >>> 16);
			out.writeShort(number.getKey() & 0xFFFF);
			for (SailingVessel.Kind kind : kinds)
			{
				int[] row = least[kind.ordinal()];
				int base = number.getValue() * size;
				Integer[] ids = new Integer[size];
				for (int id = 0; id < size; id++) ids[id] = id;
				Arrays.sort(ids, Comparator.comparingInt((Integer id) -> row[base + id]).thenComparingInt(id -> id));
				for (int k = 0; k < SeaFlags.NEARBY_MOORINGS; k++)
				{
					boolean listed = k < size && row[base + ids[k]] != SeaFlood.UNREACHED;
					out.writeByte(listed ? ids[k] + 1 : 0);
				}
			}
		}
		out.flush();
		return bytes.toByteArray();
	}

	// The key of tile's patch, as SeaFlags looks it up
	private static int patch(int tile)
	{
		return WorldPointUtil.unpackWorldX(tile) / SeaFlags.PATCH << 16 | WorldPointUtil.unpackWorldY(tile) / SeaFlags.PATCH;
	}
}
