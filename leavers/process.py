"""Decides what to do with each person on the list."""

import logging
from dataclasses import dataclass

from selenium.common.exceptions import WebDriverException

from .validate import find_problems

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

log = logging.getLogger("leavers")


@dataclass(frozen=True)
class Result:
    line: int
    employee_no: str
    end_date: str
    status: str
    detail: str = ""


def process_one(site, leaver, dry_run=False):
    """Returns (status, detail) for one person."""
    employee = site.find(leaver.employee_no)
    if employee is None:
        return REVIEW, "the employee number is not in the system"
    if employee.employee_no != leaver.employee_no:
        return REVIEW, "the system opened a different employee"
    if employee.name.casefold() != leaver.name.casefold():
        return REVIEW, "the name does not match the system"
    # Someone with a salary has worked here and gets an end date. Without a salary they never started.
    end_date = leaver.end_date if employee.has_salary else ""
    status = ENDED if employee.has_salary else NEVER_STARTED
    if employee.contract_status not in (ACTIVE, status):
        return REVIEW, f"the contract status is already {employee.contract_status}"
    if employee.end_date and employee.end_date != end_date:
        return REVIEW, f"the system already has another end date, {employee.end_date}"
    if end_date and end_date < employee.start_date:
        return REVIEW, f"the end date is before the start date, {employee.start_date}"
    if (employee.end_date, employee.contract_status) == (end_date, status):
        return ALREADY_DONE, ""
    if dry_run:
        return READY, status

    # The two parts are saved separately. Only save what is missing, so a half-finished person can be completed.
    if employee.end_date != end_date:
        site.set_end_date(end_date)
    if employee.contract_status != status:
        site.set_contract_status(status)
    saved = site.find(leaver.employee_no)
    if saved is None or (saved.end_date, saved.contract_status) != (end_date, status):
        return FAILED, "the changes were not stored correctly"
    return REGISTERED, f"{status}, read back and checked"


def process_with_retry(site, leaver, dry_run=False):
    """Tries again after a browser error.

    A new attempt starts by looking the person up. If the first attempt was saved before the
    error, the change is already there and is not saved a second time.
    """
    for attempt in range(1, ATTEMPTS + 1):
        try:
            status, detail = process_one(site, leaver, dry_run)
        except WebDriverException as error:
            log.warning("Line %s, attempt %s: %s", leaver.line, attempt, type(error).__name__)
            continue
        if attempt > 1 and status == ALREADY_DONE:
            return REGISTERED, "found in the system after an error"
        return status, detail
    return FAILED, f"browser error in all {ATTEMPTS} attempts"


def process_all(site, leavers, dry_run=False):
    problems = find_problems(leavers)
    results = []
    failures = 0
    for leaver in leavers:
        if leaver.line in problems:
            status, detail = REVIEW, problems[leaver.line]
        elif failures >= MAX_FAILURES_IN_A_ROW:
            status, detail = NOT_TRIED, f"stopped after {MAX_FAILURES_IN_A_ROW} failures in a row"
        else:
            status, detail = process_with_retry(site, leaver, dry_run)
            failures = failures + 1 if status == FAILED else 0
        # The log and the report use employee numbers, never names.
        log.info("Line %s, employee %s: %s%s", leaver.line, leaver.employee_no, status, f", {detail}" if detail else "")
        results.append(Result(leaver.line, leaver.employee_no, leaver.end_date, status, detail))
    return results
