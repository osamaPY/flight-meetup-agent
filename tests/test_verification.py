"""Live recheck keeps the search's flight-preference filters (direct-only,
max_stops) so it never swaps a direct deal for a cheaper connecting one."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import src.utils.compat  # noqa

from src.core import verification
from src.core.scoring import Flight, GroupMeetupResult, ParticipantFlight
from src.core.search_request import ParticipantGroup, SearchRequest
from src.core.storage import Storage


def _flight(origin, price, stops):
    return Flight(
        origin=origin,
        destination="VIE",
        price=price,
        outbound_date="2026-08-03",
        return_date="2026-08-06",
        stops=stops,
        arrival_time="2026-08-03 12:00",
        source="Fake",
        airline="FR",
        flight_number="FR1",
    )


class _FakeProvider:
    capabilities = type("Caps", (), {"bookable": False})()

    def __init__(self, flights):
        self.flights = flights

    def name(self):
        return "Fake"

    def is_healthy(self):
        return True

    def pre_call_ok(self):
        return True

    def record_call(self):
        pass

    def search_round_trip(self, origin, dest, out_from, out_to, in_from, in_to):
        return self.flights.get(origin)


def _setup(tmp_path, monkeypatch, providers, **req_kw):
    storage = Storage(db_path=str(tmp_path / "t.db"))
    storage.upsert_user("u1", "u", "u")
    group = storage.create_group("Crew", "u1")
    req = SearchRequest(
        participants=[
            ParticipantGroup("You", ["BGY"]),
            ParticipantGroup("Sara", ["RIX"]),
        ],
        depart_earliest="2026-08-01",
        depart_latest="2026-08-10",
        min_nights=2,
        max_nights=4,
        luggage="none",
        include_transfers=False,
        **req_kw,
    )
    search_id = storage.create_search(group["id"], req)
    saved = GroupMeetupResult(
        destination="VIE",
        outbound_date="2026-08-03",
        return_date="2026-08-06",
        participants=[
            ParticipantFlight(label="You", origin="BGY", price=60),
            ParticipantFlight(label="Sara", origin="RIX", price=40),
        ],
        total_price=100,
        grand_total=100,
        nights=3,
        confidence_label="HIGH",
        flight_airlines="FR",
    )
    storage.save_group_result(search_id, saved)
    rid = storage.get_search_results(search_id)[0]["id"]
    monkeypatch.setattr(
        verification, "build_guest_providers",
        lambda storage=None: providers)
    monkeypatch.setattr(
        verification, "build_owner_providers",
        lambda storage=None: providers)
    return storage, rid


def test_direct_only_recheck_rejects_connecting_flight(tmp_path, monkeypatch):
    provider = _FakeProvider({
        "BGY": _flight("BGY", 50, stops=1),
        "RIX": _flight("RIX", 40, stops=0),
    })
    storage, rid = _setup(
        tmp_path, monkeypatch, [provider], direct_only=True, max_stops=2)

    out = verification.verify_result(storage, rid)

    assert out["ok"] is False
    assert out["status"] == "not_found"
    assert out["details"]["missing"] == ["You"]
    assert storage.get_result(rid)["grand_total"] == 100


def test_direct_only_recheck_accepts_direct_flights(tmp_path, monkeypatch):
    provider = _FakeProvider({
        "BGY": _flight("BGY", 55, stops=0),
        "RIX": _flight("RIX", 35, stops=0),
    })
    storage, rid = _setup(
        tmp_path, monkeypatch, [provider], direct_only=True, max_stops=2)

    out = verification.verify_result(storage, rid)

    assert out["ok"] is True
    assert out["status"] == "price_dropped"
    updated = storage.get_result(rid)
    assert updated["grand_total"] == 90
    assert [p["price"] for p in updated["participants"]] == [55, 35]


def test_recheck_respects_max_stops(tmp_path, monkeypatch):
    with_too_many_stops = _FakeProvider({
        "BGY": _flight("BGY", 50, stops=2),
        "RIX": _flight("RIX", 50, stops=0),
    })
    within_limit = _FakeProvider({
        "BGY": _flight("BGY", 70, stops=1),
        "RIX": _flight("RIX", 60, stops=0),
    })
    storage, rid = _setup(
        tmp_path, monkeypatch, [with_too_many_stops, within_limit],
        direct_only=False, max_stops=1)

    out = verification.verify_result(storage, rid)

    assert out["ok"] is True
    updated = storage.get_result(rid)
    prices = {p["origin"]: p["price"] for p in updated["participants"]}
    assert prices == {"BGY": 70, "RIX": 50}
    assert updated["grand_total"] == 120


def test_recheck_without_saved_search_keeps_old_behavior(tmp_path, monkeypatch):
    provider = _FakeProvider({
        "BGY": _flight("BGY", 50, stops=1),
        "RIX": _flight("RIX", 40, stops=1),
    })
    storage, rid = _setup(tmp_path, monkeypatch, [provider])
    # Legacy CLI rows have no linked search record.
    with storage._get_connection() as conn:
        conn.execute("UPDATE results SET search_id = '' WHERE id = ?", (rid,))
        conn.commit()

    out = verification.verify_result(storage, rid)

    assert out["ok"] is True
    assert storage.get_result(rid)["total_price"] == 90
