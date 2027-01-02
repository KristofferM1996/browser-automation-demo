"""The command line, the report and the progress, without a browser."""

import csv
import io
import logging
from contextlib import contextmanager

import pytest
from openpyxl import load_workbook
from selenium.common.exceptions import WebDriverException

from demo_site.server import DATA, read_employees
from leavers import __main__ as program
from leavers import hr_site
from leavers.process import FAILED, REGISTERED, REVIEW, Result
from leavers.progress import Progress
from leavers.report import Report, read_finished
from scripts.time_big_list import find_mistakes

LIST = str(DATA.with_name("leavers.csv"))


@pytest.fixture(autouse=True)
def keep_logging_as_it_was():
    handlers = logging.root.handlers[:]
    yield
    for handler in set(logging.root.handlers) - set(handlers):
        handler.close()
    logging.root.handlers[:] = handlers


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_each_row_is_in_the_file_before_the_run_is_finished(tmp_path):
    report = Report(tmp_path)
    report.add(Result(3, "1002", "2026-11-30", REGISTERED))
    assert [row["employee_no"] for row in rows(report.path)] == ["1002"]
    report.add(Result(2, "1001", "2026-11-30", FAILED))
    report.finish()
    assert [row["employee_no"] for row in rows(report.path)] == ["1001", "1002"]
    assert read_finished(report.path) == {("1002", "2026-11-30")}


def test_two_reports_in_the_same_second_get_different_names(tmp_path):
    reports = [Report(tmp_path) for _ in range(3)]
    for report in reports:
        report.finish()
    assert len(list(tmp_path.glob("*.csv"))) == len(list(tmp_path.glob("*.xlsx"))) == 3


def test_the_excel_report_has_colours_and_never_a_formula(tmp_path):
    report = Report(tmp_path)
    report.add(Result(2, "=1+1", "2026-11-30", REVIEW))
    excel, csv_file = report.finish()
    sheet = load_workbook(excel).active
    assert sheet["B2"].value == "'=1+1" and sheet["B2"].data_type == "s"
    assert sheet["D2"].fill.start_color.rgb.endswith("FFEFC2")
    assert rows(csv_file)[0]["employee_no"] == "'=1+1"


def test_another_file_cannot_be_used_to_go_on(tmp_path, capsys):
    with pytest.raises(SystemExit):
        program.main([LIST, "--resume", LIST, "--output", str(tmp_path / "new")])
    assert "is not a report" in capsys.readouterr().err


def test_a_wrong_path_leaves_no_folder_behind(tmp_path):
    with pytest.raises(SystemExit):
        program.main([str(tmp_path / "nothing.csv"), "--output", str(tmp_path / "new")])
    assert not (tmp_path / "new").exists()


def test_no_browser_is_opened_when_every_row_is_stopped(tmp_path, monkeypatch):
    monkeypatch.setattr(hr_site, "open_browser", lambda *_: pytest.fail("a browser was opened"))
    monkeypatch.setattr(program, "demo_site", lambda: pytest.fail("the website was started"))
    path = tmp_path / "list.csv"
    path.write_text("employee_no,name,end_date\n1001,Nora Eksempel,soon\n", encoding="utf-8")
    assert program.main([str(path), "--output", str(tmp_path), "--browsers", "8"]) == 0
    path.write_text("employee_no,name,end_date\n", encoding="utf-8")
    assert program.main([str(path), "--output", str(tmp_path)]) == 0


@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_there_is_a_report_after_an_interrupted_run(tmp_path, monkeypatch, error):
    class Site:
        def find(self, number):
            raise error

    @contextmanager
    def sites(*_):
        yield [Site()]

    monkeypatch.setattr(program, "open_sites", sites)
    arguments = [LIST, "--url", "http://unused", "--output", str(tmp_path)]
    if error is KeyboardInterrupt:
        assert program.main(arguments) == 130
    else:
        with pytest.raises(error):
            program.main(arguments)
    (path,) = tmp_path.glob("*.csv")
    assert [row["status"] for row in rows(path)] == ["failed"] + ["not tried"] * 11


class FakeDriver:
    def __init__(self):
        self.closed = False
        self.service = self.process = self

    def set_page_load_timeout(self, _):
        pass

    def poll(self):
        return None

    def quit(self):
        self.closed = True
        raise WebDriverException("already closed")


def test_every_browser_is_closed_when_one_cannot_be_opened(monkeypatch):
    drivers = [FakeDriver(), FakeDriver()]
    answers = iter([drivers[0], WebDriverException("no"), drivers[1]])

    def open_browser(*_):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(hr_site, "open_browser", open_browser)
    with pytest.raises(WebDriverException, match="no"), hr_site.open_sites(3, ""):
        pytest.fail("the run must not start")
    assert all(driver.closed for driver in drivers)


def test_an_unknown_browser_is_refused():
    with pytest.raises(ValueError, match="netscape"):
        hr_site.open_browser("netscape")


def test_the_progress_stays_below_the_log():
    stream = io.StringIO()
    progress = Progress(4, stream)
    progress.step()
    progress.emit(logging.LogRecord("x", logging.INFO, "", 0, "a line", (), None))
    last = stream.getvalue().rsplit("\r", 1)[1]
    assert last.startswith("a line\n1 of 4 (25 %)") and last.endswith("left")


def test_the_measurement_notices_a_mistake_in_the_website():
    people = [row for row in program.read_list(LIST) if row.employee_no in ("1006", "1008")]
    results = [Result(row.line, row.employee_no, row.end_date, REVIEW) for row in people]
    employees = read_employees()
    assert find_mistakes(results, people, employees) == []
    employees["1008"]["end_date"] = "2026-11-30"
    assert find_mistakes(results, people, employees) == ["1008"]
