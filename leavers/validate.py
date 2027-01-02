"""Checks that can be done on the list itself, before the browser is opened."""

import csv
import io
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

COLUMNS = ["employee_no", "name", "end_date"]


@dataclass(frozen=True)
class Leaver:
    line: int
    employee_no: str
    name: str
    end_date: str
    problem: str = ""  # something wrong with the row itself


def read_text(path: Path | str) -> str:
    content = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):  # cp1252 is what Excel on Windows uses for a plain CSV file
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("The list is not a text file. Save it as CSV UTF-8")


def read_list(path: Path | str) -> list[Leaver]:
    text = read_text(path)
    first_line = text.partition("\n")[0]
    # Excel separates with semicolons in countries that write 1,5 and not 1.5.
    separator = max(",;\t", key=first_line.count)
    try:
        header, *rows = _rows(text, separator) or [(1, [])]
    except csv.Error as error:
        raise ValueError(f"The list could not be read as CSV: {error}") from error
    columns = [column.strip() for column in header[1]]
    missing = [column for column in COLUMNS if column not in columns]
    if missing:
        raise ValueError(f"The list is missing these columns: {', '.join(missing)}")
    repeated = [column for column in COLUMNS if columns.count(column) > 1]
    if repeated:
        raise ValueError(f"The list has more than one column called {', '.join(repeated)}")
    places = [columns.index(column) for column in COLUMNS]
    leavers = []
    for line, row in rows:
        number, name, end_date = (row[place].strip() if place < len(row) else "" for place in places)
        # A comma inside a name moves everything after it one column to the right.
        problem = "the row has more values than there are columns" if len(row) > len(columns) else ""
        leavers.append(Leaver(line, number, name, end_date, problem))
    return leavers


def _rows(text: str, separator: str) -> list[tuple[int, list[str]]]:
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator)
    return [(reader.line_num, row) for row in reader if row]


def is_iso_date(text: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def find_problems(leavers: list[Leaver], today: date | None = None) -> dict[int, str]:
    """Returns {line number: reason} for every row that must not be registered."""
    latest = (today or date.today()).isoformat()
    count = Counter(leaver.employee_no for leaver in leavers)
    problems = {}
    for leaver in leavers:
        empty = [column for column in COLUMNS if not getattr(leaver, column)]
        if leaver.problem:
            problems[leaver.line] = leaver.problem
        elif empty:
            problems[leaver.line] = f"missing {', '.join(empty)}"
        elif not is_iso_date(leaver.end_date):
            problems[leaver.line] = f"{_quoted(leaver.end_date)} is not a date written as YYYY-MM-DD"
        elif count[leaver.employee_no] > 1:
            # The list does not say which row is right, so none of them are used.
            problems[leaver.line] = "the employee is in the list more than once"
        elif leaver.end_date > latest:
            # The status would say "Ended" while the person still works there. It can also be a typing mistake.
            problems[leaver.line] = f"the end date, {leaver.end_date}, has not come yet"
    return problems


def _quoted(end_date: str) -> str:
    return f"'{end_date}'" if shown_date(end_date) == end_date else "the end date"


# If two columns have changed places, a name can be where a date or a number should be.
# The log and the report must not show it.
HIDDEN = "(not shown)"


def shown_date(text: str) -> str:
    return HIDDEN if any(character.isalpha() for character in text) else text


def shown_number(text: str) -> str:
    looks_like_a_number = any(c.isdigit() for c in text) and not any(c.isspace() for c in text)
    return text if looks_like_a_number or not text else HIDDEN
