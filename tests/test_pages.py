from fastapi.testclient import TestClient

from app.main import app


def test_page_is_always_sent_fresh():
    # A browser holding an older copy must get the new page, not a 304.
    response = TestClient(app).get(
        "/",
        headers={"If-None-Match": "*", "If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT"},
    )
    assert response.status_code == 200
    assert "/assets/" in response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert "etag" not in response.headers
