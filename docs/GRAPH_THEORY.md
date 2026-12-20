# Graph theory with NEXUS

A **graph** describes a collection of things and the relationships between them. Each thing is a **vertex** (also called a node). Each relationship is an **edge**. In the shop fixture, `checkout.py` and `payment.py` are vertices. The import from checkout to payment is an edge.

```mermaid
flowchart LR
    A["main.py"] --> B["checkout.py"]
    B --> C["payment.py"]
    C --> D["database.py"]
    E["isolated.py"]
```

The dependency graph is **directed**. An arrow from checkout to payment says checkout imports payment. An **undirected** graph has symmetric connections and would show only that the files are related. A **weighted** graph associates a cost with an edge, such as latency or distance. NEXUS paths are unweighted and count hops. Source observations are evidence, so two identical imports still form one logical edge.

## Represent a graph in Python

An **adjacency list** maps each vertex to its neighbors. On this simple path it might look like:

```python
forward = {"main": {"checkout"}, "checkout": {"payment"},
           "payment": {"database"}, "database": set()}
reverse = {"main": set(), "checkout": {"main"},
           "payment": {"checkout"}, "database": {"payment"}}
```

The actual [DirectedGraph](../nexus/graph/directed_graph.py) uses dictionaries of sets. When it adds a new endpoint pair it updates both directions.

```python
self._forward[source].add(target)
self._reverse[target].add(source)
```

An **adjacency matrix** instead reserves a cell for each possible ordered pair. Here most cells would contain zero.

| From / to | main | checkout | payment | database |
| --- | ---: | ---: | ---: | ---: |
| main | 0 | 1 | 0 | 0 |
| checkout | 0 | 0 | 1 | 0 |
| payment | 0 | 0 | 0 | 1 |
| database | 0 | 0 | 0 | 0 |

A matrix requires O(V²) cells. NEXUS uses O(V + E + K) graph storage for V vertices, E logical edges, and K evidence locations, excluding identifier string lengths. It stores each available relationship kind once per endpoint pair.

## Degrees, components and cycles

- **In-degree** counts distinct incoming neighbors. In the shop sample, database has in-degree 2 from users and payment.
- **Out-degree** counts distinct outgoing neighbors. Checkout imports payment, auth and notifications, so its out-degree is 3.
- A **weak component** connects vertices when you ignore arrow direction. An isolated vertex is a component by itself. The sample has four weak components.
- In a **strongly connected component (SCC)** every member can reach every other member following arrows. Checkout can reach payment but payment cannot reach checkout, so these are separate SCCs.
- A **cycle** follows arrows and returns to its starting point. A self-loop is the shortest possible cycle. The sample has a two-module cycle separate from the checkout application.
- A **directed acyclic graph (DAG)** has no directed cycles. The checkout component is a DAG. Its dependencies can be ordered before their importers.

An SCC says which vertices can reach one another. A representative cycle shows one actual loop through some of those vertices. The two are different because one component can contain multiple overlapping loops.

## Operation costs

These costs assume expected dictionary and set performance and ignore individual string lengths. For sorted operations, comparison costs depend on identifier length.

| Operation | Cost |
| --- | --- |
| Add/check vertex, check edge, add edge/evidence, read counts or degree | Expected O(1) per item |
| Unsorted / sorted neighbor iteration | O(d) / O(d log d) for degree d |
| Sorted node iteration | O(V log V) |
| Sorted edge iteration | O(E log E) plus sorting evidence within emitted edges |
| Get evidence for one logical edge | O(k log k) for k observations |
| Induced subgraph | O(S log S + sum of out-degrees of selected nodes + copied edges and evidence) |

In a multirelationship projection, two edge kinds may share endpoints. Degree and density count the endpoint pair once. A self-loop adds one to each degree and is excluded from density. Density divides distinct non-loop ordered pairs by V(V−1) and is zero for fewer than two vertices. The reported average and maximum degree use total in-degree plus out-degree.
