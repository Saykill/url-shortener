from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def shorten(url: str):
    return client.post("/shorten", json={"url": url})


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_shorten_ok():
    response = shorten("https://example.com/page")
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == "https://example.com/page"
    assert len(body["code"]) == 6
    assert body["short_url"].endswith(body["code"])


def test_shorten_invalid_url():
    response = shorten("not-a-url")
    assert response.status_code == 400


def test_redirect_and_click_count():
    code = shorten("https://example.com/target").json()["code"]

    response = client.get(f"/{code}", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "https://example.com/target"

    assert client.get(f"/stats/{code}").json()["clicks"] == 1


def test_unknown_code_returns_404():
    assert client.get("/unknown1", follow_redirects=False).status_code == 404
    assert client.get("/stats/unknown1").status_code == 404


def test_unhandled_error_returns_500():
    assert client.get("/error").status_code == 500


def test_metrics_count_requests_by_route_template():
    code = shorten("https://example.com/metrics").json()["code"]
    client.get(f"/{code}", follow_redirects=False)

    response = client.get("/metrics")
    assert response.status_code == 200
    body = response.text
    assert 'http_requests_total{endpoint="/{code}",method="GET",status="307"}' in body
    assert "http_request_duration_seconds_bucket" in body
    assert "links_created_total" in body
    # The raw short code must not become a label value.
    assert f'endpoint="/{code}"' not in body
