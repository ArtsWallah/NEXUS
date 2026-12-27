# Phase 3 exercises

Work in temporary copies of the shop example when adding imports. Predict the result before running the CLI.

## Beginner

1. Draw the four-node main-to-database path. **Hint:** arrows point from importer to imported module.
2. Count checkout’s outgoing dependencies. **Hint:** inspect its three import statements.
3. Find an isolated module. **Hint:** run the dependency metrics and inspect the JSON `isolated` list.
4. Identify the cycle. **Hint:** use `--cycles` and look at evidence paths.
5. Compare a DOT export to a Mermaid export. **Hint:** find the generated node IDs and edge labels.

## Intermediate

6. Calculate impact distances from database. **Hint:** traverse incoming neighbors level by level.
7. Trace BFS on a diamond. **Hint:** mark a common child when it first enters the queue.
8. Predict the effect of adding `import shop.cycle_a` to main. **Hint:** does any path go back to main?
9. Add a parameter named `payment` to a scratch copy of checkout. **Hint:** compare call sites before and after adding it.
10. Find the dependency-first order of main, checkout, payment and database. **Hint:** start with zero outgoing edges.

## Advanced

11. Add a second independent cycle. **Hint:** test SCC membership separately from representative paths.
12. Compare labels that collide across two source roots. **Hint:** create both `tool.py` and `src/tool.py`.
13. Export an induced graph for main and checkout. **Hint:** pass `--subgraph` twice.
14. Compare BFS and impact times on a hub graph. **Hint:** flip which side of its arrows you start on.
15. Introduce a local alias with the same name as an imported symbol inside a function. **Hint:** inspect unresolved evidence and scope rather than only the call type.

## Solutions

1. Main imports checkout, checkout imports payment, and payment imports database.
2. Three distinct module neighbors. Importing a dependency twice would retain extra evidence and keep this degree unchanged.
3. `shop/isolated.py` and `shop/__init__.py` are isolated in the dependency projection.
4. `shop/cycle_a.py → shop/cycle_b.py → shop/cycle_a.py`. The evidence points to the imports inside the two functions.
5. DOT declares a directed graph and uses `n0 -> n1`. Mermaid declares a flowchart and uses `n0 -->|IMPORTS| n1`.
6. Payment and users are at 1, checkout and auth at 2, and main at 3.
7. In A→B, A→C, B→D, C→D, B queues D first in alphabetical order. C sees D is already discovered.
8. Main remains its own SCC because the cycle cannot reach main. Main becomes blocked in dependency-first ordering because it imports a cyclic component.
9. The parameter shadows the module alias. `payment.process` stays visible as an unresolved observation and loses its inferred edge.
10. Database, payment, checkout, main for the selected chain.
11. Expect two SCCs with a closed representative path in each. Assert that every consecutive pair is an actual edge.
12. Both map to `tool`. `import tool` is ambiguous and the dependency projection keeps the candidates without choosing one.
13. Run `--export json --subgraph main.py --subgraph shop/checkout.py`. Only the import from main to checkout survives.
14. In the benchmark, most nodes point toward the hub. A forward BFS from one leaf visits two vertices. Reverse impact from the hub reaches every leaf.
15. Add a local definition or assignment with the imported name. The reported blocker or ambiguity depends on whether the new binding is an assignment or a competing definition.

## Interview questions

- Why does marking on enqueue avoid duplicates? A shared neighbor is already marked when a second path reaches it.
- Why can a shortest directed path fail in reverse? Reversing the query changes allowed edges unless you explicitly use the reverse index.
- What separates weak connectivity from strong connectivity? Weak connectivity ignores direction. Strong connectivity requires directed reachability both ways.
- Why does a self-loop block Kahn ordering? The node continues to depend on itself, so it never becomes eligible.
- How does NEXUS keep impact storage linear? It records one predecessor and distance per visited vertex, then reconstructs selected explanations.
- Why does one representative loop not describe the entire SCC? An SCC can include vertices spread across overlapping cycles.

## LeetCode practice

- Reachability and visited sets. [1971 · Find if Path Exists in Graph](https://leetcode.com/problems/find-if-path-exists-in-graph/)
- Cycle detection for a prerequisite graph. [207 · Course Schedule](https://leetcode.com/problems/course-schedule/)
- Recover a topological order. [210 · Course Schedule II](https://leetcode.com/problems/course-schedule-ii/)
- Work backward from terminal vertices. [802 · Find Eventual Safe States](https://leetcode.com/problems/find-eventual-safe-states/)
