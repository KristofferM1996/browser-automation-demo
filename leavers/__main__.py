import argparse
import csv
import logging
import sys
from collections import Counter
from dataclasses import astuple, fields
from datetime import datetime
from pathlib import Path

from .hr_site import HrSite, open_browser
from .process import FAILED, NOT_TRIED, Result, process_all
from .validate import read_list


def write_report(results, folder):
    path = folder / f"report-{datetime.now():%Y%m%d-%H%M%S}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(field.name for field in fields(Result))
        writer.writerows(astuple(result) for result in results)
    return path


def main():
    parser = argparse.ArgumentParser(prog="leavers", description="Register end dates from a list in the demo HR site")
    parser.add_argument("list", type=Path, help="CSV file with employee_no, name and end_date")
    parser.add_argument("--url", help="address of a running demo site (default: start one)")
    parser.add_argument("--dry-run", action="store_true", help="check everything, but save nothing")
    parser.add_argument("--browser", choices=["chrome", "edge"], default="chrome")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(args.output / "run.log", encoding="utf-8")],
    )
    try:
        leavers = read_list(args.list)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    url = args.url
    if not url:
        from demo_site.server import DemoSite

        url = DemoSite().start().url
    driver = open_browser(args.browser, args.show)
    try:
        results = process_all(HrSite(driver, url), leavers, args.dry_run)
    finally:
        driver.quit()

    print(f"\nReport: {write_report(results, args.output)}")
    for status, number in Counter(result.status for result in results).most_common():
        print(f"  {number:3}  {status}")
    return 1 if any(result.status in (FAILED, NOT_TRIED) for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
