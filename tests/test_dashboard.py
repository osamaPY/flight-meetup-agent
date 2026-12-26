from scripts import dashboard


class _FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, query):
        pass

    def fetchall(self):
        return self.rows


class _FakeConnection:
    def __init__(self, rows):
        self.cursor_obj = _FakeCursor(rows)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self.cursor_obj


class _FakeStorage:
    def __init__(self, rows):
        self.rows = rows

    def _get_connection(self):
        return _FakeConnection(self.rows)


def _row(dest, grand, airlines, conf):
    return (
        dest, 90.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0,
        grand, 10.0, 5.0,
        airlines, "FR1", conf, 20.0, "ryanair",
    )


def _build(monkeypatch, tmp_path, rows):
    monkeypatch.setattr(dashboard, "Storage", lambda: _FakeStorage(rows))
    out = tmp_path / "dashboard.html"
    message = dashboard.build_dashboard(str(out))
    return out.read_text(encoding="utf-8"), message


def test_dashboard_escapes_provider_text(monkeypatch, tmp_path):
    row = _row(
        "<script>alert(1)</script>",
        130.0,
        "<img src=x onerror=alert(1)>",
        "HIGH <b>",
    )
    html, message = _build(monkeypatch, tmp_path, [row])

    assert "dashboard.html" in message
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src=x onerror=alert(1)>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "HIGH <b>" not in html
    assert "HIGH &lt;b&gt;" in html


def test_dashboard_keeps_query_order_and_does_not_auto_sort(monkeypatch, tmp_path):
    rows = [
        _row("MXP", 130.0, "Ryanair", "HIGH"),
        _row("RIX", 150.0, "airBaltic", "MEDIUM"),
    ]
    html, _ = _build(monkeypatch, tmp_path, rows)

    assert html.index("Ryanair") < html.index("airBaltic")
    assert "sortAscending = true" in html
    assert "sort(5);" not in html


def test_dashboard_with_no_deals_writes_nothing(monkeypatch, tmp_path):
    out = tmp_path / "dashboard.html"
    monkeypatch.setattr(dashboard, "Storage", lambda: _FakeStorage([]))

    assert dashboard.build_dashboard(str(out)) == "No deals found. Run a search first."
    assert not out.exists()
