"""Runs the list of 1000 people in real browsers, and saves how long it took for the web page.

python scripts/time_big_list.py 8     with eight browsers
"""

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

from demo_site.server import DATA, DemoSite  # noqa: E402
from leavers.__main__ import open_browsers  # noqa: E402
from leavers.hr_site import HrSite  # noqa: E402
from leavers.process import process_all  # noqa: E402
from leavers.validate import read_list  # noqa: E402

STATUSES = ["registered", "already done", "needs review", "failed", "not tried"]


def main(number):
    leavers = read_list(DATA.with_name("leavers-1000.csv"))
    site = DemoSite().start()
    finished = {}
    start = time.monotonic()
    with open_browsers(number) as drivers:
        # The clock includes opening the browsers.
        results = process_all(
            [HrSite(driver, site.url) for driver in drivers],
            leavers,
            on_result=lambda result: finished.setdefault(result.line, time.monotonic() - start),
        )
    count = Counter(result.status for result in results)
    # Read the website itself, not only the report.
    for result, leaver in zip(results, leavers, strict=True):
        person = site.employees[leaver.employee_no]
        if result.status == "registered":
            expected = (leaver.end_date, "Ended") if person["monthly_salary"] else ("", "Never started")
            assert (person["end_date"], person["contract_status"]) == expected, leaver
    path = ROOT / "site" / f"run-{number}.json"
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
    print(f"{len(results)} rows in {max(finished.values()):.0f} s with {number} browsers. {dict(count)}")


if __name__ == "__main__":
    main(int(sys.argv[1]))
