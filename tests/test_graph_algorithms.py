"""Verify graph invariants and algorithms against small reference cases."""
import random
import unittest

from nexus.graph.cycle_detector import cycles, dependency_order, maximum_inheritance_depth, strongly_connected
from nexus.graph.directed_graph import DirectedGraph
from nexus.graph.impact_analyzer import ImpactAnalyzer, shortest_path
from nexus.graph.metrics import measure
from nexus.graph.traversal import bfs, dfs
from nexus.models.graph import EdgeEvidence, GraphNode


def fixture(nodes=(), edges=()):
    graph = DirectedGraph()
    for node in nodes:
        graph.add_node(GraphNode(node, node))
    for source, target in edges:
        graph.add_edge(source, target)
    return graph


class GraphAlgorithmsTests(unittest.TestCase):
    def test_empty_single_and_loop(self):
        graph = fixture()
        self.assertEqual((measure(graph).nodes, measure(graph).weak_components), (0, 0))
        self.assertEqual(strongly_connected(graph), [])
        self.assertTrue(dependency_order(graph).complete)
        self.assertIsNone(maximum_inheritance_depth(graph))
        self.assertRaises(ValueError, bfs, graph, "missing")
        graph.add_node(GraphNode("a", "a"))
        self.assertEqual(measure(graph).isolated, ["a"])
        self.assertEqual(maximum_inheritance_depth(graph), 0)
        graph.add_edge("a", "a")
        self.assertEqual((measure(graph).density, measure(graph).maximum_degree), (0, 2))
        self.assertEqual(cycles(graph)[0].path, ["a", "a"])
        self.assertIsNone(maximum_inheritance_depth(graph))

    def test_edge_dedup_evidence_and_induced_subgraph(self):
        graph = fixture("abc", [("a", "b"), ("b", "c")])
        site = EdgeEvidence("entry.py", 2)
        graph.add_edge("a", "b", evidence=site)
        graph.add_edge("a", "b", evidence=site)
        graph.add_edge("a", "b", evidence=EdgeEvidence("entry.py", 1))
        graph.add_edge("a", "b", "CALLS")
        self.assertEqual(graph.edge_count, 3)
        self.assertEqual(graph.incoming("b"), ("a",))
        self.assertEqual(graph.outgoing("a"), ("b",))
        self.assertEqual([item.line for item in graph.evidence("a", "b", "IMPORTS")], [1, 2])
        induced = graph.subgraph(["b", "a"])
        self.assertEqual((induced.node_count, induced.edge_count), (2, 2))
        self.assertEqual(induced.evidence("a", "b", "IMPORTS"), graph.evidence("a", "b", "IMPORTS"))
        with self.assertRaises(ValueError):
            graph.add_edge("a", "missing")

    def test_diamond_paths_depth_and_impact(self):
        graph = fixture("abcde", [("a", "c"), ("a", "b"), ("b", "d"), ("c", "d")])
        self.assertEqual(bfs(graph, "a").order, ["a", "b", "c", "d"])
        self.assertEqual(bfs(graph, "a").distance, {"a": 0, "b": 1, "c": 1, "d": 2})
        self.assertEqual(bfs(graph, "d", reverse=True).distance["a"], 2)
        self.assertEqual(bfs(graph, "a", max_depth=1).order, ["a", "b", "c"])
        self.assertEqual(shortest_path(graph, "a", "d").path, ["a", "b", "d"])
        reverse = shortest_path(graph, "d", "a", reverse=True)
        self.assertEqual(reverse.path, ["d", "b", "a"])
        self.assertEqual([(edge.source, edge.target) for edge in reverse.evidence], [("b", "d"), ("a", "b")])
        self.assertEqual(shortest_path(graph, "a", "a").distance, 0)
        self.assertIsNone(shortest_path(graph, "a", "e").path)
        with self.assertRaises(ValueError):
            shortest_path(graph, "a", "missing")
        impact = ImpactAnalyzer().analyze(graph, "d")
        self.assertEqual((impact.direct, impact.indirect, impact.total), (["b", "c"], ["a"], 3))
        self.assertEqual(impact.percent_affected, 60)
        self.assertEqual(impact.path_to("a"), ["a", "b", "d"])
        self.assertEqual(ImpactAnalyzer().analyze(graph, "d", max_depth=0).total, 0)
        graph.add_edge("d", "a")
        self.assertNotIn("d", ImpactAnalyzer().analyze(graph, "d").distances)

    def test_dfs_cycles_topology_and_metrics(self):
        graph = fixture("abcdefgh", [("a", "b"), ("b", "c"), ("c", "a"), ("c", "b"),
                                       ("d", "e"), ("e", "d"), ("f", "f"), ("g", "b")])
        forest = dfs(graph)
        self.assertEqual(set(forest.discovered), set("abcdefgh"))
        self.assertLess(forest.finished.index("c"), forest.finished.index("a"))
        self.assertEqual(dfs(graph, ["b"], reverse=True).discovered, ["b", "a", "c", "g"])
        self.assertEqual([item.members for item in cycles(graph)], [list("abc"), list("de"), ["f"]])
        for component in cycles(graph):
            self.assertEqual(component.path[0], component.path[-1])
            self.assertTrue(all(graph.has_edge(a, b) for a, b in zip(component.path, component.path[1:])))
        topology = dependency_order(graph)
        self.assertFalse(topology.complete)
        self.assertEqual(topology.order, ["h"])
        self.assertEqual(topology.blocked, list("abcdefg"))
        measures = measure(graph)
        self.assertEqual((measures.weak_components, measures.strong_components), (4, 5))
        self.assertAlmostEqual(measures.density, 7 / 56)
        acyclic = fixture("abcd", [("a", "b"), ("a", "c"), ("b", "d")])
        order = dependency_order(acyclic).order
        self.assertTrue(all(order.index(edge.target) < order.index(edge.source) for edge in acyclic.edges()))
        self.assertEqual(maximum_inheritance_depth(acyclic), 2)

    def test_deep_iterative_chain(self):
        nodes = [f"n{index:05d}" for index in range(5001)]
        graph = fixture(nodes, zip(nodes, nodes[1:]))
        self.assertEqual(bfs(graph, nodes[0]).distance[nodes[-1]], 5000)
        self.assertEqual(len(dfs(graph).finished), 5001)
        self.assertEqual(len(strongly_connected(graph)), 5001)
        self.assertEqual(dependency_order(graph).order, list(reversed(nodes)))

    def test_components_against_independent_transitive_closure(self):
        rng = random.Random(190)
        nodes = list("abcdef")
        for _ in range(15):
            edges = [(a, b) for a in nodes for b in nodes if rng.random() < 0.24]
            reach = {(a, a) for a in nodes} | set(edges)
            for middle in nodes:
                for a in nodes:
                    for b in nodes:
                        if (a, middle) in reach and (middle, b) in reach:
                            reach.add((a, b))
            expected = {tuple(b for b in nodes if (a, b) in reach and (b, a) in reach) for a in nodes}
            actual = strongly_connected(fixture(nodes, edges))
            self.assertEqual({tuple(group) for group in actual}, expected)
