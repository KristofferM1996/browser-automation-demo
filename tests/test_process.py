"""The rules, tested with a fake site so no browser is needed."""

import threading
from dataclasses import replace

import pytest

from leavers.errors import BrowserLost, SiteTimeout
from leavers.process import (
    ALREADY_DONE,
    FAILED,
    NOT_TRIED,
    READY,
    REGISTERED,
    REVIEW,
    Employee,
    process_all,
    process_with_retry,
)
from leavers.validate import Leaver

NORA = Employee("1", "Nora Eksempel", "2020-01-01", "Active", has_salary=True)
NO_SALARY = replace(NORA, has_salary=False, start_date="2026-11-01")
ENDED = replace(NORA, end_date="2026-11-30", contract_status="Ended")
ROW = Leaver(2, "1", "Nora Eksempel", "2026-11-30")
ROWS = [Leaver(line, str(line), "Nora Eksempel", "2026-11-30") for line in range(2, 8)]
EVERYONE = [replace(NORA, employee_no=row.employee_no) for row in ROWS]


class FakeSite:
    """`errors` are raised by the first searches, one for each. None means that the search works."""

    def __init__(self, *employees, errors=(), broken=False, stores=True, answers=True):
        self.employees = {employee.employee_no: employee for employee in employees}
        self.errors = list(errors)
        self.broken = broken
        self.stores = stores
        self.answers = answers
        self.saves = []
        self.restarts = 0

    def find(self, employee_no):
        if self.broken:
            raise SiteTimeout
        error = self.errors.pop(0) if self.errors else None
        if error:
            raise error
        self.open = self.employees.get(employee_no)
        return self.open

    def set_end_date(self, end_date):
        self.save(end_date=end_date)

    def set_contract_status(self, status):
        self.save(contract_status=status)

    def save(self, **change):
        self.saves.append(change)
        if self.stores:
            self.open = self.employees[self.open.employee_no] = replace(self.open, **change)
        if not self.answers:
            raise SiteTimeout

    def restart(self):
        self.restarts += 1


def test_registers_once_and_reads_back():
    site = FakeSite(NORA)
    result = process_with_retry(site, ROW)
    assert result.status == REGISTERED
    assert site.saves == [{"end_date": "2026-11-30"}, {"contract_status": "Ended"}]
    assert (result.end_date_before, result.end_date_after) == ("", "2026-11-30")
    assert (result.contract_before, result.contract_after, result.attempts) == ("Active", "Ended", 1)


def test_someone_without_a_salary_never_started_and_gets_no_end_date():
    site = FakeSite(NO_SALARY)
    result = process_with_retry(site, ROW)
    assert (result.status, result.detail) == (REGISTERED, "Never started, read back and checked")
    assert (result.end_date, result.end_date_after) == ("2026-11-30", "")
    assert site.saves == [{"contract_status": "Never started"}]


def test_a_half_finished_person_is_completed():
    site = FakeSite(replace(NORA, end_date="2026-11-30"))
    assert process_with_retry(site, ROW).status == REGISTERED
    assert site.saves == [{"contract_status": "Ended"}]


@pytest.mark.parametrize("employee, status, detail", [
    (replace(NORA, name="Nora Annen"), REVIEW, "name does not match"),
    (replace(NORA, end_date="2026-10-31"), REVIEW, "another end date"),
    (replace(NORA, start_date="2026-12-01"), REVIEW, "before the start date"),
    (replace(NORA, start_date=""), REVIEW, "start date in the system is missing"),
    (replace(NORA, start_date="01.03.2019"), REVIEW, "is not a date"),
    (replace(NORA, contract_status="Never started"), REVIEW, "already Never started"),
    (replace(NO_SALARY, contract_status="Ended"), REVIEW, "already Ended"),
    (replace(NO_SALARY, start_date="2021-08-16"), REVIEW, "no salary is registered, but"),
    (ENDED, ALREADY_DONE, ""),
    (replace(NO_SALARY, contract_status="Never started"), ALREADY_DONE, ""),
])
def test_nothing_is_saved_when_the_system_disagrees_or_is_up_to_date(employee, status, detail):
    site = FakeSite(employee)
    result = process_with_retry(site, ROW)
    assert result.status == status and detail in result.detail
    assert site.saves == []


@pytest.mark.parametrize("name", ["NORA  eksempel", "Nora Eksempel "])
def test_spaces_and_capital_letters_are_the_same_name(name):
    assert process_with_retry(FakeSite(NORA), replace(ROW, name=name)).status == REGISTERED


def test_a_name_from_a_mac_is_the_same_name():
    site = FakeSite(replace(NORA, name="P\u00e5l Pr\u00f8ve"))
    assert process_with_retry(site, replace(ROW, name="Pa\u030al Pr\u00f8ve")).status == REGISTERED


def test_unknown_employee_needs_review():
    assert process_with_retry(FakeSite(), ROW).status == REVIEW


def test_dry_run_saves_nothing():
    site = FakeSite(NORA)
    assert process_with_retry(site, ROW, dry_run=True).status == READY
    assert site.saves == []


def test_failed_when_the_site_does_not_store_the_date():
    assert process_with_retry(FakeSite(NORA, stores=False), ROW).status == FAILED


@pytest.mark.parametrize("other", [replace(ENDED, employee_no="2"), replace(ENDED, name="Nora Annen")])
def test_reading_back_another_person_is_not_a_confirmation(other):
    site = FakeSite(NORA)
    pages = iter([NORA, other])

    def find(_):
        site.open = next(pages)
        return site.open

    site.find = find
    result = process_with_retry(site, ROW)
    assert result.status == FAILED and "another person" in result.detail
    assert result.end_date_after == "unknown"


@pytest.mark.parametrize("dry_run", [False, True])
def test_someone_who_was_done_before_is_not_registered_because_of_an_error(dry_run):
    site = FakeSite(ENDED, errors=[SiteTimeout()])
    result = process_with_retry(site, ROW, dry_run)
    assert (result.status, result.attempts) == (ALREADY_DONE, 2)
    assert site.saves == []


def test_a_failure_says_that_something_may_have_been_saved():
    result = process_with_retry(FakeSite(NORA, answers=False), ROW)
    assert result.status == FAILED and "may have been saved" in result.detail
    assert result.end_date_after == "unknown"
    assert "may have been saved" not in process_with_retry(FakeSite(broken=True), ROW).detail


def test_a_lost_browser_is_replaced():
    site = FakeSite(NORA, errors=[BrowserLost()])
    assert process_with_retry(site, ROW).status == REGISTERED
    assert site.restarts == 1


def test_stops_after_three_failures_in_a_row():
    results = process_all(FakeSite(broken=True), ROWS[:5])
    assert [result.status for result in results] == [FAILED] * 3 + [NOT_TRIED] * 2


def test_a_success_in_another_browser_does_not_start_a_stopped_run_again():
    """One browser is busy with a person while the other one fails three times."""
    stopped, busy = threading.Event(), threading.Event()
    failing, slow = FakeSite(broken=True), FakeSite(*EVERYONE)
    find, fail = slow.find, failing.find

    def slow_find(number):
        busy.set()
        assert stopped.wait(5)
        return find(number)

    def failing_find(number):
        assert busy.wait(5)
        return fail(number)

    slow.find, failing.find = slow_find, failing_find
    seen = []

    def on_result(result):
        seen.append(result.status)
        if result.status == NOT_TRIED:
            stopped.set()

    statuses = [result.status for result in process_all([slow, failing], ROWS, on_result=on_result)]
    assert sorted(statuses) == sorted([REGISTERED] + [FAILED] * 3 + [NOT_TRIED] * 2)


def test_no_second_attempt_after_the_run_has_stopped():
    assert process_with_retry(FakeSite(broken=True), ROW, stopped=lambda: True).attempts == 1


def test_the_other_browsers_take_over_when_one_cannot_be_opened():
    lost = FakeSite(errors=[BrowserLost()])

    def restart():
        lost.lost = True
        raise BrowserLost

    lost.restart = restart
    statuses = [result.status for result in process_all([lost, FakeSite(*EVERYONE)], ROWS)]
    assert sorted(statuses) in ([FAILED] + [REGISTERED] * 5, [REGISTERED] * 6)
    alone = FakeSite(errors=[BrowserLost()])
    alone.restart, alone.lost = restart, True
    assert [r.status for r in process_all(alone, ROWS)] == [FAILED] + [NOT_TRIED] * 5


@pytest.mark.parametrize("browsers", [1, 3])
@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_every_row_gets_a_result_when_the_run_is_interrupted(browsers, error):
    sites = [FakeSite(*EVERYONE, errors=[None, None, error()]) for _ in range(browsers)]
    seen = []
    with pytest.raises(error):
        process_all(sites, ROWS, on_result=seen.append)
    assert sorted(result.line for result in seen) == [row.line for row in ROWS]
    assert any("interrupted" in result.detail for result in seen)


def test_people_from_an_earlier_run_are_skipped():
    site = FakeSite(*EVERYONE)
    results = process_all(site, ROWS, done={("2", "2026-11-30"), ("3", "2026-10-31")})
    assert results[0].status == ALREADY_DONE and results[0].attempts == 0
    assert [result.status for result in results[1:]] == [REGISTERED] * 5  # 3 has another date in the list now


def test_names_in_the_wrong_column_are_not_shown():
    (result,) = process_all([], [Leaver(2, "Nora Eksempel", "2026-11-30", "Nora Eksempel")])
    assert result.status == REVIEW
    assert "Nora" not in str(result)
