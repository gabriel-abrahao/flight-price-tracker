"""Filtered daily minimum over the collected itineraries, and a compact export for the dashboard.

    python -m fptracker.analysis --route BER-GIG --mode round_trip --max-stops 1 --max-hours 24
    python -m fptracker.analysis --export fares.csv
"""
from __future__ import annotations

import argparse
import csv
import gzip
from pathlib import Path

EXPORT_COLUMNS = ["day", "dtd", "provider", "route", "trip", "mode", "price", "stops", "hours",
                  "layover_h", "dep_hour", "overnight", "self_transfer", "airlines", "via"]


# Sources name airlines differently (IATA code, local name, operating subsidiary); map them to one name.
_AIRLINES = {
    "Air France": ("AF", "Air France HOP", "HOP!"), "KLM": ("KL", "KLM Cityhopper"),
    "Gol": ("G3", "GOL", "Gol Transportes Aéreos"),
    "LATAM": ("LA", "LATAM Airlines", "TAM Airlines", "LATAM Brasil", "LATAM Chile", "Latam Airlines Group",
              "Latam Airlines Brasil", "Latam Airlines Brasil For Latam Airlines Group",
              "Latam Airlines Brasil for Latam Airlines Group"),
    "Lufthansa": ("LH", "Lufthansa City Airlines"), "TAP": ("TP", "Tap Air Portugal", "TAP Air Portugal"),
    "Swiss": ("LX", "SWISS", "Swiss International Air Lines"), "British Airways": ("BA", "BA CityFlyer", "BA Cityflyer"),
    "Azul": ("AD", "Azul Brazilian Airlines"), "Iberia": ("IB",), "ITA": ("AZ", "ITA Airways"),
    "Eurowings": ("EW", "Eurowings Europe"), "Turkish": ("TK", "Turkish Airlines"), "United": ("UA", "United Airlines"),
    "Copa": ("CM", "COPA", "Copa Airlines"), "Air Europa": ("UX",), "easyJet": ("U2", "easyJet Europe"),
    "Ryanair": ("FR",), "American": ("AA",), "Air Canada": ("AC",),
}
_ALIAS = {alias: name for name, aliases in _AIRLINES.items() for alias in aliases}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _worst(*values):
    known = [x for x in map(_num, values) if x is not None]
    return max(known) if known else None


def _rows(data_dir):
    for f in sorted(Path(data_dir).glob("tables/itineraries/*/*/*.csv.gz")):
        with gzip.open(f, "rt", newline="", encoding="utf-8") as fh:
            yield from csv.DictReader(fh)


def load_options(data_dir="data"):
    """One record per flight option, keeping only the last run of each day per provider and search.

    Stops, hours and layover are the worse of the two directions. Some sources give no return-leg
    details for round trips; those are then judged on the outbound leg only.
    """
    latest, options = {}, []
    for r in _rows(data_dir):
        price = _num(r.get("price"))
        if price is None or "exact_date=0" in (r.get("extensions") or ""):
            continue
        day = r["query_ts_utc"][:10]
        key = (r["provider"], r["search_id"], day)
        latest[key] = max(latest.get(key, ""), r["run_id"])
        stops = _worst(r.get("out_n_stops"), r.get("in_n_stops"))
        minutes = _worst(r.get("out_duration_min"), r.get("in_duration_min"))
        layover = _worst(*((r.get("out_layover_min") or "").split("|") + (r.get("in_layover_min") or "").split("|")))
        dep = r.get("out_departure_time") or ""
        options.append((key, r["run_id"], {
            "day": day,
            "dtd": int(float(r["days_to_departure"])),
            "provider": r["provider"],
            "route": r["route_id"],
            "trip": r["trip_id"],
            "mode": r["mode"],
            "price": round(price),
            "stops": "" if stops is None else int(stops),
            "hours": "" if minutes is None else round(minutes / 60, 1),
            "layover_h": "" if layover is None else round(layover / 60, 1),
            "dep_hour": int(dep[11:13]) if len(dep) >= 13 and dep[11:13].isdigit() else "",
            "overnight": int((r.get("out_overnight_layover") or "").lower() in ("1", "1.0", "true")),
            "self_transfer": int((r.get("self_transfer") or "").lower() in ("1", "1.0", "true")),
            "airlines": "|".join(sorted({_ALIAS.get(a, a) for c in (r.get("out_airlines"), r.get("in_airlines"))
                                         for a in (c or "").split("|") if a})),
            "via": r.get("out_route") or "",
        }))
    return [o for key, run_id, o in options if latest[key] == run_id]


def matches(o, max_stops=None, max_hours=None, max_layover_h=None, no_self_transfer=False):
    # An unknown value fails a limit, so a filtered minimum never includes unchecked options.
    for value, limit in ((o["stops"], max_stops), (o["hours"], max_hours), (o["layover_h"], max_layover_h)):
        if limit is not None and (value == "" or value > limit):
            return False
    return not (no_self_transfer and o["self_transfer"])


def filtered_daily_min(options, route=None, trip=None, mode=None, **limits):
    """{(day, route, trip, mode): cheapest price} among the options that pass the filters."""
    best = {}
    for o in options:
        if (route and o["route"] != route) or (trip and o["trip"] != trip) or (mode and o["mode"] != mode):
            continue
        if not matches(o, **limits):
            continue
        key = (o["day"], o["route"], o["trip"], o["mode"])
        best[key] = min(best.get(key, o["price"]), o["price"])
    return dict(sorted(best.items()))


def export(options, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, EXPORT_COLUMNS)
        w.writeheader()
        w.writerows(options)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", default="data")
    p.add_argument("--export", metavar="CSV", help="write all options to one compact CSV")
    p.add_argument("--route")
    p.add_argument("--trip")
    p.add_argument("--mode")
    p.add_argument("--max-stops", type=int)
    p.add_argument("--max-hours", type=float)
    p.add_argument("--max-layover-h", type=float)
    p.add_argument("--no-self-transfer", action="store_true")
    a = p.parse_args()
    options = load_options(a.data_dir)
    if a.export:
        export(options, a.export)
        print(f"{len(options)} options -> {a.export}")
        return
    result = filtered_daily_min(options, a.route, a.trip, a.mode, max_stops=a.max_stops, max_hours=a.max_hours,
                                max_layover_h=a.max_layover_h, no_self_transfer=a.no_self_transfer)
    for (day, route, trip, mode), price in result.items():
        print(day, route, trip, mode, price, sep=",")


if __name__ == "__main__":
    main()
