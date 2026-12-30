"""The rules, tested with a fake site so no browser is needed."""

from dataclasses import replace

import pytest
from selenium.common.exceptions import TimeoutException

from leavers.hr_site import Employee
from leavers.process import (
    ALREADY_DONE,
    FAILED,
    NOT_TRIED,
    READY,
    REGISTERED,
    REVIEW,
    process_all,
    process_with_retry,
)
from leavers.validate import Leaver

NORA = Employee("1", "Nora Eksempel", "2020-01-01", "")
ROW = Leaver(2, "1", "Nora Eksempel", "2026-11-30")


class FakeSite:
    def __init__(self, *employees, broken=False, stores=True):
        self.employees = {employee.employee_no: employee for employee in employees}
        self.broken = broken
        self.stores = stores
        self.saves = []

    def find(self, employee_no):
        if self.broken:
            raise TimeoutException()
        self.open = self.employees.get(employee_no)
        return self.open

    def register(self, end_date):
        self.saves.append((self.open.employee_no, end_date))
        if self.stores:
            self.employees[self.open.employee_no] = replace(self.open, end_date=end_date)


def test_registers_once_and_reads_back():
    site = FakeSite(NORA)
    assert process_with_retry(site, ROW)[0] == REGISTERED
    assert site.saves == [("1", "2026-11-30")]


@pytest.mark.parametrize("employee, status, detail", [
    (replace(NORA, name="Nora Annen"), REVIEW, "name does not match"),
    (replace(NORA, end_date="2026-10-31"), REVIEW, "another end date"),
    (replace(NORA, start_date="2026-12-01"), REVIEW, "before the start date"),
    (replace(NORA, end_date="2026-11-30"), ALREADY_DONE, ""),
])
def test_nothing_is_saved_when_the_system_disagrees_or_is_up_to_date(employee, status, detail):
    site = FakeSite(employee)
    result = process_with_retry(site, ROW)
    assert result[0] == status and detail in result[1]
    assert site.saves == []


def test_unknown_employee_needs_review():
    assert process_with_retry(FakeSite(), ROW)[0] == REVIEW


def test_dry_run_saves_nothing():
    site = FakeSite(NORA)
    assert process_with_retry(site, ROW, dry_run=True)[0] == READY
    assert site.saves == []


def test_failed_when_the_site_does_not_store_the_date():
    assert process_with_retry(FakeSite(NORA, stores=False), ROW)[0] == FAILED


def test_stops_after_three_failures_in_a_row():
    rows = [Leaver(line, str(line), "Nora Eksempel", "2026-11-30") for line in range(2, 7)]
    results = process_all(FakeSite(broken=True), rows)
    assert [result.status for result in results] == [FAILED] * 3 + [NOT_TRIED] * 2
