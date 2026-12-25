"""Exercise the local API boundary, snapshots, and real engine workflows."""
import importlib.util
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

if any(importlib.util.find_spec(name) is None for name in ("fastapi", "pydantic", "httpx", "uvicorn")):
    raise unittest.SkipTest("Install the optional backend and backend-test extras to run API tests.")

from fastapi.testclient import TestClient

from nexus import __version__
from nexus.api.config import Settings
from nexus.api.main import create_app
from nexus.api.schemas import ApiErrorView, ProjectView, SnapshotInfo
from nexus.core.scanner import RepositoryScanner

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "graph_sample"
ROOT = "/api/v1"


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="nexus api ")
        self.addCleanup(temp.cleanup)
        self.workspace = (Path(temp.name) / "workspace")
        self.workspace.mkdir()
        self.workspace = self.workspace.resolve()
        self.outside = Path(temp.name).resolve() / "outside"
        self.outside.mkdir()
        self.project = self.workspace / "sample"
        shutil.copytree(SAMPLE, self.project, ignore=shutil.ignore_patterns("__pycache__"))
        self.client = self.make_client()

    def make_client(self, **settings):
        client = TestClient(create_app(Settings(workspace_roots=(self.workspace,), **settings)),
                            base_url="http://localhost", client=("127.0.0.1", 4040))
        self.addCleanup(client.close)
        return client

    def assert_error(self, response, status, code=None):
        self.assertEqual(response.status_code, status, response.text)
        error = ApiErrorView.model_validate(response.json())
        self.assertEqual(error.request_id, response.headers["x-request-id"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        if code is not None:
            self.assertEqual(error.code, code)
        return error

    def register(self, client=None, path="sample"):
        client = self.client if client is None else client
        response = client.post(ROOT + "/projects", json={"name": "Store", "path": path})
        self.assertEqual(response.status_code, 201, response.text)
        view = ProjectView.model_validate(response.json())
        self.assertIsInstance(view.id, UUID)
        return ROOT + "/projects/" + str(view.id)

    def data(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        SnapshotInfo.model_validate(payload["snapshot"])
        self.assertEqual(payload["snapshot"]["freshness"], "snapshot")
        return payload["data"]

    def test_health_version_and_openapi(self):
        self.assertEqual(self.client.get(ROOT + "/health").json(),
                         {"status": "ok", "workspaces_configured": 1})
        self.assertEqual(self.client.get(ROOT + "/version").json()["nexus_version"], __version__)
        schema = self.client.get("/openapi.json").json()
        self.assertEqual(schema["info"]["version"], __version__)
        self.assertIn(f"{ROOT}/projects/{{project_id}}/graph/path", schema["paths"])
        self.assertIn("SwaggerUIBundle", self.client.get("/docs").text)
        self.assertIn("<redoc", self.client.get("/redoc").text)

    def test_project_registration_listing_duplicate_and_removal(self):
        url = self.register()
        project = self.client.get(url).json()
        self.assertEqual(project["path"], "sample")
        self.assertNotIn(str(self.workspace).replace("\\", "/"), str(project))
        listing = self.client.get(ROOT + "/projects?limit=1").json()
        self.assertEqual((listing["total"], listing["items"]), (1, [project]))
        self.assert_error(self.client.post(ROOT + "/projects", json={"name": "Other", "path": "sample"}),
                          409, "project_exists")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertTrue((self.project / "main.py").is_file())
        self.assert_error(self.client.get(url), 404, "project_not_found")
        self.assert_error(self.client.get(ROOT + "/projects/not-a-uuid"), 422, "validation_error")

    def test_deny_unconfigured_and_unsupported_paths(self):
        empty = TestClient(create_app(Settings()), base_url="http://localhost",
                           client=("127.0.0.1", 4040))
        self.addCleanup(empty.close)
        self.assert_error(empty.post(ROOT + "/projects", json={"name": "Test", "path": "."}),
                          400, "workspace_not_configured")
        for path in ("../outside", "sample/../outside", r"..\outside", str(self.outside),
                     "C:outside", "//server/share", "sample/aux.txt", "sample/x:stream"):
            with self.subTest(path=path):
                self.assert_error(self.client.post(ROOT + "/projects", json={"name": "Test", "path": path}),
                                  422, "validation_error")
        for path in ("missing", "sample/main.py"):
            self.assert_error(self.client.post(ROOT + "/projects", json={"name": "Test", "path": path}),
                              400, "invalid_project_directory")

    def test_symlink_selection_is_rejected_and_in_tree_link_is_skipped(self):
        link = self.workspace / "alias"
        try:
            link.symlink_to(self.outside, target_is_directory=True)
            (self.project / "linked").symlink_to(self.outside, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Symlink creation unavailable: {type(error).__name__}")
        (self.outside / "secret.py").write_text("SYNTHETIC_SENTINEL = 1", encoding="utf-8")
        self.assert_error(self.client.post(ROOT + "/projects", json={"name": "Link", "path": "alias"}), 400)
        url = self.register()
        self.assertGreater(self.data(self.client.post(url + "/scan"))["warnings"], 0)
        self.assertFalse(any("secret" in x["path"] for x in self.data(self.client.get(url + "/files"))["items"]))

    @unittest.skipUnless(os.name == "nt", "Windows junctions only")
    def test_junction_replacement_is_rejected_before_refresh(self):
        url = self.register()
        self.data(self.client.post(url + "/scan"))
        alternate = self.workspace / "original"
        self.project.rename(alternate)
        created = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J",
                                  str(self.project), str(self.outside)], capture_output=True)
        if created.returncode:
            self.skipTest("Junction creation unavailable")
        try:
            self.assert_error(self.client.post(url + "/analyze"), 400, "invalid_project_directory")
            self.assert_error(self.client.get(url + "/scan/summary"), 400, "invalid_project_directory")
        finally:
            self.project.rmdir()

    def test_scan_languages_and_pagination(self):
        url = self.register()
        self.assert_error(self.client.get(url + "/languages"), 409, "missing_snapshot")
        summary = self.data(self.client.post(url + "/scan"))
        self.assertEqual(summary["total_files"], 14)
        self.assertEqual(self.data(self.client.get(url + "/scan/summary")), summary)
        language = next(item for item in self.data(self.client.get(url + "/languages"))["items"]
                        if item["language"] == "Python")
        self.assertEqual(language["file_count"], 13)
        first = self.data(self.client.get(url + "/files?offset=1&limit=2"))
        self.assertEqual((first["total"], first["next_offset"], len(first["items"])), (14, 3, 2))
        self.assert_error(self.client.get(url + "/files?limit=201"), 422, "pagination_limit")
        self.assert_error(self.client.get(url + "/files?offset=-1"), 422, "validation_error")
        self.assertEqual(self.data(self.client.get(url + "/files?offset=500"))["items"], [])

    def test_analysis_report_collections_and_search(self):
        url = self.register()
        summary = self.data(self.client.post(url + "/analyze"))
        self.assertEqual((summary["analyzed"], summary["classes"], summary["methods"]), (13, 2, 3))
        self.assertEqual(self.data(self.client.get(url + "/analysis/summary")), summary)
        self.assertEqual(self.data(self.client.get(url + "/classes"))["total"], 2)
        self.assertEqual(self.data(self.client.get(url + "/functions"))["total"], 15)
        self.assertEqual(self.data(self.client.get(url + "/imports"))["total"], 12)
        self.assertEqual(self.data(self.client.get(url + "/complexity"))["maximum"], 3)
        self.assertGreater(self.data(self.client.get(url + "/quality"))["total"], 0)
        result = self.data(self.client.get(url + "/symbols/search", params={
            "name": "paymentlogger.em", "partial": True, "qualified": True, "ignore_case": True,
            "type": "method", "file": r"shop\payment.py",
        }))
        self.assertEqual([item["qualified_name"] for item in result["items"]], ["PaymentLogger.emit"])
        self.assert_error(self.client.get(url + "/symbols/search"), 400, "invalid_search")
        self.assert_error(self.client.get(url + "/symbols/search?name=x&type=package"), 422)
        self.assert_error(self.client.get(url + "/quality?severity=critical"), 422)

    def test_graph_routes_match_sample_and_reuse_the_same_analysis(self):
        url = self.register()
        self.assert_error(self.client.post(url + "/graph"), 409, "missing_snapshot")
        self.data(self.client.post(url + "/analyze"))
        with patch("nexus.api.services.AnalysisEngine.analyze", side_effect=AssertionError):
            dependency = self.client.post(url + "/graph")
            stats = self.data(dependency)
            self.assertEqual((stats["nodes"], stats["edges"], stats["cyclic_components"]), (13, 12, 1))
            self.assertEqual(self.client.post(url + "/graph").json(), dependency.json())
            self.assertEqual(self.data(self.client.get(url + "/graph/summary")), stats)
            self.assertEqual(self.data(self.client.get(url + "/graph/nodes"))["total"], 13)
            self.assertEqual(self.data(self.client.get(url + "/graph/edges"))["total"], 12)
            self.assertEqual(self.data(self.client.get(url + "/graph/metrics"))["weak_components"], 4)
            loop = self.data(self.client.get(url + "/graph/cycles"))["items"][0]
            self.assertEqual(loop["path"][0], loop["path"][-1])
            calls = self.data(self.client.post(url + "/graph", json={"type": "calls"}))
            inheritance = self.data(self.client.post(url + "/graph", json={"type": "inheritance"}))
            self.assertEqual(calls["cyclic_components"], 1)
            self.assertEqual(inheritance["maximum_inheritance_depth"], 1)
            self.assertGreater(self.data(self.client.get(url + "/graph/unresolved?type=calls"))["total"], 0)
        self.assert_error(self.client.get(url + "/graph/nodes?type=unknown"), 422)
        self.assert_error(self.client.get(url + "/graph/nodes?limit=51"), 422, "pagination_limit")
        self.assertEqual(dependency.json()["snapshot"]["analysis_revision"], 1)
        self.assertIsNotNone(dependency.json()["snapshot"]["analysis_captured_at"])

    def test_graph_impact_path_and_depth(self):
        url = self.register()
        self.data(self.client.post(url + "/analyze"))
        self.data(self.client.post(url + "/graph"))
        impact = self.data(self.client.get(url + "/graph/impact?file=shop/database.py&limit=1"))
        self.assertEqual((impact["direct"], impact["indirect"], impact["dependents"]["total"]), (2, 3, 5))
        self.assertEqual(impact["dependents"]["items"][0]["distance"], 1)
        bounded = self.data(self.client.get(url + "/graph/impact?file=shop/database.py&depth=1"))
        self.assertEqual(bounded["dependents"]["total"], 2)
        args = "/graph/path?source=main.py&target=shop/database.py"
        path = self.data(self.client.get(url + args))
        self.assertEqual(path["path"], ["module:main.py", "module:shop/checkout.py",
                                       "module:shop/payment.py", "module:shop/database.py"])
        self.assertEqual((path["distance"], len(path["evidence"])), (3, 3))
        self.assertIsNone(self.data(self.client.get(url + args + "&depth=2"))["path"])
        self.assert_error(self.client.get(url + args + "&depth=51"), 413, "option_limit")
        self.assert_error(self.client.get(url + "/graph/path?source=unset&target=main.py"), 404)
        self.assert_error(self.client.get(url + "/graph/impact", params={"file": "../outside"}), 422)

    def test_failed_refresh_and_analysis_refresh_invalidate_derived_results(self):
        client = self.make_client(max_files=14)
        url = self.register(client)
        self.data(client.post(url + "/scan"))
        self.data(client.post(url + "/analyze"))
        self.data(client.post(url + "/graph"))
        old = client.get(url + "/analysis/summary").json()["snapshot"]["revision"]
        (self.project / "main.py").write_text("def changed(): pass", encoding="utf-8")
        cached = client.get(url + "/analysis/summary").json()
        self.assertEqual((cached["snapshot"]["revision"], cached["snapshot"]["freshness"]), (old, "snapshot"))
        refreshed = client.post(url + "/analyze").json()
        self.assertGreater(refreshed["snapshot"]["revision"], old)
        self.assert_error(client.get(url + "/graph/summary"), 409)
        self.data(client.post(url + "/graph"))
        (self.project / "extra.txt").write_text("extra", encoding="utf-8")
        self.assert_error(client.post(url + "/analyze"), 413, "repository_limit")
        self.assert_error(client.get(url + "/analysis/summary"), 409)
        self.assert_error(client.get(url + "/graph/summary"), 409)
        self.assert_error(client.post(url + "/scan"), 413, "repository_limit")
        self.assert_error(client.get(url + "/scan/summary"), 409)

    def test_resource_limits_and_bounded_evidence(self):
        client = self.make_client(max_graph_nodes=2, max_projects=1, max_evidence=1,
                                  max_body_bytes=128, max_text_bytes=100)
        url = self.register(client)
        self.assert_error(client.post(url + "/scan", json={"max_text_bytes": 101}), 413, "option_limit")
        self.data(client.post(url + "/analyze"))
        self.assert_error(client.post(url + "/graph"), 413, "graph_limit")
        self.assert_error(client.get(url + "/graph/summary"), 409)
        self.assert_error(client.post(ROOT + "/projects", json={"name": "Root", "path": "."}),
                          429, "project_capacity")
        self.assert_error(client.post(ROOT + "/projects", content=b"a" * 129),
                          413, "request_limit")
        self.assert_error(client.post(ROOT + "/projects", content=iter((b"a" * 64, b"b" * 65))),
                          413, "request_limit")
        (self.project / "main.py").write_text("import shop.database\nimport shop.database\n", encoding="utf-8")
        client = self.make_client(max_evidence=1, max_cycle_preview=1)
        url = self.register(client)
        self.data(client.post(url + "/analyze"))
        self.data(client.post(url + "/graph"))
        edge = next(item for item in self.data(client.get(url + "/graph/edges"))["items"]
                    if item["source"] == "module:main.py")
        self.assertEqual((len(edge["evidence"]), edge["evidence_total"], edge["evidence_truncated"]),
                         (1, 2, True))
        cycle = self.data(client.get(url + "/graph/cycles"))["items"][0]
        self.assertTrue(cycle["truncated"])
        self.assertEqual(len(cycle["members"]), 1)

    def test_operation_concurrency_and_delete_conflict(self):
        first = self.register()
        second = self.register(path=".")
        started = Event()
        release = Event()
        original_scan = RepositoryScanner.scan

        def held(scanner, *args, **kwargs):
            started.set()
            if not release.wait(8):
                raise RuntimeError("Test did not release scan")
            return original_scan(scanner, *args, **kwargs)

        with patch("nexus.api.services.RepositoryScanner.scan", held):
            with ThreadPoolExecutor(max_workers=1) as executor:
                response = executor.submit(self.client.post, first + "/scan")
                try:
                    self.assertTrue(started.wait(6))
                    self.assert_error(self.client.post(first + "/scan"), 409, "project_busy")
                    self.assert_error(self.client.delete(first), 409, "project_busy")
                    self.assert_error(self.client.post(second + "/scan"), 429, "operation_capacity")
                    self.assertEqual(self.client.get(ROOT + "/health").status_code, 200)
                finally:
                    release.set()
                self.data(response.result(timeout=9))

    def test_local_boundary_and_errors_do_not_echo_request_values(self):
        self.assert_error(self.client.get(ROOT + "/health", headers={"Host": "outside.example"}),
                          400, "invalid_host")
        self.assert_error(self.client.get(ROOT + "/health", headers={"Origin": "http://localhost:9999"}),
                          400, "cross_origin")
        self.assertIsNone(self.client.get(ROOT + "/health").headers.get("access-control-allow-origin"))
        nonlocal_client = TestClient(create_app(), base_url="http://localhost",
                                     client=("192.0.2.1", 4444))
        self.addCleanup(nonlocal_client.close)
        self.assert_error(nonlocal_client.get(ROOT + "/health"), 400, "invalid_peer")
        response = self.client.post(ROOT + "/projects", json={"name": "Store", "path": "/PRIVATE_SENTINEL",
                                                            "PRIVATE_KEY_FIELD": "PRIVATE_VALUE"})
        self.assert_error(response, 422)
        self.assertNotIn("PRIVATE_", response.text)
        url = self.register()
        with self.assertLogs("uvicorn.error.nexus", "ERROR") as captured:
            with patch("nexus.api.services.RepositoryScanner.scan", side_effect=RuntimeError("PRIVATE_SENTINEL")):
                response = self.client.post(url + "/scan")
        self.assert_error(response, 500, "internal_error")
        self.assertNotIn("PRIVATE_SENTINEL", response.text)
        self.assertNotIn("PRIVATE_SENTINEL", "\n".join(captured.output))

    def test_environment_page_limit_and_root_configuration(self):
        with patch.dict(os.environ, {"NEXUS_WORKSPACE_ROOTS": str(self.workspace),
                                    "NEXUS_MAX_PAGE_SIZE": "2"}):
            client = TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 4040))
        self.addCleanup(client.close)
        url = self.register(client)
        self.data(client.post(url + "/scan"))
        self.assertEqual(self.data(client.get(url + "/files"))["limit"], 2)
        self.assert_error(client.get(url + "/files?limit=3"), 422, "pagination_limit")
