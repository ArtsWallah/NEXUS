"""Check the public CLI and both report schemas on bundled fixtures."""
import json
import subprocess
import sys


def cli(*args: str) -> bytes:
    flags = ["-S"] if sys.flags.no_site else []
    return subprocess.check_output([sys.executable, *flags, "-m", "nexus", *args])


def main() -> None:
    help_text = cli("--help")
    assert all(command in help_text for command in (b"scan", b"analyze", b"search"))
    scan = json.loads(cli("scan", "examples/sample_repo", "--duplicates", "--json"))
    assert scan["schema_version"] == 1 and scan["stats"]["total_files"] == 5
    assert scan["redundant_copies"] == 1

    sample = "examples/analysis_sample"
    analysis = json.loads(cli("analyze", sample, "--json"))
    assert analysis["report_kind"] == "python_analysis" and analysis["schema_version"] == 1
    assert analysis["summary"]["analyzed"] == 4 and analysis["summary"]["findings"] == 10
    search = json.loads(cli("search", sample, "--name", "Calculator", "--type", "class", "--json"))
    assert search["report_kind"] == "symbol_search" and search["matched"] == 1
    graph_sample = "examples/graph_sample"
    graph = json.loads(cli("graph", graph_sample, "--json"))
    assert graph["report_kind"] == "knowledge_graph" and graph["schema_version"] == 1
    assert graph["metrics"]["nodes"] == 13 and len(graph["cycles"]) == 1
    impact = json.loads(cli("impact", graph_sample, "--file", "shop/database.py", "--json"))
    assert impact["report_kind"] == "change_impact" and impact["impact"]["total"] == 5
    path = json.loads(cli("path", graph_sample, "--source", "main.py", "--target",
                          "shop/database.py", "--json"))
    assert path["report_kind"] == "dependency_path" and path["shortest_path"]["distance"] == 3
    print("NEXUS CLI and JSON smoke checks passed.")


if __name__ == "__main__":
    main()
