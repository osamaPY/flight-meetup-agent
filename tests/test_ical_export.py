import re
import json
from datetime import datetime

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


def test_fold_line_caps_octets_without_splitting_utf8():
    line = "SUMMARY:" + "é" * 100
    folded = ical_export._fold_line(line)
    physical = folded.split("\r\n")

    assert all(len(part.encode("utf-8")) <= 75 for part in physical)
    assert physical[0].startswith("SUMMARY:")
    assert all(part.startswith(" ") for part in physical[1:])
    assert folded.replace("\r\n ", "") == line


def test_export_deal_escapes_values_and_uses_crlf(monkeypatch, tmp_path):
    row = (
        "MXP", 90.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0, "",
        "Ryanair", "FR1", 130.0,
        "Hotel, Central; Annex", 80.0, "HIGH",
    )
    out = _export(monkeypatch, tmp_path, row)
    ical = out.read_bytes().decode("utf-8")
    unfolded = ical.replace("\r\n ", "")

    assert "\n" not in ical.replace("\r\n", "")
    assert all(len(line.encode("utf-8")) <= 75 for line in ical.split("\r\n"))
    assert "UID:flight-meetup-7@flight-optimizer.local\r\n" in ical
    stamp = re.search(r"DTSTAMP:(\d{8}T\d{6}Z)", ical).group(1)
    datetime.strptime(stamp, "%Y%m%dT%H%M%SZ")
    assert "DTSTART;VALUE=DATE:20260725\r\n" in unfolded
    assert "DTEND;VALUE=DATE:20260729\r\n" in unfolded
    assert "SUMMARY:Flight Meet: Milan\\, Italy\r\n" in unfolded
    assert "LOCATION:MXP - Milan\\, Italy\r\n" in unfolded
    assert "Hotel\\, Central\\; Annex (~EUR 80/night)" in unfolded
    assert "Dates: 2026-07-25 → 2026-07-28 (3 nights)\\n" in unfolded


def test_export_deal_without_hotel_price(monkeypatch, tmp_path):
    row = (
        "MXP", 90.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0, "",
        "Ryanair", "FR1", 130.0,
        "Hostel X", None, "HIGH",
    )
    ical = _export(monkeypatch, tmp_path, row).read_bytes().decode("utf-8")
    unfolded = ical.replace("\r\n ", "")

    assert "Hotel: Hostel X\r\n" in unfolded
    assert "Hostel X (~EUR" not in unfolded


def test_export_deal_unknown_id_writes_nothing(monkeypatch, tmp_path):
    out = _export(monkeypatch, tmp_path, None)
    assert not out.exists()


def test_export_deal_lists_every_group_participant(monkeypatch, tmp_path):
    participants = [
        {"label": "You", "origin": "BGY", "price": 50.0},
        {"label": "Sara", "origin": "RIX", "price": 40.0},
        {"label": "Gorgi, Jr", "origin": "VIE", "price": 65.0},
    ]
    row = (
        "MXP", 155.0, "2026-07-25", "2026-07-28",
        "BGY", 50.0, "RIX", 40.0, json.dumps(participants),
        "Ryanair", "FR1", 185.0,
        None, None, "HIGH",
    )
    ical = _export(monkeypatch, tmp_path, row).read_bytes().decode("utf-8")
    unfolded = ical.replace("\r\n ", "")

    assert "You (BGY): EUR 50" in unfolded
    assert "Sara (RIX): EUR 40" in unfolded
    assert "Gorgi\\, Jr (VIE): EUR 65" in unfolded
    assert "Person A" not in unfolded
