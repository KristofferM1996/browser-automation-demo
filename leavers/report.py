"""The report. Each person is written as soon as they are finished, so a crash never loses the results."""

import csv
import logging
import os
from dataclasses import astuple, fields
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .process import ALREADY_DONE, FAILED, NOT_TRIED, READY, REGISTERED, REVIEW, Result

COLUMNS = [field.name for field in fields(Result)]
TITLES = {
    "line": ("Line", 7),
    "employee_no": ("Employee no", 14),
    "end_date": ("End date in the list", 20),
    "status": ("Result", 15),
    "detail": ("Detail", 62),
    "end_date_before": ("End date before", 17),
    "end_date_after": ("End date after", 17),
    "contract_before": ("Status before", 16),
    "contract_after": ("Status after", 16),
    "attempts": ("Attempts", 11),
}
COLOURS = {
    REGISTERED: "DFF2E5",
    READY: "DFF2E5",
    ALREADY_DONE: "E9ECEE",
    REVIEW: "FFEFC2",
    FAILED: "FBE3DF",
    NOT_TRIED: "E9ECEE",
}

log = logging.getLogger("leavers")


def safe(value):
    """Excel runs text that starts like this as a formula."""
    return f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


class Report:
    def __init__(self, folder: Path):
        self.results: list[Result] = []
        self.path, self._file = self._new_file(folder)
        self._writer = csv.writer(self._file)
        self._write_row(COLUMNS)

    @staticmethod
    def _new_file(folder: Path):
        name, number = f"report-{datetime.now():%Y%m%d-%H%M%S}", 1
        while True:
            path = folder / (f"{name}.csv" if number == 1 else f"{name}-{number}.csv")
            try:
                return path, path.open("x", encoding="utf-8-sig", newline="")  # never writes over another report
            except FileExistsError:
                number += 1

    def _write_row(self, values) -> None:
        self._writer.writerow([safe(value) for value in values])
        self._file.flush()

    def add(self, result: Result) -> None:
        self.results.append(result)
        self._write_row(astuple(result))

    def finish(self) -> list[Path]:
        """Sorts the rows like the list, and makes the Excel file. Returns the files."""
        self._file.close()
        self.results.sort(key=lambda result: result.line)
        unfinished = self.path.with_suffix(".tmp")
        excel = self.path.with_suffix(".xlsx")
        try:
            with unfinished.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(COLUMNS)
                writer.writerows([safe(value) for value in astuple(result)] for result in self.results)
            os.replace(unfinished, self.path)
            self._save_excel(excel)
        except OSError as error:  # for example if someone has the file open. All the rows are already saved.
            log.warning("The report could not be tidied up: %s", type(error).__name__)
        return [path for path in (excel, self.path) if path.exists()]

    def _save_excel(self, path: Path) -> None:
        book = Workbook()
        book.remove(book.worksheets[0])
        sheet = book.create_sheet("Report")
        sheet.append([TITLES[column][0] for column in COLUMNS])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for result in self.results:
            sheet.append([safe(value) for value in astuple(result)])
            sheet.cell(sheet.max_row, COLUMNS.index("status") + 1).fill = PatternFill(
                "solid", start_color=COLOURS[result.status]
            )
        for number, column in enumerate(COLUMNS, 1):
            sheet.column_dimensions[get_column_letter(number)].width = TITLES[column][1]
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        book.save(path)


def read_finished(path: Path) -> set[tuple[str, str]]:
    """(employee number, end date) for everyone who was finished in an earlier report."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"employee_no", "end_date", "status"} <= set(reader.fieldnames or []):
            raise ValueError(f"{path} is not a report from this program. Use the CSV file")
        return {
            (row["employee_no"].removeprefix("'"), row["end_date"])
            for row in reader
            if row["status"] in (REGISTERED, ALREADY_DONE)
        }
