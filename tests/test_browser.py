"""The whole flow in a real browser against the demo site."""

import json
import os
from dataclasses import asdict

import pytest

from demo_site import playground
from demo_site.server import DATA, DemoSite
from leavers.__main__ import open_browsers
from leavers.hr_site import HrSite, open_browser
from leavers.process import ALREADY_DONE, FAILED, READY, REGISTERED, REVIEW, process_all
from leavers.validate import Leaver, read_list

LIST = DATA.with_name("leavers.csv")
MISTAKES = DATA.with_name("leavers-with-mistakes.csv")


@pytest.fixture(scope="module")
def driver():
    driver = open_browser(os.environ.get("BROWSER", "chrome"))
    yield driver
    driver.quit()


@pytest.fixture
def run(driver):
    sites = []

    def start(rows, dry_run=False, **options):
        site = DemoSite(delay=0.05, **options).start()
        sites.append(site)
        return site, process_all(HrSite(driver, site.url, timeout=3), rows, dry_run)

    yield start
    for site in sites:
        site.shutdown()
        site.server_close()


def test_example_list(run):
    site, results = run(read_list(LIST))
    assert [r.line for r in results if r.status == ALREADY_DONE] == [6]
    assert [r.line for r in results if r.status == REVIEW] == [9]
    assert sum(r.status == REGISTERED for r in results) == 10
    assert not any(number in ("1006", "1008") for number, _, _ in site.saves)


def test_list_with_mistakes(run):
    site, results = run(read_list(MISTAKES))
    assert {r.line: r.status for r in results} == {
        2: REGISTERED, 3: REGISTERED, 4: REVIEW, 5: REVIEW, 6: REVIEW, 7: ALREADY_DONE,
        8: REGISTERED, 9: REVIEW, 10: REVIEW, 11: REVIEW, 12: REVIEW, 13: REVIEW,
    }
    assert site.saves == [
        ("1001", "end_date", "2026-11-30"), ("1001", "contract_status", "Ended"),
        ("1002", "contract_status", "Never started"),
        ("1007", "end_date", "2026-11-15"), ("1007", "contract_status", "Ended"),
    ]


def test_two_browsers_share_the_list():
    site = DemoSite(delay=0.05).start()
    with open_browsers(2) as drivers:
        results = process_all([HrSite(driver, site.url, timeout=5) for driver in drivers], read_list(LIST))
    site.shutdown()
    site.server_close()
    assert [r.line for r in results] == list(range(2, 14))
    assert sum(r.status == REGISTERED for r in results) == 10
    assert len(site.saves) == len(set(site.saves))


@pytest.mark.parametrize("path", [LIST, MISTAKES], ids=["example", "mistakes"])
def test_the_web_page_gives_the_same_answers_as_a_browser(run, path, tmp_path):
    rows = [{"employee_no": r.employee_no, "name": r.name, "end_date": r.end_date} for r in read_list(path)]
    _, results = run(read_list(path))
    shown = json.loads(playground.run(json.dumps(rows), folder=tmp_path))
    assert shown["results"] == [asdict(result) for result in results]


def test_dry_run_leaves_the_site_unchanged(run):
    site, results = run(read_list(MISTAKES), dry_run=True)
    assert sum(r.status == READY for r in results) == 3
    assert site.saves == []


def test_a_save_with_a_lost_reply_is_not_saved_twice(run):
    row = Leaver(2, "1001", "Nora Eksempel", "2026-11-30")
    site, results = run([row], lose_reply_for=["1001"])
    assert results[0].status == REGISTERED
    assert site.saves == [("1001", "end_date", "2026-11-30"), ("1001", "contract_status", "Ended")]


def test_a_finished_person_is_recognised_after_a_lost_reply(run):
    row = Leaver(2, "1002", "Emil Testmann", "2026-11-30")
    site, results = run([row], lose_reply_for=["1002"])
    assert results[0].detail == "found in the system after an error"
    assert site.saves == [("1002", "contract_status", "Never started")]


def test_a_page_that_does_not_answer_is_never_read_as_no_salary(run, monkeypatch):
    monkeypatch.setattr("demo_site.server.NO_SALARY", "")
    site, results = run([Leaver(2, "1002", "Emil Testmann", "2026-11-30")])
    assert results[0].status == FAILED
    assert site.saves == []
