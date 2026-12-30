"""Offline tests for the WebRouter tool entrypoint (no network, no keys)."""

import base64
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from web_router import WebRouter

sys.path.insert(0, str(Path(__file__).parent))
import webrouter_tool  # noqa: E402

PUBLIC_HOSTS = {"example.org": ["93.184.215.14"], "rebind.example": ["10.0.0.5"]}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    def resolve(host):
        if host in PUBLIC_HOSTS:
            return PUBLIC_HOSTS[host]
        try:
            return [str(webrouter_tool.ipaddress.ip_address(host))]
        except ValueError:
            raise OSError("unknown host")

    monkeypatch.setattr(webrouter_tool, "_resolve_host", resolve)


def b64(text):
    return base64.b64encode(text.encode()).decode()


def endpoint(id_, kind="read", writes=False, params=None):
    return SimpleNamespace(id=id_, vendor=id_.split(".", 1)[0], kind=kind, writes=writes,
                           name="Search", summary="Papers", params=params or {},
                           docs_url="https://www.ebi.ac.uk/")


class FakeRouter:
    def __init__(self, status_code=200):
        self.calls = []
        self.status_code = status_code
        param = SimpleNamespace(required=True, type="string", description="Keywords", example="x")
        self.endpoints = {
            "tavily.search": endpoint("tavily.search"),
            "europepmc.search": endpoint("europepmc.search", params={"query": param}),
            "europepmc.delete": endpoint("europepmc.delete", kind="write", writes=True),
        }

    def search(self, query, **kwargs):
        self.calls.append(("search", query, kwargs))
        result = SimpleNamespace(title="Paper", url="https://example.org/a",
                                 description="An abstract.", content="", published_date=None)
        return SimpleNamespace(provider="keyless", results=[result])

    def extract(self, urls, **kwargs):
        self.calls.append(("extract", urls, kwargs))
        docs = [SimpleNamespace(url=u, title="Title", content="# Heading\n" + "Article text. " * 25,
                                status_code=200, warnings=[]) for u in urls]
        return SimpleNamespace(provider="example-provider", documents=docs, failures=[])

    def data_apis(self, configured=None):
        return [
            SimpleNamespace(vendor="europepmc", category="science"),
            SimpleNamespace(vendor="openfda", category="health"),
            SimpleNamespace(vendor="tavily", category="search"),
        ]

    def find_data_api_endpoints(self, query, **kwargs):
        return list(self.endpoints.values())

    def data_api_endpoint(self, endpoint_id):
        if endpoint_id not in self.endpoints:
            raise LookupError(f"Unknown vendor endpoint {endpoint_id!r}")
        return self.endpoints[endpoint_id]

    def call_data_api(self, endpoint_id, params):
        self.calls.append(("call_data_api", endpoint_id, params))
        return SimpleNamespace(status_code=self.status_code, url="https://api.example/x",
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
    assert seen["use_environment"] is False
    assert seen["data_api_credentials"].get("test", "key", ["EXAMPLE_KEY"]) is None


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
    assert final["summary"] == {"provider": "example-provider", "requested": 1,
                                "extracted": 1, "limited_text": 0, "failed": 0}
    page = final["artifacts"][1]
    assert (out / page).read_text().startswith("# Heading")


def test_extract_pages_decodes_base64_urls_and_skips_internal_hosts(tmp_path):
    urls = ",".join(["https://example.org/a?x=1&y=2", "http://127.0.0.1:8080/admin",
                     "http://169.254.169.254/latest/meta-data", "http://rebind.example/",
                     "http://[::1]/"])
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "extract_pages", "--urls_b64", b64(urls)],
                           router)
    assert code == 0
    assert router.calls[0][1] == ["https://example.org/a?x=1&y=2"]
    assert final["summary"] == {"provider": "example-provider", "requested": 5,
                                "extracted": 1, "limited_text": 0, "failed": 4}


def test_extract_pages_with_only_internal_urls_fails_with_final_results(tmp_path):
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "extract_pages", "--urls_b64",
                                      b64("http://localhost/")], router)
    assert code == 1
    assert router.calls == []
    assert "public" in final["summary"]["error"]


def test_find_data_endpoints_keeps_only_keyless_science_read_endpoints(tmp_path):
    code, out, final = run(tmp_path, ["--action", "find_data_endpoints", "--query", "papers"],
                           FakeRouter())
    assert code == 0
    assert final["summary"]["endpoints"] == ["europepmc.search"]


def test_call_data_api_decodes_base64_json_params(tmp_path):
    router = FakeRouter()
    params = b64('{"query": "Alzheimer\'s disease & tau", "pageSize": 2}')
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "europepmc.search", "--params_b64", params], router)
    assert code == 0
    assert router.calls[0] == ("call_data_api", "europepmc.search",
                               {"query": "Alzheimer's disease & tau", "pageSize": 2})
    assert final["summary"]["status_code"] == 200


@pytest.mark.parametrize("endpoint_id", ["tavily.search", "unknown.endpoint", "europepmc.delete"])
def test_call_data_api_refuses_keyed_unknown_or_write_endpoints(tmp_path, endpoint_id):
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint", endpoint_id],
                           router)
    assert code == 1
    assert router.calls == []
    assert final["summary"]["error"]


@pytest.mark.parametrize("params", ["not base64!", b64("not json"), b64("[1, 2]")])
def test_call_data_api_bad_params_write_final_results(tmp_path, params):
    router = FakeRouter()
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "europepmc.search", "--params_b64", params], router)
    assert code == 1
    assert router.calls == []
    assert "params_b64" in final["summary"]["error"]


def test_call_data_api_non_2xx_is_a_failure(tmp_path):
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "europepmc.search"], FakeRouter(status_code=503))
    assert code == 1
    assert "503" in final["summary"]["error"]
    assert json.loads((out / "data_api_response.json").read_text())["status_code"] == 503


def test_missing_query_writes_final_results(tmp_path):
    code, out, final = run(tmp_path, ["--action", "search_web"], FakeRouter())
    assert code == 1
    assert "query" in final["summary"]["error"]


def test_errors_are_reported_in_final_results(tmp_path):
    class Broken(FakeRouter):
        def search(self, query, **kwargs):
            raise RuntimeError("backend down")

    code, out, final = run(tmp_path, ["--action", "search_web", "--query", "x"], Broken())
    assert code == 1
    assert "backend down" in final["summary"]["error"]


def test_data_api_ignores_environment_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SPRINGER_NATURE_API_KEY", "synthetic-springer-key")
    monkeypatch.setenv("OPENALEX_API_KEY", "synthetic-openalex-key")
    with WebRouter(use_environment=False, data_api_credentials={}) as control:
        assert "springer-nature" in webrouter_tool.keyless_science_vendors(control)

    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"results": [], "meta": {"count": 0}})

    with webrouter_tool.make_router() as router:
        router._caller()._transport = httpx.MockTransport(respond)
        assert "springer-nature" not in webrouter_tool.keyless_science_vendors(router)
        code, _, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                       "springer-nature.meta.search"], router)
        assert code == 1
        assert "not a keyless" in final["summary"]["error"]
        assert not requests

        open_input = tmp_path / "open"
        code, _, final = run(open_input, ["--action", "call_data_api", "--endpoint",
                                          "openalex.works.list"], router)
        assert code == 0
        assert len(requests) == 1
        assert "api_key" not in requests[0].url.params
        assert final["summary"]["records_returned"] == 0


def test_trial_record_summary_precedes_large_response(tmp_path):
    class Trials(FakeRouter):
        def data_apis(self, configured=None):
            return [SimpleNamespace(vendor="clinicaltrials-gov", category="health")]

        def data_api_endpoint(self, endpoint_id):
            return endpoint(endpoint_id)

        def call_data_api(self, endpoint_id, params):
            self.calls.append(params)
            studies = [
                {"protocolSection": {"identificationModule": {
                    "nctId": f"NCT{index:08d}", "briefTitle": f"Trial {index}",
                }, "statusModule": {"overallStatus": "RECRUITING"}},
                 "large_field": "Synthetic abstract " * 1000}
                for index in range(41)
            ]
            return SimpleNamespace(status_code=200, url="https://clinicaltrials.gov/",
                                   data={"studies": studies, "totalCount": 59})

    router = Trials()
    code, out, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "clinicaltrials-gov.studies.search"], router)
    assert code == 0
    assert router.calls == [{"countTotal": True}]
    summary = final["summary"]
    assert summary["records_returned"] == summary["records_summarized"] == 41
    assert summary["total_matched"] == 59
    assert summary["record_summaries"][-1] == {
        "id": "NCT00000040", "title": "Trial 40", "status": "RECRUITING"
    }
    assert (out / "final_results.json").stat().st_size < 30_000
    assert (out / "data_api_response.json").stat().st_size > 30_000


def test_malformed_json_diagnostic_has_location_and_no_input(tmp_path, caplog):
    router = FakeRouter()
    value = b64('{ "query": "synthetic-private-marker", }')
    code, _, final = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                    "europepmc.search", "--params_b64", value], router)
    assert code == 1
    assert not router.calls
    assert "line 1, column" in final["summary"]["error"]
    assert "encode it again" in caplog.text
    assert "synthetic-private-marker" not in caplog.text + final["summary"]["error"]


def test_extract_near_empty_page_reports_provider_status_and_warnings(tmp_path):
    class ShortPage(FakeRouter):
        def extract(self, urls, **kwargs):
            document = SimpleNamespace(
                url=urls[0], title="PubMed", content="PubMed " + "navigation " * 8,
                status_code=200, warnings=["Provider warning"],
            )
            return SimpleNamespace(provider="fixture-provider", documents=[document], failures=[])

    code, out, final = run(tmp_path, ["--action", "extract_pages", "--urls_b64",
                                      b64("https://example.org/article")], ShortPage())
    assert code == 0
    assert final["summary"]["limited_text"] == 1
    assert final["summary"]["extracted"] == 0
    results = json.loads((out / "extracted_pages.json").read_text())
    assert results["provider"] == "fixture-provider"
    page = results["pages"][0]
    assert page["status"] == "limited_text"
    assert page["status_code"] == 200
    assert page["warnings"][0] == "Provider warning"
    assert "Little or no article text" in page["warnings"][1]


def test_real_data_api_http_failure_is_logged_without_response_artifact(tmp_path, caplog):
    with webrouter_tool.make_router() as router:
        router._caller()._transport = httpx.MockTransport(
            lambda request: httpx.Response(503, json={"error": "synthetic failure"})
        )
        code, out, _ = run(tmp_path, ["--action", "call_data_api", "--endpoint",
                                      "europepmc.search", "--params_b64",
                                      b64('{"query": "test"}')], router)
    assert code == 1
    assert "503" in caplog.text
    assert not (out / "data_api_response.json").exists()


@pytest.mark.parametrize("argv", [
    ["--action", "search_web", "--query", "one?"],
    ["--action", "search_web", "--query", "one", "--include_domains", "bad/domain"],
    ["--action", "find_data_endpoints", "--query", "one?"],
    ["--action", "call_data_api", "--endpoint", "invalid/endpoint"],
])
def test_tool_validates_input_after_argument_parsing(tmp_path, argv):
    router = FakeRouter()
    code, _, _ = run(tmp_path, argv, router)
    assert code == 1
    assert not router.calls
