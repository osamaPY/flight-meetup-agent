from scripts import ical_export


class _FakeConnection:
    def __init__(self, row):
        self.row = row

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self

    def execute(self, query, params):
        assert "FROM results WHERE id = ?" in query
        assert params == (7,)

    def fetchone(self):
        return self.row


class _FakeStorage:
    def __init__(self, row):
        self.row = row

    def _get_connection(self):
        return _FakeConnection(self.row)


def _export(monkeypatch, tmp_path, row):
    monkeypatch.setattr(ical_export, "Storage", lambda: _FakeStorage(row))
    out = tmp_path / "trip.ics"
    ical_export.export_deal(7, str(out))
    return out


def test_escape_text_handles_rfc5545_characters():
    assert ical_export._escape_text("a, b; c\\d\ne\r\nf") == (
        "a\\, b\\; c\\\\d\\ne\\nf"
    )


def test_export_deal_escapes_values_and_uses_crlf(monkeypatch, tmp_path):
    row = (
        "MXP", 90.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0,
        "Ryanair", "FR1", 130.0,
        "Hotel, Central; Annex", 80.0, "HIGH",
    )
    out = _export(monkeypatch, tmp_path, row)
    ical = out.read_bytes().decode("utf-8")

    assert "\n" not in ical.replace("\r\n", "")
    assert "DTSTART;VALUE=DATE:20260725\r\n" in ical
    assert "DTEND;VALUE=DATE:20260729\r\n" in ical
    assert "SUMMARY:Flight Meet: Milan\\, Italy\r\n" in ical
    assert "LOCATION:MXP - Milan\\, Italy\r\n" in ical
    assert "Hotel\\, Central\\; Annex (~EUR 80/night)" in ical
    assert "Dates: 2026-07-25 → 2026-07-28 (3 nights)\\n" in ical


def test_export_deal_without_hotel_price(monkeypatch, tmp_path):
    row = (
        "MXP", 90.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0,
        "Ryanair", "FR1", 130.0,
        "Hostel X", None, "HIGH",
    )
    ical = _export(monkeypatch, tmp_path, row).read_bytes().decode("utf-8")

    assert "Hotel: Hostel X\r\n" in ical
    assert "Hostel X (~EUR" not in ical


def test_export_deal_unknown_id_writes_nothing(monkeypatch, tmp_path):
    out = _export(monkeypatch, tmp_path, None)
    assert not out.exists()
