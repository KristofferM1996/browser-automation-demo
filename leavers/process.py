"""Decides what to do with each person on the list."""

import logging
import threading
import unicodedata
from collections.abc import Callable, Collection, Sequence
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from .errors import BrowserLost, SiteError
from .validate import Leaver, find_problems, is_iso_date, shown_date, shown_number

REGISTERED = "registered"
READY = "ready"  # dry run: would have been registered
ALREADY_DONE = "already done"
REVIEW = "needs review"
FAILED = "failed"
NOT_TRIED = "not tried"

# Contract statuses in the HR system
ACTIVE = "Active"
ENDED = "Ended"
NEVER_STARTED = "Never started"

ATTEMPTS = 2
MAX_FAILURES_IN_A_ROW = 3
# Someone who has been employed longer than this should have had a salary.
MAX_DAYS_WITHOUT_SALARY = 90

log = logging.getLogger("leavers")


@dataclass(frozen=True)
class Employee:
    """What the HR website shows about one person."""

    employee_no: str
    name: str
    start_date: str
    contract_status: str
    has_salary: bool
    end_date: str = ""


class Site(Protocol):
    def find(self, employee_no: str) -> Employee | None: ...
    def set_end_date(self, end_date: str) -> None: ...
    def set_contract_status(self, status: str) -> None: ...
    def restart(self) -> None:
        """Opens a new browser after BrowserLost. Raises BrowserLost if that is not possible."""


@dataclass(frozen=True)
class Result:
    line: int
    employee_no: str
    end_date: str  # in the list
    status: str
    detail: str = ""
    end_date_before: str = ""
    end_date_after: str = ""
    contract_before: str = ""
    contract_after: str = ""
    attempts: int = 0


@dataclass
class Visit:
    """What is known about one person, over all the attempts."""

    attempts: int = 0
    before: Employee | None = None
    after: Employee | None = None
    tried_to_save: bool = False

    def result(self, leaver: Leaver, status: str, detail: str = "") -> Result:
        unknown = "unknown" if self.tried_to_save else ""
        return Result(
            leaver.line,
            shown_number(leaver.employee_no),
            shown_date(leaver.end_date),
            status,
            detail,
            self.before.end_date if self.before else "",
            self.after.end_date if self.after else unknown,
            self.before.contract_status if self.before else "",
            self.after.contract_status if self.after else unknown,
            self.attempts,
        )

    def failed(self, leaver: Leaver, reason: str) -> Result:
        check = ". Something may have been saved, so check this person" if self.tried_to_save else ""
        return self.result(leaver, FAILED, reason + check)


def same_name(one: str, other: str) -> bool:
    """Capital letters, extra spaces and the two ways to store å do not make it another name."""
    first, second = (" ".join(unicodedata.normalize("NFC", name).casefold().split()) for name in (one, other))
    return first == second


def process_one(site: Site, leaver: Leaver, dry_run: bool, visit: Visit) -> tuple[str, str]:
    """Returns (status, detail) for one person."""
    employee = site.find(leaver.employee_no)
    if employee is None:
        return REVIEW, "the employee number is not in the system"
    if employee.employee_no != leaver.employee_no:
        return REVIEW, "the system opened a different employee"
    if not same_name(employee.name, leaver.name):
        return REVIEW, "the name does not match the system"
    visit.before = visit.before or employee
    visit.after = employee
    # Someone with a salary has worked here and gets an end date. Without a salary they never started.
    end_date = leaver.end_date if employee.has_salary else ""
    status = ENDED if employee.has_salary else NEVER_STARTED
    if employee.contract_status not in (ACTIVE, status):
        return REVIEW, f"the contract status is already {employee.contract_status}"
    if employee.end_date and employee.end_date != end_date:
        return REVIEW, f"the system already has another end date, {employee.end_date}"
    if not is_iso_date(employee.start_date):
        return REVIEW, "the start date in the system is missing or is not a date"
    if end_date and end_date < employee.start_date:
        return REVIEW, f"the end date is before the start date, {employee.start_date}"
    if (employee.end_date, employee.contract_status) == (end_date, status):
        if visit.tried_to_save:
            return REGISTERED, "found in the system after an error"
        return ALREADY_DONE, ""
    days = (date.fromisoformat(leaver.end_date) - date.fromisoformat(employee.start_date)).days
    if not employee.has_salary and days > MAX_DAYS_WITHOUT_SALARY:
        return REVIEW, f"no salary is registered, but the start date was {employee.start_date}"
    if dry_run:
        return READY, status

    # The two parts are saved separately. Only save what is missing, so a half-finished person can be completed.
    visit.tried_to_save, visit.after = True, None
    if employee.end_date != end_date:
        site.set_end_date(end_date)
    if employee.contract_status != status:
        site.set_contract_status(status)
    saved = site.find(leaver.employee_no)
    if saved is None or saved.employee_no != leaver.employee_no or not same_name(saved.name, leaver.name):
        return FAILED, "another person was opened when the changes were checked, so check this person"
    visit.after = saved
    if (saved.end_date, saved.contract_status) != (end_date, status):
        return FAILED, "the changes were not stored correctly"
    return REGISTERED, f"{status}, read back and checked"


def process_with_retry(
    site: Site,
    leaver: Leaver,
    dry_run: bool = False,
    stopped: Callable[[], bool] = lambda: False,
    visit: Visit | None = None,
) -> Result:
    """Tries again after an error, unless the whole run has been stopped in the meantime.

    A new attempt starts by looking the person up. If the first attempt was saved before the
    error, the change is already there and is not saved a second time.
    """
    visit = visit or Visit()
    reason = ""
    while visit.attempts < ATTEMPTS and not (visit.attempts and stopped()):
        visit.attempts += 1
        try:
            return visit.result(leaver, *process_one(site, leaver, dry_run, visit))
        except SiteError as error:
            reason = error.reason
            log.warning("Line %s, attempt %s: %s", leaver.line, visit.attempts, reason)
            if isinstance(error, BrowserLost):
                try:
                    site.restart()
                except BrowserLost:
                    break
    return visit.failed(leaver, f"{reason}, {visit.attempts} {'attempt' if visit.attempts == 1 else 'attempts'}")


def process_all(
    sites: Site | Sequence[Site],
    leavers: list[Leaver],
    dry_run: bool = False,
    on_result: Callable[[Result], None] | None = None,
    done: Collection[tuple[str, str]] = (),
) -> list[Result]:
    """`sites` is one browser, or a list of browsers that share the work.

    Two browsers can never work on the same person, because nobody who is listed twice is used.
    `on_result` gets each result as soon as it is ready, and every row gets one, also if the run is interrupted.
    `done` has (employee number, end date) for people who were finished in an earlier run.
    """
    browsers = list(sites) if isinstance(sites, Sequence) else [sites]
    problems = find_problems(leavers)
    rows = iter(enumerate(leavers))
    results: dict[int, Result] = {}
    lock = threading.Lock()
    stop = threading.Event()
    why_stopped = ""
    failures = 0
    working = len(browsers)

    def stop_run(reason: str) -> None:
        """Once the run has stopped, it stays stopped."""
        nonlocal why_stopped
        if not stop.is_set():
            why_stopped = reason
            stop.set()

    def record(place: int, result: Result) -> None:
        results[place] = result
        # The log and the report use employee numbers, never names.
        detail = f", {result.detail}" if result.detail else ""
        log.info("Line %s, employee %s: %s%s", result.line, result.employee_no, result.status, detail)
        if on_result:
            on_result(result)

    def without_browser(leaver: Leaver) -> Result | None:
        if leaver.line in problems:
            return Visit().result(leaver, REVIEW, problems[leaver.line])
        if (leaver.employee_no, leaver.end_date) in done:
            return Visit().result(leaver, ALREADY_DONE, "finished in the earlier run")
        if stop.is_set():
            return Visit().result(leaver, NOT_TRIED, why_stopped)
        return None

    def work(site: Site | None) -> None:
        nonlocal failures, working
        while True:
            with lock:
                place, leaver = next(rows, (None, None))
                if place is None or leaver is None:
                    return
                result = without_browser(leaver)
                if result:
                    record(place, result)
                    continue
            if site is None:
                raise ValueError("A browser is needed for this list")
            visit = Visit()
            try:
                result = process_with_retry(site, leaver, dry_run, stop.is_set, visit)
            except BaseException:
                with lock:
                    record(place, visit.failed(leaver, "the run was interrupted"))
                raise
            with lock:
                record(place, result)
                failures = failures + 1 if result.status == FAILED else 0
                if failures >= MAX_FAILURES_IN_A_ROW:
                    stop_run(f"stopped after {MAX_FAILURES_IN_A_ROW} failures in a row")
                if getattr(site, "lost", False):  # no new browser could be opened, so the others take the rest
                    working -= 1
                    if working:
                        return
                    stop_run("stopped because no browser could be opened")

    def guarded(site: Site | None) -> None:
        try:
            work(site)
        except BaseException:
            stop_run("the run was interrupted")  # the other browsers must not go on without a report
            raise

    try:
        if len(browsers) < 2:  # also the web page, where Python has no threads
            guarded(browsers[0] if browsers else None)
        else:
            with ThreadPoolExecutor(len(browsers)) as pool:
                tasks = [pool.submit(guarded, site) for site in browsers]
                try:
                    while wait(tasks, timeout=0.5).not_done:  # the timeout lets Ctrl+C through on Windows
                        pass
                except BaseException:
                    stop_run("the run was interrupted")
                    raise
            for task in tasks:
                task.result()
    finally:
        with lock:
            for place, leaver in enumerate(leavers):
                if place not in results:
                    record(place, without_browser(leaver) or Visit().result(leaver, NOT_TRIED, why_stopped))
    return [results[place] for place in range(len(leavers))]
