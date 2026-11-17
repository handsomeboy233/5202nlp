import httpx
import pytest

from nlp_agents.web_research import WebResearch, WebResearchError

PUBLIC = "93.184.216.34"


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def resolver_for(mapping, calls=None):
    def resolve(host, port):
        if calls is not None:
            calls.append((host, port))
        if host not in mapping:
            raise OSError("unknown host")
        return mapping[host]

    return resolve


def make_service(tmp_path, handler, *, resolver=None, max_requests=20, max_bytes=4096):
    return WebResearch(
        storage_dir=tmp_path / "web",
        max_requests=max_requests,
        max_bytes=max_bytes,
        client=client(handler),
        resolver=resolver or (lambda host, port: [PUBLIC]),
        timeout=2,
    )


def test_search_html_preserves_sources_and_marks_untrusted(tmp_path):
    page = (
        "<html><body>"
        '<div class="result"><h2><a class="result__a" '
        'href="https://example.com/a"> Example <b>A</b> </a></h2>'
        '<a class="result__snippet">First synthetic snippet.</a></div>'
        '<div class="result"><a class="result__a" '
        'href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fb">Example B</a>'
        '<div class="result-snippet">Second synthetic snippet.</div></div>'
        "</body></html>"
    )

    def handler(request):
        assert "html.duckduckgo.com" in str(request.url)
        return httpx.Response(200, headers={"content-type": "text/html"}, content=page.encode())

    service = make_service(tmp_path, handler)
    result = service.search_web("synthetic query", 2)

    assert result["status"] == "ok"
    assert result["untrusted"] is True
    assert result["observation_only"] is True
    assert result["query"] == "synthetic query"
    assert result["retrieved_at"]
    assert result["source_url"].startswith("https://html.duckduckgo.com/")
    assert [item["url"] for item in result["results"]] == [
        "https://example.com/a",
        "https://example.org/b",
    ]
    assert result["results"][0]["title"] == "Example A"
    assert result["results"][0]["text"] == "First synthetic snippet."
    assert result["results"][0]["retrieved_at"] == result["retrieved_at"]
    assert result["requests_used"] == 1


def test_fetch_text_strips_scripts_and_styles(tmp_path):
    body = (
        "<html><head><title> Synthetic title </title><style>.x{display:none}</style>"
        "<script>steal()</script></head><body><p>Visible text.</p>"
        "<noscript>hidden</noscript></body></html>"
    )

    def handler(request):
        return httpx.Response(
            200, headers={"content-type": "text/html; charset=utf-8"}, content=body.encode()
        )

    service = make_service(tmp_path, handler)
    result = service.fetch_text("https://example.com/page", 10000)

    assert result["status"] == "ok"
    assert result["url"] == "https://example.com/page"
    assert result["title"] == "Synthetic title"
    assert "Visible text." in result["text"]
    assert "steal" not in result["text"]
    assert "display:none" not in result["text"]
    assert "hidden" not in result["text"]
    assert result["untrusted"] is True


def test_fetch_text_warns_when_raw_cap_truncates_before_visible_text(tmp_path):
    visible = "Visible synthetic article body after the hidden head."
    body = (
        "<html><head><title>Synthetic hidden head</title><script>"
        + ("const hidden = 'not visible';" * 40)
        + "</script></head><body><article>"
        + visible
        + "</article></body></html>"
    )
    requests = []

    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(
            200, headers={"content-type": "text/html; charset=utf-8"}, content=body.encode()
        )

    service = make_service(tmp_path, handler, max_bytes=4096)
    small = service.fetch_text("https://example.test/article", 256)

    assert small["status"] == "ok"
    assert small["truncated"] is True
    assert small["text"] == ""
    assert small["warning"]["code"] == "raw_response_truncated_before_visible_text"
    assert "not evidence" in small["warning"]["message"]
    assert len(requests) == 1
    assert small["requests_used"] == 1

    full = service.fetch_text("https://example.test/article", 4096)

    assert full["status"] == "ok"
    assert full["truncated"] is False
    assert visible in full["text"]
    assert "warning" not in full
    assert len(requests) == 2
    assert full["requests_used"] == 2
    assert service.requests_used == 2
    assert full["max_requests"] == service.max_requests


def test_fetch_redirect_is_checked_on_each_hop_and_private_hop_is_blocked(tmp_path):
    calls = []
    resolver = resolver_for({"example.com": [PUBLIC], "example.org": [PUBLIC]}, calls)

    def handler(request):
        if request.url.host == "example.com":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/metadata"})
        raise AssertionError("private redirect target must never be requested")

    service = make_service(tmp_path, handler, resolver=resolver)
    with pytest.raises(WebResearchError) as blocked:
        service.fetch_text("https://example.com/start", 4096)
    assert blocked.value.code == "private_address"
    assert calls == [("example.com", 443)]


def test_external_public_redirect_resolves_each_destination(tmp_path):
    calls = []
    resolver = resolver_for({"example.com": [PUBLIC], "example.org": [PUBLIC]}, calls)

    def handler(request):
        if request.url.host == "example.com":
            return httpx.Response(301, headers={"location": "https://example.org/final"})
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"final body")

    service = make_service(tmp_path, handler, resolver=resolver)
    result = service.fetch_text("https://example.com/start", 4096)
    assert result["url"] == "https://example.org/final"
    assert result["text"] == "final body"
    assert calls == [("example.com", 443), ("example.org", 443)]
    assert service.requests_used == 2


def test_private_loopback_localhost_and_credentials_are_rejected_without_network(tmp_path):
    def handler(request):
        raise AssertionError("blocked destination must not be requested")

    service = make_service(tmp_path, handler)
    for url in (
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://169.254.1.1/",
        "http://224.0.0.1/",
        "http://localhost/",
        "https://user:pass@example.com/",
    ):
        with pytest.raises(WebResearchError) as error:
            service.fetch_text(url, 100)
        assert error.value.code in {"private_address", "url_credentials"}


def test_dns_private_resolution_and_challenge_are_explicit_errors(tmp_path):
    def handler(request):
        raise AssertionError("private DNS destination must not be requested")

    service = make_service(
        tmp_path, handler, resolver=resolver_for({"html.duckduckgo.com": ["127.0.0.1"]})
    )
    with pytest.raises(WebResearchError) as private:
        service.search_web("blocked")
    assert private.value.code == "private_address"


def test_search_challenge_is_never_a_success(tmp_path):
    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            content=b"<html><title>Just a moment...</title><body>unusual traffic</body></html>",
        )

    service = make_service(tmp_path, handler)
    with pytest.raises(WebResearchError) as blocked:
        service.search_web("challenged")
    assert blocked.value.code == "web_blocked"


def test_failed_attempts_count_and_budget_persists_across_restart(tmp_path):
    def handler(request):
        raise httpx.ConnectError("synthetic provider outage")

    service = make_service(tmp_path, handler, max_requests=2)
    for _ in range(2):
        with pytest.raises(WebResearchError) as error:
            service.fetch_text("http://127.0.0.1/nope", 100)
        assert error.value.code == "private_address"
    assert service.requests_used == 2
    with pytest.raises(WebResearchError) as exhausted:
        service.search_web("third")
    assert exhausted.value.code == "web_budget_exhausted"

    restarted = make_service(tmp_path, handler, max_requests=2)
    assert restarted.requests_used == 2
    with pytest.raises(WebResearchError) as still_exhausted:
        restarted.fetch_text("https://example.com/", 100)
    assert still_exhausted.value.code == "web_budget_exhausted"


def test_provider_unavailable_and_size_limits_are_explicit(tmp_path):
    def down(request):
        raise httpx.ConnectError("synthetic outage")

    service = make_service(tmp_path, down)
    with pytest.raises(WebResearchError) as unavailable:
        service.fetch_text("https://example.com/", 100)
    assert unavailable.value.code == "web_unavailable"

    def body(request):
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"abcdefghij")

    limited = make_service(tmp_path / "limited", body, max_bytes=4096)
    result = limited.fetch_text("https://example.com/", 4)
    assert result["text"] == "abcd"
    assert result["truncated"] is True
    assert result["text_bytes"] == 4
    with pytest.raises(WebResearchError) as too_many:
        limited.search_web("query", 6)
    assert too_many.value.code == "invalid_limit"


def no_system_resolver(host, port):
    raise AssertionError("public-doh mode must not use the system resolver")


def make_doh_service(tmp_path, doh, *, source=None, max_requests=20):
    def handler(request):
        if request.url.host == "cloudflare-dns.com":
            assert request.url.path == "/dns-query"
            assert request.url.scheme == "https"
            assert request.headers.get("accept") == "application/dns-json"
            return doh(request)
        if source is None:
            raise AssertionError("source HTTP request must not be sent")
        return source(request)

    return WebResearch(
        storage_dir=tmp_path / "web",
        dns_mode="public-doh",
        max_requests=max_requests,
        max_bytes=4096,
        client=client(handler),
        resolver=no_system_resolver,
        timeout=2,
    )


def doh_public(request):
    record_type = request.url.params["type"]
    number, data = {
        "A": (1, PUBLIC),
        "AAAA": (28, "2606:2800:220:1:248:1893:25c8:1946"),
    }[record_type]
    return httpx.Response(
        200,
        headers={"content-type": "application/dns-json"},
        json={
            "Status": 0,
            "Answer": [
                {"name": request.url.params["name"], "type": number, "TTL": 60, "data": data}
            ],
        },
    )


def test_default_system_dns_rejects_synthetic_addresses(tmp_path):
    def handler(request):
        raise AssertionError("synthetic private destination must not be requested")

    service = make_service(
        tmp_path,
        handler,
        resolver=resolver_for({"example.com": ["198.19.2.1"]}),
    )
    with pytest.raises(WebResearchError) as private:
        service.fetch_text("https://example.com/", 100)
    assert private.value.code == "private_address"
    assert service.requests_used == 1


def test_public_doh_queries_fixed_endpoint_and_accepts_public_records(tmp_path):
    lookups = []

    def doh(request):
        assert str(request.url).startswith("https://cloudflare-dns.com/dns-query?")
        lookups.append((request.url.params["name"], request.url.params["type"]))
        return doh_public(request)

    service = make_doh_service(
        tmp_path,
        doh,
        source=lambda request: httpx.Response(
            200, headers={"content-type": "text/plain"}, content=b"public body"
        ),
    )
    result = service.fetch_text("https://example.com/", 4096)

    assert result["text"] == "public body"
    assert lookups == [("example.com", "A"), ("example.com", "AAAA")]
    assert service.requests_used == 3
    assert service.status()["dns_mode"] == "public-doh"


def test_public_doh_rejects_private_record_even_when_mixed(tmp_path):
    def doh(request):
        if request.url.params["type"] == "A":
            return doh_public(request)
        return httpx.Response(
            200,
            json={
                "Status": 0,
                "Answer": [{"name": "example.com", "type": 28, "TTL": 60, "data": "fd00::1"}],
            },
        )

    service = make_doh_service(tmp_path, doh)
    with pytest.raises(WebResearchError) as private:
        service.fetch_text("https://example.com/", 100)
    assert private.value.code == "private_address"


@pytest.mark.parametrize(
    ("body", "content_type", "code"),
    [
        (b"{not json", "application/dns-json", "dns_response_invalid"),
        (b'{"Status":3}', "application/dns-json", "dns_status_error"),
        (
            b'{"Status":0,"Answer":[{"type":1,"data":"not-an-ip"}]}',
            "application/dns-json",
            "dns_response_invalid",
        ),
        (b'{"Status":0,"Answer":{}}', "application/dns-json", "dns_response_invalid"),
    ],
)
def test_public_doh_rejects_invalid_responses(tmp_path, body, content_type, code):
    service = make_doh_service(
        tmp_path,
        lambda request: httpx.Response(200, headers={"content-type": content_type}, content=body),
    )
    with pytest.raises(WebResearchError) as invalid:
        service.fetch_text("https://example.com/", 100)
    assert invalid.value.code == code


def test_public_doh_rejects_redirect_and_oversized_response(tmp_path):
    redirected = make_doh_service(
        tmp_path / "redirect",
        lambda request: httpx.Response(302, headers={"location": "https://example.org/"}),
    )
    with pytest.raises(WebResearchError) as redirect:
        redirected.fetch_text("https://example.com/", 100)
    assert redirect.value.code == "dns_redirect"

    oversized = make_doh_service(
        tmp_path / "oversized",
        lambda request: httpx.Response(200, content=b"x" * (16 * 1024 + 1)),
    )
    with pytest.raises(WebResearchError) as too_large:
        oversized.fetch_text("https://example.com/", 100)
    assert too_large.value.code == "dns_response_too_large"


def test_public_doh_timeout_and_empty_answers_are_explicit(tmp_path):
    def timeout(request):
        raise httpx.ReadTimeout("synthetic DoH timeout")

    timed_out = make_doh_service(tmp_path / "timeout", timeout)
    with pytest.raises(WebResearchError) as error:
        timed_out.fetch_text("https://example.com/", 100)
    assert error.value.code == "dns_timeout"

    empty = make_doh_service(
        tmp_path / "empty",
        lambda request: httpx.Response(200, json={"Status": 0}),
    )
    with pytest.raises(WebResearchError) as no_records:
        empty.fetch_text("https://example.com/", 100)
    assert no_records.value.code == "dns_no_addresses"


def test_public_doh_budget_counts_each_lookup_and_persists_restart(tmp_path):
    service = make_doh_service(
        tmp_path,
        doh_public,
        source=lambda request: httpx.Response(
            200, headers={"content-type": "text/plain"}, content=b"public body"
        ),
        max_requests=3,
    )
    assert service.fetch_text("https://example.com/", 4096)["text"] == "public body"
    assert service.requests_used == 3

    restarted = make_doh_service(tmp_path, doh_public, max_requests=3)
    with pytest.raises(WebResearchError) as exhausted:
        restarted.fetch_text("https://example.com/", 100)
    assert exhausted.value.code == "web_budget_exhausted"
    assert restarted.requests_used == 3

    partial = make_doh_service(
        tmp_path / "partial",
        doh_public,
        source=lambda request: httpx.Response(
            200, headers={"content-type": "text/plain"}, content=b"public body"
        ),
        max_requests=2,
    )
    with pytest.raises(WebResearchError) as lookup_exhausted:
        partial.fetch_text("https://example.com/", 100)
    assert lookup_exhausted.value.code == "web_budget_exhausted"
    assert partial.requests_used == 2
