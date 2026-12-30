"""Checks that can be done on the list itself, before the browser is opened."""

import csv
from collections import Counter
from dataclasses import dataclass
from datetime import date

COLUMNS = ["employee_no", "name", "end_date"]


@dataclass(frozen=True)
class Leaver:
    line: int
    employee_no: str
    name: str
    end_date: str


def read_list(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"The list is missing these columns: {', '.join(missing)}")
        return [
            Leaver(reader.line_num, *((row[column] or "").strip() for column in COLUMNS))
            for row in reader
        ]


def is_iso_date(text):
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def find_problems(leavers):
    """Returns {line number: reason} for every row that must not be registered."""
    count = Counter(leaver.employee_no for leaver in leavers)
    problems = {}
    for leaver in leavers:
        empty = [column for column in COLUMNS if not getattr(leaver, column)]
        if empty:
            problems[leaver.line] = f"missing {', '.join(empty)}"
        elif not is_iso_date(leaver.end_date):
            problems[leaver.line] = f"'{leaver.end_date}' is not a date written as YYYY-MM-DD"
        elif count[leaver.employee_no] > 1:
            # The list does not say which row is right, so none of them are used.
            problems[leaver.line] = "the employee is in the list more than once"
    return problems
