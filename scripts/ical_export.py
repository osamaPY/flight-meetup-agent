"""v5: iCal export - generate .ics calendar file for a chosen deal.

Usage: python scripts/ical_export.py <result_id>
Saves to data/flight_meetup.ics - importable into Google Calendar, Apple Calendar, Outlook.
"""

import sys
import os
import json
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import src.utils.compat  # noqa

from src.core.storage import Storage
from src.core.airports import CANDIDATE_DESTINATIONS


ICAL_TEMPLATE = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Flight Meet Agent//flight_optimizer//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
BEGIN:VEVENT
UID:{uid}
DTSTAMP:{dtstamp}
DTSTART;VALUE=DATE:{dtstart}
DTEND;VALUE=DATE:{dtend}
SUMMARY:{summary}
DESCRIPTION:{description}
LOCATION:{location}
TRANSP:OPAQUE
END:VEVENT
END:VCALENDAR"""


def _city(iata: str) -> str:
    for a in CANDIDATE_DESTINATIONS:
        if a.iata == iata:
            return f"{a.city}, {a.country}"
    return iata


def _fmt_date(date_str: str) -> str:
    """2026-07-25 → 20260725"""
    return date_str.replace("-", "")


def _escape_text(value: str) -> str:
    """Escape a TEXT value per RFC 5545."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold_line(line: str) -> str:
    """Fold one content line to at most 75 octets per physical line."""
    folded = []
    current = ""
    current_bytes = 0
    for char in line:
        size = len(char.encode("utf-8"))
        if current_bytes + size > 75:
            folded.append(current)
            current = " " + char
            current_bytes = 1 + size
        else:
            current += char
            current_bytes += size
    folded.append(current)
    return "\r\n".join(folded)


def export_deal(result_id: int, output_path: str = "data/flight_meetup.ics"):
    storage = Storage()
    with storage._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT destination, total_price, outbound_date, return_date,
                   a_origin, a_price, b_origin, b_price, participants_json,
                   flight_airlines, flight_numbers, grand_total,
                   hotel_name, hotel_price, confidence_label
            FROM results WHERE id = ?
        """, (result_id,))
        row = cursor.fetchone()

    if not row:
        print(f"No result found with id={result_id}")
        return

    (dest, total, out, ret, a_org, a_p, b_org, b_p, participants_json,
     airlines, _flight_nos, grand, h_name, h_price, conf) = row

    try:
        parsed = json.loads(participants_json) if participants_json else []
    except (TypeError, ValueError):
        parsed = []
    participants = []
    if isinstance(parsed, list):
        participants = [p for p in parsed if isinstance(p, dict)]

    dest_name = _city(dest)
    out_dt = datetime.strptime(out, "%Y-%m-%d")
    ret_dt = datetime.strptime(ret, "%Y-%m-%d")
    nights = (ret_dt - out_dt).days

    summary = f"Flight Meet: {dest_name}"
    description_lines = [
        f"Flight Meetup in {dest_name}",
        "",
        f"Dates: {out} → {ret} ({nights} nights)",
    ]
    if participants:
        for p in participants:
            label = p.get("label") or "Traveller"
            origin = p.get("origin") or "?"
            try:
                price = float(p.get("price", 0) or 0)
            except (TypeError, ValueError):
                price = 0.0
            description_lines.append(f"{label} ({origin}): EUR {price:.0f}")
    else:
        description_lines += [
            f"Person A ({a_org}): EUR {a_p:.0f}",
            f"Person B ({b_org}): EUR {b_p:.0f}",
        ]
    description_lines += [
        f"Total flights: EUR {total:.0f}",
        f"Grand total: EUR {grand or total:.0f}",
        f"Airlines: {airlines or 'various'}",
        f"Confidence: {conf or 'N/A'}",
    ]
    if h_name:
        hotel = f"Hotel: {h_name}"
        if h_price is not None:
            hotel += f" (~EUR {h_price:.0f}/night)"
        description_lines.append(hotel)
    description = "\n".join(description_lines)

    ical = ICAL_TEMPLATE.format(
        uid=f"flight-meetup-{result_id}@flight-optimizer.local",
        dtstamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        dtstart=_fmt_date(out),
        dtend=_fmt_date((ret_dt + timedelta(days=1)).strftime("%Y-%m-%d")),
        summary=_escape_text(summary),
        description=_escape_text(description),
        location=_escape_text(f"{dest} - {dest_name}"),
    )
    ical = "\r\n".join(_fold_line(line) for line in ical.split("\n"))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(ical)
    print(f"iCal saved to {output_path}")
    print(f"  {summary}")
    print(f"  {out} → {ret}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        # Show latest deal
        storage = Storage()
        with storage._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM results ORDER BY timestamp DESC LIMIT 1"
            )
            row = cursor.fetchone()
        if row:
            print(f"Latest result ID: {row[0]}")
            print(f"Usage: python scripts/ical_export.py {row[0]}")
        else:
            print("No results. Run a search first.")
    else:
        export_deal(int(sys.argv[1]))
