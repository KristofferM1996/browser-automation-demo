"""Runs the list of 1000 people in real browsers, and saves how long it took for the web page.

python scripts/time_big_list.py 8     with eight browsers
"""

import argparse
import json
import os
import platform
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from demo_site.server import DATA, DemoSite, read_employees  # noqa: E402
from leavers.hr_site import open_sites  # noqa: E402
from leavers.process import process_all  # noqa: E402
from leavers.validate import read_list  # noqa: E402

STATUSES = ["registered", "already done", "needs review", "failed", "not tried"]


def find_mistakes(results, leavers, employees):
    """Reads the website itself, not only the report. Returns the employee numbers that are wrong."""
    before, wrong = read_employees(), []
    for result, leaver in zip(results, leavers, strict=True):
        number = leaver.employee_no
        expected = dict(before[number])
        if result.status == "registered":
            ended = {"end_date": leaver.end_date, "contract_status": "Ended"}
            expected |= ended if expected["monthly_salary"] else {"contract_status": "Never started"}
        if result.status in ("failed", "not tried") or employees[number] != expected:
            wrong.append(number)
    return wrong


def main(number, path):
    leavers = read_list(DATA.with_name("leavers-1000.csv"))
    finished = {}
    with DemoSite().start() as site:
        start = time.monotonic()
        with open_sites(number, site.url) as sites:
            # The clock includes opening the browsers.
            results = process_all(
                sites,
                leavers,
                on_result=lambda result: finished.setdefault(result.line, time.monotonic() - start),
            )
    count = Counter(result.status for result in results)
    print(f"{len(results)} rows in {max(finished.values()):.0f} s with {number} browsers. {dict(count)}")
    wrong = find_mistakes(results, leavers, site.employees)
    if wrong:
        raise SystemExit(f"Not saved, because these are wrong in the website: {', '.join(wrong)}")
    data = {
        "browsers": number,
        "date": f"{date.today()}",
        "computer": f"{platform.system()} {platform.release()}, {os.cpu_count()} processor threads",
        "website_delay": site.delay,
        "saves": len(site.saves),
        "count": count,
        # For each row in the order of the list: when it was done, in tenths of a second, and the result
        "done": [[round(finished[r.line] * 10), STATUSES.index(r.status)] for r in results],
    }
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"Saved {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Measure the list of 1,000 people")
    parser.add_argument("browsers", type=int, choices=range(1, 17), metavar="BROWSERS", help="from 1 to 16")
    parser.add_argument("--save", type=Path, help="default: site/run-BROWSERS.json")
    args = parser.parse_args()
    main(args.browsers, args.save or ROOT / "site" / f"run-{args.browsers}.json")
