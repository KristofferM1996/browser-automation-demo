"""The whole flow in a real browser against the demo site."""

import csv
import json
import os
import time
from dataclasses import asdict
from urllib.request import urlopen

import pytest

from demo_site import playground
from demo_site.server import DATA, DemoSite, Handler
from leavers.__main__ import main
from leavers.hr_site import HrSite, open_browser, open_sites
from leavers.process import ALREADY_DONE, FAILED, READY, REGISTERED, REVIEW, process_all
from leavers.validate import Leaver, read_list

LIST = DATA.with_name("leavers.csv")
MISTAKES = DATA.with_name("leavers-with-mistakes.csv")
BROWSER = os.environ.get("BROWSER", "chrome")
NORA = Leaver(2, "1001", "Nora Eksempel", "2026-11-30")


@pytest.fixture(scope="module")
def driver():
    driver = open_browser(BROWSER)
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
    with DemoSite(delay=0.05).start() as site, open_sites(2, site.url, BROWSER) as browsers:
        results = process_all(browsers, read_list(LIST))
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
    site, results = run([NORA], lose_reply_for=["1001"])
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


def test_a_browser_that_dies_is_replaced():
    """Without ChromeDriver, the errors come from the network library and not from Selenium."""
    with DemoSite(delay=0.05).start() as site, open_sites(1, site.url, BROWSER) as (browser,):
        dead = browser.driver
        assert browser.find("1001").name == "Nora Eksempel"
        dead.service.process.kill()
        dead.service.process.wait()
        (result,) = process_all(browser, [NORA])
        assert browser.driver is not dead
    assert (result.status, result.attempts) == (REGISTERED, 2)
    options = dead.capabilities.get("goog:chromeOptions") or dead.capabilities["ms:edgeOptions"]
    with pytest.raises(OSError):  # the hidden browser is closed too
        for _ in range(50):
            urlopen(f"http://{options['debuggerAddress']}/json/version", timeout=1).close()
            time.sleep(0.1)


def test_a_page_that_hangs_gives_up_in_time(run, monkeypatch):
    answer = Handler.do_GET
    monkeypatch.setattr(Handler, "do_GET", lambda self: (time.sleep(8 if self.path == "/" else 0), answer(self)))
    start = time.monotonic()
    site, results = run([NORA])
    assert results[0].status == FAILED and "did not answer in time" in results[0].detail
    assert time.monotonic() - start < 12
    assert site.saves == []


def test_the_reason_says_what_went_wrong(driver):
    def reason(url):
        return process_all(HrSite(driver, url, timeout=1), [NORA])[0].detail

    with DemoSite(delay=0).start() as site:
        address = site.url
        assert "did not answer in time" in reason(f"{address}/nothing-here")
    assert "could not be reached" in reason(address)


def test_the_program_writes_a_report_and_can_go_on_from_it(tmp_path, capsys):
    with DemoSite(delay=0).start() as site:
        common = ["--url", site.url, "--browser", BROWSER, "--output", str(tmp_path)]
        short = tmp_path / "short.csv"
        short.write_text("employee_no,name,end_date\n1001,Nora Eksempel,2026-11-30\n", encoding="utf-8")
        assert main([str(short), *common]) == 0
        (first,) = tmp_path.glob("report-*.csv")
        saves = len(site.saves)
        short.write_text(
            "employee_no;name;end_date\n1001;Nora Eksempel;2026-11-30\n1011;Ella Fiktiv;2026-11-30\n", encoding="utf-8"
        )
        assert main([str(short), *common, "--resume", str(first), "--browsers", "4"]) == 0
        assert {number for number, _, _ in site.saves[saves:]} == {"1011"}
    (second,) = set(tmp_path.glob("report-*.csv")) - {first}
    rows = list(csv.DictReader(second.open(encoding="utf-8-sig")))
    assert [row["detail"] for row in rows] == ["finished in the earlier run", "Ended, read back and checked"]
    assert len(list(tmp_path.glob("report-*.xlsx"))) == 2
