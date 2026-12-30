"""The whole flow in a real browser against the demo site."""

import os

import pytest

from demo_site.server import DATA, DemoSite
from leavers.hr_site import HrSite, open_browser
from leavers.process import ALREADY_DONE, READY, REGISTERED, REVIEW, process_all
from leavers.validate import Leaver, read_list

LIST = DATA.with_name("leavers.csv")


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
    assert {r.line: r.status for r in results} == {
        2: REGISTERED, 3: REGISTERED, 4: REVIEW, 5: REVIEW, 6: REVIEW, 7: ALREADY_DONE,
        8: REGISTERED, 9: REVIEW, 10: REVIEW, 11: REVIEW, 12: REVIEW, 13: REVIEW,
    }
    assert site.saves == [("1001", "2026-11-30"), ("1002", "2026-11-30"), ("1007", "2026-11-15")]


def test_dry_run_leaves_the_site_unchanged(run):
    site, results = run(read_list(LIST), dry_run=True)
    assert sum(r.status == READY for r in results) == 3
    assert site.saves == []


def test_a_save_with_a_lost_reply_is_not_saved_twice(run):
    row = Leaver(2, "1001", "Nora Eksempel", "2026-11-30")
    site, results = run([row], lose_reply_for=["1001"])
    assert results[0].status == REGISTERED
    assert results[0].detail == "found in the system after an error"
    assert site.saves == [("1001", "2026-11-30")]
