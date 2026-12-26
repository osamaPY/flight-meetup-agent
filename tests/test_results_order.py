"""Stored search results must come back in the same order as
scoring.rank_results, so the bot list and shared page match the engine."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import src.utils.compat  # noqa

from src.core.scoring import GroupMeetupResult, ParticipantFlight, rank_results
from src.core.storage import Storage


def _result(dest, grand, confidence, gap=0.0, stops=0):
    return GroupMeetupResult(
        destination=dest,
        outbound_date="2026-08-03",
        return_date="2026-08-06",
        participants=[
            ParticipantFlight(label="You", origin="BGY", price=grand / 2, stops=stops),
            ParticipantFlight(label="Sara", origin="RIX", price=grand / 2),
        ],
        total_price=grand,
        grand_total=grand,
        transfer_cost=0,
        bag_cost=0,
        nights=3,
        confidence_label=confidence,
        arrival_gap_hours=gap,
    )


def test_search_results_order_matches_rank_results(tmp_path):
    storage = Storage(db_path=str(tmp_path / "t.db"))
    results = [
        _result("VIE", 100.0, "SINGLE_SOURCE"),   # effective 140
        _result("BCN", 110.0, "HIGH"),            # effective 110
        _result("MXP", 90.0, ""),                 # effective 90
        _result("PRG", 110.0, "HIGH", gap=2.0),   # ties BCN on cost, worse gap
        _result("FCO", 120.0, "MEDIUM"),          # effective 135
    ]
    for res in results:
        storage.save_group_result("sid", res)

    expected = [r.destination for r in rank_results(results)]
    actual = [r["destination"] for r in storage.get_search_results("sid")]

    assert actual == expected


def test_city_detail_keeps_best_confidence_adjusted_deal(tmp_path):
    storage = Storage(db_path=str(tmp_path / "t.db"))
    single = _result("VIE", 100.0, "SINGLE_SOURCE")
    high = _result("VIE", 110.0, "HIGH")
    storage.save_group_result("sid", single)
    storage.save_group_result("sid", high)

    assert [r.confidence_label for r in rank_results([single, high])] == ["HIGH"]
    # Deduping by city at display time takes the first row per city.
    rows = storage.get_search_results("sid")
    assert rows[0]["confidence_label"] == "HIGH"


def test_purge_keeps_best_ranked_deal_per_city(tmp_path):
    storage = Storage(db_path=str(tmp_path / "t.db"))
    storage.save_group_result("sid", _result("VIE", 100.0, "SINGLE_SOURCE"))
    storage.save_group_result("sid", _result("VIE", 110.0, "HIGH"))

    assert storage.purge_city_duplicates(search_id="sid") == 1
    rows = storage.get_search_results("sid")
    assert len(rows) == 1
    assert rows[0]["confidence_label"] == "HIGH"
