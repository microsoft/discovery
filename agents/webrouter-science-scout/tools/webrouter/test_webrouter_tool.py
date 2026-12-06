"""Offline tests for the WebRouter tool entrypoint (no network, no keys)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import webrouter_tool  # noqa: E402


class FakeRouter:
    def __init__(self):
        self.calls = []

    def search(self, query, **kwargs):
        self.calls.append(("search", query, kwargs))
        result = SimpleNamespace(title="Paper", url="https://example.org/a",
                                 description="An abstract.", content="", published_date=None)
        return SimpleNamespace(provider="keyless", results=[result])

    def extract(self, urls, **kwargs):
        self.calls.append(("extract", urls, kwargs))
        docs = [SimpleNamespace(url=u, title="Title", content="# Heading\nBody") for u in urls]
        return SimpleNamespace(documents=docs, failures=[])

    def data_apis(self, configured=None):
        return [
            SimpleNamespace(vendor="europepmc", category="science"),
            SimpleNamespace(vendor="openfda", category="health"),
            SimpleNamespace(vendor="tavily", category="search"),
        ]

    def find_data_api_endpoints(self, query, **kwargs):
        param = SimpleNamespace(required=True, type="string", description="Keywords", example="x")
        return [
            SimpleNamespace(id="tavily.search", name="Search", summary="", params={}, docs_url=None),
            SimpleNamespace(id="europepmc.search", name="Search publications", summary="Papers",
                            params={"query": param}, docs_url="https://www.ebi.ac.uk/"),
        ]

    def call_data_api(self, endpoint, params):
        self.calls.append(("call_data_api", endpoint, params))
        return SimpleNamespace(status_code=200, url="https://api.example/x",
                               data={"hitCount": 1}, text="")


def run(tmp_path, argv, router):
    out = tmp_path / "out"
    code = webrouter_tool.main(
        ["--input", str(tmp_path), "--output", str(out), *argv], router_factory=lambda: router
    )
    final = json.loads((out / "final_results.json").read_text())
    return code, out, final


def test_router_ignores_environment_keys(monkeypatch):
    seen = {}

    class Recorder:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setitem(sys.modules, "web_router", SimpleNamespace(WebRouter=Recorder))
    webrouter_tool.make_router()
    assert seen == {"use_environment": False}


def test_search_web_joins_multi_word_query_and_bounds_options(tmp_path):
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "search_web", "--query", "perovskite",
                                      "solar", "stability", "--max_results", "99",
                                      "--recency", "year"], router)
    assert code == 0
    assert router.calls[0] == ("search", "perovskite solar stability",
                               {"max_results": 20, "recency": "year"})
    assert final["summary"]["result_count"] == 1
    assert json.loads((out / "search_results.json").read_text())["results"][0]["url"]


def test_extract_pages_reads_urls_file_and_writes_markdown(tmp_path):
    (tmp_path / "urls.txt").write_text("https://example.org/a\n# comment\nnot-a-url\n")
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "extract_pages"], router)
    assert code == 0
    assert router.calls[0][1] == ["https://example.org/a"]
    assert final["summary"] == {"requested": 1, "extracted": 1, "failed": 0}
    page = final["artifacts"][1]
    assert (out / page).read_text().startswith("# Heading")


def test_find_data_endpoints_keeps_only_keyless_science_vendors(tmp_path):
    code, out, final = run(tmp_path, ["--action", "find_data_endpoints", "--query", "papers"],
                           FakeRouter())
    assert code == 0
    assert final["summary"]["endpoints"] == ["europepmc.search"]


def test_call_data_api_passes_json_params(tmp_path):
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "europepmc.search", "--params",
                                      '{"query": "CRISPR base editing", "pageSize": 2}'], router)
    assert code == 0
    assert router.calls[0] == ("call_data_api", "europepmc.search",
                               {"query": "CRISPR base editing", "pageSize": 2})
    assert final["summary"]["status_code"] == 200


@pytest.mark.parametrize("endpoint", ["tavily.search", "unknown.endpoint"])
def test_call_data_api_refuses_keyed_or_unknown_vendors(tmp_path, endpoint):
    router = FakeRouter()
    out = tmp_path / "out"
    code = webrouter_tool.main(["--action", "call_data_api", "--input", str(tmp_path),
                                "--output", str(out), "--endpoint", endpoint],
                               router_factory=lambda: router)
    assert code == 1
    assert router.calls == []


def test_errors_are_reported_in_final_results(tmp_path):
    class Broken(FakeRouter):
        def search(self, query, **kwargs):
            raise RuntimeError("backend down")

    code, out, final = run(tmp_path, ["--action", "search_web", "--query", "x"], Broken())
    assert code == 1
    assert "backend down" in final["summary"]["error"]
