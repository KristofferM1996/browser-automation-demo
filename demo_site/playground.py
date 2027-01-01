"""The real rules behind the web page, where a visitor changes the list.

A web page cannot run Selenium, so the HR website is held in memory here. The checks on the list
and every decision are the program's own code. A test compares the results with a real browser run.
"""

import csv
import json
import sys
import types
from dataclasses import asdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

if sys.platform == "emscripten":  # Python in a web page. The rules only need Selenium's error type.
    names = ("selenium", "selenium.common", "selenium.common.exceptions")
    sys.modules.update({name: types.ModuleType(name) for name in names})
    sys.modules[names[-1]].WebDriverException = type("WebDriverException", (Exception,), {})

from selenium.common.exceptions import WebDriverException  # noqa: E402

from leavers.process import process_all  # noqa: E402
from leavers.validate import COLUMNS, read_list  # noqa: E402

LOST_SAVE = 5  # the save that goes through without an answer
WORKS_FOR = 4  # people before the website goes down


class Employee(types.SimpleNamespace):
    """The same fields as leavers.hr_site.Employee, which cannot be imported without a browser."""


class SiteInMemory:
    def __init__(self, trouble=""):
        with (DATA / "employees.csv").open(encoding="utf-8", newline="") as file:
            self.employees = {row["employee_no"]: row for row in csv.DictReader(file)}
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
            raise WebDriverException("the website is down")
        row = self.opened = self.employees.get(employee_no)
        self.steps.append({"no": employee_no, "do": "find", "answered": True, "employee": row and dict(row)})
        if row is None:
            return None
        return Employee(
            employee_no=row["employee_no"],
            name=row["name"],
            start_date=row["start_date"],
            contract_status=row["contract_status"],
            has_salary=bool(row["monthly_salary"]),
            end_date=row["end_date"],
        )

    def set_end_date(self, end_date):
        self._save("end_date", end_date)

    def set_contract_status(self, status):
        self._save("contract_status", status)

    def _save(self, field, value):
        self.opened[field] = value
        self.saves += 1
        answered = not (self.trouble == "lost" and self.saves == LOST_SAVE)
        self.steps.append({"no": self.opened["employee_no"], "do": field, "value": value, "answered": answered})
        if not answered:
            raise WebDriverException("the answer got lost")


def example_list():
    with (DATA / "leavers.csv").open(encoding="utf-8", newline="") as file:
        return json.dumps(list(csv.DictReader(file)))


def run(rows, trouble="", folder="."):
    """`rows` is the list as JSON. `trouble` is "", "lost" or "down"."""
    path = Path(folder) / "list.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows(json.loads(rows))
    site = SiteInMemory(trouble)
    results = process_all(site, read_list(path))
    return json.dumps({"results": [asdict(result) for result in results], "steps": site.steps})
