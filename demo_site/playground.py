"""The real rules behind the web page, where a visitor changes the list.

A web page cannot run Selenium, so the HR website is held in memory here. The checks on the list
and every decision are the program's own code. A test compares the results with a real browser run.
"""

import csv
import json
from dataclasses import asdict
from pathlib import Path

from demo_site.server import DATA, read_employees
from leavers.errors import SaveNotConfirmed, SiteUnavailable
from leavers.process import ALREADY_DONE, REGISTERED, Employee, process_all
from leavers.validate import COLUMNS, read_list

LOST_SAVE = 5  # the save that goes through without an answer
LAST_SAVE = 4  # the save that goes through just before the bot is cut off
WORKS_FOR = 4  # people before the website goes down
ODD_PERSON = 3  # the person who is mixed up with someone else, or has no start date


class CutOff(BaseException):
    """The bot itself stops, like when the computer is turned off."""


class SiteInMemory:
    """`trouble` is "", "lost", "down", "wrong", "no-start" or "cut"."""

    def __init__(self, trouble="", employees=None):
        self.employees = employees or read_employees([DATA])
        self.trouble = trouble
        self.opened = None
        self.seen = []
        self.saves = 0
        self.steps = []

    def find(self, employee_no):
        if employee_no not in self.seen:
            self.seen.append(employee_no)
        if self.trouble == "down" and len(self.seen) > WORKS_FOR:
            self.steps.append({"no": employee_no, "do": "find", "answered": False})
            raise SiteUnavailable
        row = self.employees.get(employee_no)
        if row and len(self.seen) == ODD_PERSON:
            if self.trouble == "wrong":
                row = next(other for number, other in self.employees.items() if number != employee_no)
            elif self.trouble == "no-start":
                row["start_date"] = ""
        self.opened = row
        self.steps.append({"no": employee_no, "do": "find", "answered": True, "employee": row and dict(row)})
        if row is None:
            return None
        has_salary = bool(row["monthly_salary"])
        return Employee(
            employee_no=row["employee_no"],
            name=row["name"],
            start_date=row["start_date"],
            contract_status=row["contract_status"],
            has_salary=has_salary,
            end_date=row["end_date"] if has_salary else "",
        )

    def set_end_date(self, end_date):
        self._save("end_date", end_date)

    def set_contract_status(self, status):
        self._save("contract_status", status)

    def restart(self):
        """The browser here cannot stop working."""

    def _save(self, field, value):
        self.opened[field] = value
        self.saves += 1
        lost = self.trouble == "lost" and self.saves == LOST_SAVE
        cut = self.trouble == "cut" and self.saves == LAST_SAVE
        number = self.opened["employee_no"]
        self.steps.append({"no": number, "do": field, "value": value, "answered": not lost and not cut})
        if cut:
            self.steps.append({"no": number, "do": "restart"})
            raise CutOff
        if lost:
            raise SaveNotConfirmed


def example_list():
    with DATA.with_name("leavers.csv").open(encoding="utf-8", newline="") as file:
        return json.dumps(list(csv.DictReader(file)))


def run(rows, trouble="", folder="."):
    """`rows` is the list as JSON. `trouble` is explained in SiteInMemory."""
    path = Path(folder) / "list.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows(json.loads(rows))
    site = SiteInMemory(trouble)
    leavers = read_list(path)
    first = []
    try:
        process_all(site, leavers, on_result=first.append)
    except CutOff:
        # The same as --resume: the people who were finished are skipped, and the rest are looked up again.
        finished = {result.line: result for result in first if result.status in (REGISTERED, ALREADY_DONE)}
        done = {(result.employee_no, result.end_date) for result in finished.values()}
        rest = process_all(site, leavers, done=done)
        first = [finished.get(result.line, result) for result in rest]
    return json.dumps({"results": [asdict(result) for result in first], "steps": site.steps})
