# Data structures and algorithms in NEXUS

| Concept | Where it appears | What to observe |
| --- | --- | --- |
| Lists | `scanner.py`, `files.append(item)` | A list holds ordered metadata records that the report can iterate. |
| Dictionaries | `scanner.py`, `by_language[item.language]` | A dictionary maps a language key to its running counters. |
| Sets | `constants.py`, `DEFAULT_EXCLUSIONS` | A frozen set supports efficient membership checks and prevents accidental mutation. |
| Trees | `tree_builder.py`, `children[parent]` | Each directory is a parent and its direct entries are children. |
| Stacks | `scanner.py`, `pending.append(path)` and `pending.pop()` | The last pending directory added is the first one processed. |
| Depth-first search | `scanner.py`, `while pending` | The scanner explores the last discovered pending branch before returning to earlier siblings. |
| Recursion and iteration | `tree_builder.py`, `stack.append(...)` | Recursive traversal would let Python remember the parent frame. The code stores that state explicitly to handle deep trees. |
| Hashing | `duplicate_detector.py`, `digest.update(chunk)` | Equal file contents produce the same digest. Feed chunks to avoid allocating storage for the whole file. |
| Sorting | `tree_builder.py`, `siblings.sort(...)` | A case-folded sort key makes siblings alphabetical, with original casing settling ties. |
| Time complexity | `scanner.py`, `files.sort(...)` and `heapq.nsmallest(10, ...)` | Sorting all files is O(F log F). Finding ten largest entries with a bounded heap is O(F log 10). |
| Space complexity | `file_analyzer.py`, `stream.read(CHUNK_SIZE)` | Line counting keeps only a chunk and the state of a partial line, so buffers stay bounded even when a line spans chunks. |

## Size-first duplicate detection

For F scanned files, grouping by size takes O(F) expected dictionary operations and O(F) extra references. Empty files and unique-size files never reach hashing. If candidate files contain B bytes altogether, hashing takes O(B) time and O(1) working buffer space per file because chunk size is fixed. Digest buckets and results take up to O(F) space. Sorting group members and group output adds O(F log F) worst-case time in terms of path comparisons.

A size match alone is inconclusive. For example, `ab` and `xy` both have size 2. The duplicate test includes distinct equal-size files to exercise the digest step. The recoverable estimate multiplies the group size by the number of copies beyond the first.

## Phase 2 examples

- The AST is a tree. `SymbolExtractor.walk()` explores it with a stack of `(node, scope)` pairs. The scope travels with each entry and remains available when the node is popped.
- `QualityAnalyzer.seen_imports` uses a dictionary from scope IDs to sets of import signatures. Checking a repeated whole statement uses expected constant-time set membership, apart from hashing its signature.
- `SymbolIndex` sorts symbols once and maps each exact name to a list. Repeated names sit in the same bucket. Exact lookup is expected O(1) plus key hashing and output, while substring search examines each candidate name.
- Cyclomatic complexity describes branch structure. Big-O describes growth with input size. Follow the [worked AST example](AST_EXPLAINED.md) and the [manual complexity dry runs](COMPLEXITY_EXPLAINED.md).

## Phase 3 examples

- Dictionaries of sets implement sparse forward and reverse adjacency, so checking a neighbor does not require searching the full graph.
- A `deque` supports FIFO breadth-first search. An explicit list of neighbor iterators acts as a LIFO depth-first stack and records finishing order.
- Kosaraju combines finish order and reverse traversal to find strongly connected components. Kahn uses a min-heap of nodes with no remaining dependencies to produce a reproducible ordering.
- Impact stores predecessor and distance maps. Path explanations are reconstructed on demand. See the [worked graph algorithms](GRAPH_ALGORITHMS.md).

## Whole-scan costs

For F files, D included directories and T analyzed text bytes, traversal and reading cost roughly O(F + D + T), plus sorting and visits to excluded or skipped entries. The scanner retains O(F + D + W) records and paths for W warnings, with actual memory also depending on path lengths. The pending stack can be large in a wide directory. Tree rendering adds a temporary index and work proportional to the emitted lines and their indentation. Try the fixture scan with and without the tree, then inspect how the metadata count stays the same.
