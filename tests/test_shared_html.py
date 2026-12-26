import pytest
from fastapi import HTTPException

import flight_api_server


class _FakeStorage:
    def __init__(self, data):
        self.data = data

    def get_shared_results(self, token):
        return self.data if token == "tok" else None


def _shared_html(monkeypatch, data):
    monkeypatch.setattr(flight_api_server, "storage", _FakeStorage(data))
    return flight_api_server.view_shared_html("tok")


def test_shared_html_escapes_result_and_participant_fields(monkeypatch):
    payload = "<script>alert(1)</script>"
    data = {
        "search": {"depart_earliest": payload, "depart_latest": "2026-08-02"},
        "results": [{
            "destination": "<img src=x onerror=alert(2)>",
            "total_price": 100.0,
            "grand_total": 110.0,
            "bag_cost": 10.0,
            "transfer_cost": 5.0,
            "outbound_date": "2026-08-01",
            "return_date": "2026-08-04",
            "participants": [{
                "label": payload,
                "origin": "<svg onload=alert(3)>",
                "price": 50.0,
                "airline": "<i>FR</i>",
            }],
        }],
    }

    response = _shared_html(monkeypatch, data)
    body = response.body.decode("utf-8")

    assert "<script>alert(1)</script>" not in body
    assert "<img src=x" not in body
    assert "<svg onload" not in body
    assert "<i>FR</i>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "&lt;img src=x onerror=alert(2)&gt;" in body
    assert "&lt;svg onload=alert(3)&gt;" in body
    assert "&lt;i&gt;FR&lt;/i&gt;" in body


def test_shared_html_renders_a_normal_deal(monkeypatch):
    data = {
        "search": {"depart_earliest": "2026-08-01", "depart_latest": "2026-08-10"},
        "results": [{
            "destination": "VIE",
            "total_price": 100.0,
            "grand_total": 110.0,
            "bag_cost": 10.0,
            "transfer_cost": 5.0,
            "outbound_date": "2026-08-01",
            "return_date": "2026-08-04",
            "participants": [{
                "label": "Alice",
                "origin": "BGY",
                "price": 50.0,
                "airline": "FR",
            }],
        }],
    }

    body = _shared_html(monkeypatch, data).body.decode("utf-8")

    assert "Vienna" in body
    assert "Alice" in body
    assert "EUR 100" in body
    assert "EUR 110" in body
    assert "2026-08-01 → 2026-08-04" in body


def test_shared_html_unknown_token_returns_404(monkeypatch):
    monkeypatch.setattr(flight_api_server, "storage", _FakeStorage(None))
    with pytest.raises(HTTPException) as exc:
        flight_api_server.view_shared_html("missing")
    assert exc.value.status_code == 404
