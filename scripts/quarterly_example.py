"""Build two reproducible synthetic CSVs for the quarterly backtest."""
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

FIRST = date(2025, 11, 1)
LAST = date(2026, 9, 30)
# Campaigns are specified in the plan before any realized sales are generated.
OFFERS = [
    ("R1", "D1", "2026-01-16", 10), ("R2", "D1", "2026-02-06", 20),
    ("R1", "D2", "2026-02-20", 20), ("R2", "D2", "2026-03-13", 10),
    ("R1", "D1", "2026-04-17", 15), ("R2", "D1", "2026-05-01", 10),
    ("R1", "D2", "2026-05-15", 20), ("R2", "D2", "2026-06-05", 15),
    ("R1", "D1", "2026-07-17", 25), ("R2", "D1", "2026-07-17", 15),
    ("R1", "D2", "2026-08-14", 10), ("R2", "D2", "2026-09-04", 20),
]


def example():
    plans = []
    history = []
    for series, (chain, item) in enumerate([("R1", "D1"), ("R1", "D2"), ("R2", "D1"), ("R2", "D2")]):
        ticket, contents = (500, 40) if item == "D1" else (700, 60)
        schedule = {}
        for i, (retailer, sku, start, percent) in enumerate(OFFERS, 1):
            if (chain, item) == (retailer, sku):
                for offset in range(3):
                    schedule[date.fromisoformat(start) + timedelta(days=offset)] = (f"C{i:02}", percent)
        for i in range((LAST - FIRST).days + 1):
            day = FIRST + timedelta(days=i)
            event, depth = schedule.get(day, ("", 0))
            offer = ticket * (100 - depth) // 100 if depth else ""
            row = dict(market="DEMO", ccy="INR", family="diapers", date=day.isoformat(),
                       chain=chain, item=item, price_cut=int(bool(depth)), bonus=0,
                       ticket=ticket, offer=offer, event=event)
            if event:
                quarter = day.replace(month=1 + 3 * ((day.month - 1) // 3), day=1)
                plans.append(dict(row, planned_on=(quarter - timedelta(days=14)).isoformat()))
            weekday = [16, 15, 16, 17, 20, 24, 18][day.weekday()]
            base = weekday + series * 3 + (i * 13 + series) % 5 - 2
            packs = base + round(base * depth * (2 + series % 2) / 100)
            if any(day - timedelta(days=k) in schedule for k in (1, 2)) and not event:
                packs -= 2
            paid = (offer or ticket) - 10
            history.append(dict(row, label="Pine", segment="small", packs=packs, amount=packs * paid,
                                pieces=packs * contents, usual=ticket - 10, contents=contents, stores=8))
    return history, plans


def write_example(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in zip(("sales", "plans"), example(), strict=True):
        with (folder / f"{name}.csv").open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    write_example(Path(sys.argv[1]))
