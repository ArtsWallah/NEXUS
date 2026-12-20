# Graph algorithms with the shop fixture

The arrows mean **importer → imported module**. Keep that direction in mind when following the examples.

## BFS and shortest paths

Breadth-first search visits one distance layer at a time. [traversal.py](../nexus/graph/traversal.py) uses `deque` for O(1) removal from the front. Removing index zero from a list shifts every remaining item. BFS marks a neighbor when enqueuing it, so a diamond or cycle will only enqueue each node once.

For a short dry run, follow the fixture path main → checkout → payment → database and ignore checkout’s other outgoing edges.

| Action | Current | Queue afterward | Visited or queued | New distances |
| --- | --- | --- | --- | --- |
| Start | — | main | main | main 0 |
| First pop | main | checkout | main, checkout | checkout 1 |
| Second pop | checkout | payment | main, checkout, payment | payment 2 |
| Third pop | payment | database | all four | database 3 |
| Finish | database | empty | all four | — |

A parent map stores one predecessor for each discovery. To reconstruct a path to database, walk parents from database back to main and reverse the result. Alphabetical identifier order breaks shortest-path ties. No destination discovered means no path was observed. An unweighted shortest path from a node to itself contains one vertex and zero edges.

## Reverse graph traversal and impact

For change impact, leave the stored edges alone and traverse incoming neighbors. When database changes, the true sample first discovers payment and users at distance 1. Their incoming neighbors are checkout and auth at distance 2. Checkout leads to main at distance 3. The changed node stays in the visited set, but the result excludes it even when a cycle leads back to it.

This is potential impact within observed imports. A reported path is a chain of source relationships, not a prediction of runtime breakage. The distance map and predecessor map take linear space. The CLI reconstructs explanations only for the requested terminal rows.

## Iterative DFS

Depth-first search continues down one branch until it runs out of unvisited children. NEXUS holds one frame containing a vertex and its neighbor iterator for each active call.

| Event | Current | Stack bottom → top | Discovered |
| --- | --- | --- | --- |
| Push root | main | main | main |
| Follow child | checkout | main, checkout | main, checkout |
| Follow child | payment | main, checkout, payment | main, checkout, payment |
| Follow child | database | main, checkout, payment, database | all four |
| Finish leaf | database | main, checkout, payment | all four |
| Finish payment | payment | main, checkout | all four |
| Finish checkout and main | main | empty | all four |

Finishing occurs as frames are removed. A DFS forest starts again at each undiscovered vertex, including isolated ones. The iterative approach handles the 5,001-vertex test chain without Python recursion.

## Kosaraju and strongly connected components

1. Run DFS on the original graph and remember finish order.
2. Process vertices in reverse finish order, this time following reverse edges.
3. Each new reverse traversal yields one SCC.

In the fixture, starting at `cycle_a` discovers `cycle_b`, then finishes `cycle_b` before `cycle_a`. Starting the second pass at `cycle_a` reaches `cycle_b` along the reverse edge and extracts one two-vertex SCC. A singleton is cyclic only if it has a self-loop.

To obtain one real loop in a cyclic component, NEXUS chooses a member, takes a real outgoing neighbor in the component, and uses restricted BFS to find a path back. A larger component need not share one cycle through every member. An import cycle may be harmless, for example when imports are deferred until function calls.

## Kahn ordering

For the importer-to-imported convention, start with vertices of **out-degree zero**. Those modules have no remaining prerequisites. Remove a ready module, walk its incoming neighbors, decrement their pending prerequisite counts, and enqueue any importer whose count reaches zero. A min-heap breaks ties by identifier.

On the chain, the ready sequence is database, payment, checkout, main. If some vertices remain blocked, NEXUS reports a partial order and cyclic components. A blocked vertex can be outside a cycle if it imports a module in the cycle. The order describes observed dependencies and does not simulate Python initialization or conditional imports.

## Complexity

- Scanning adjacency during BFS or DFS is O(V + E) over the visited subgraph. BFS uses O(V) working memory. Unsorted DFS uses O(V) working memory. Deterministic sorting adds O(sum of d log d) for visited neighbor sets plus root sorting for an entire DFS forest. Ordered DFS can temporarily retain sorted neighbors along its active path.
- Kosaraju’s two traversal passes are O(V + E) with O(V) working state. Sorting members/components and choosing an evidence-bearing representative loop add output-ordering and traversal work.
- Impact and shortest paths use BFS. Extracting one explanation takes O(path length), plus emitted evidence for the shortest path.
- Kahn’s heap version uses O(E + V log V) time and O(V) auxiliary storage.
- No algorithm enumerates all paths or runs all-pairs graph analysis.
