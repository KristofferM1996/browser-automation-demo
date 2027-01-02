import argparse
import logging
import sys
import time
from collections import Counter
from collections.abc import Sequence
from contextlib import nullcontext
from pathlib import Path

from .hr_site import BROWSERS, open_sites
from .process import FAILED, NOT_TRIED, Result, process_all
from .progress import Progress
from .report import Report, read_finished
from .validate import find_problems, read_list


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="leavers", description="Register leavers from a list in the demo HR site")
    parser.add_argument("list", type=Path, help="CSV file with employee_no, name and end_date")
    parser.add_argument("--url", help="address of a running demo site (default: start one)")
    parser.add_argument("--dry-run", action="store_true", help="check everything, but save nothing")
    parser.add_argument("--resume", type=Path, metavar="REPORT", help="skip everyone who is finished in this report")
    parser.add_argument("--browser", choices=list(BROWSERS), default="chrome")
    parser.add_argument("--browsers", type=int, default=1, help="browsers that share the work (default: 1)")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args(arguments)
    if not 1 <= args.browsers <= 16:
        parser.error("--browsers must be from 1 to 16")
    try:
        leavers = read_list(args.list)
        done = read_finished(args.resume) if args.resume else set()
    except (OSError, ValueError) as error:
        parser.error(str(error))

    args.output.mkdir(parents=True, exist_ok=True)
    progress = Progress(len(leavers)) if sys.stderr.isatty() else None
    handlers = [progress or logging.StreamHandler(), logging.FileHandler(args.output / "run.log", encoding="utf-8")]
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers, force=True
    )
    logging.getLogger("urllib3").setLevel(logging.ERROR)  # the program explains a lost browser itself

    problems = find_problems(leavers)
    need_browser = sum(
        leaver.line not in problems and (leaver.employee_no, leaver.end_date) not in done for leaver in leavers
    )
    start = time.monotonic()
    report = Report(args.output)

    def finished(result: Result) -> None:
        report.add(result)
        if progress:
            progress.step()

    interrupted = False
    try:
        with demo_site() if need_browser and not args.url else nullcontext() as demo:
            url = demo.url if demo else args.url
            with open_sites(min(args.browsers, need_browser), url, args.browser, args.show) as sites:
                process_all(sites, leavers, args.dry_run, finished, done)
    except KeyboardInterrupt:
        interrupted = True
    finally:
        # Also after an unexpected error, so there is always a report of what was saved.
        files = report.finish()
        if progress:
            progress.clear()
        minutes, seconds = divmod(round(time.monotonic() - start), 60)
        print(f"\n{len(report.results)} rows in {minutes} min {seconds} s")
        for path in files:
            print(f"Report: {path}")
        count = Counter(result.status for result in report.results)
        for status, number in count.most_common():
            print(f"  {number:3}  {status}")
        unfinished = count[FAILED] + count[NOT_TRIED]
        if unfinished:
            print(f"To take the rest later, run the same command with --resume {report.path}")
    if interrupted:
        return 130
    return 1 if unfinished else 0


def demo_site():
    from demo_site.server import DemoSite

    return DemoSite().start()


if __name__ == "__main__":
    sys.exit(main())
