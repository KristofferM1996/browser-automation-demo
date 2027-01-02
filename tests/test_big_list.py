"""Several browsers that share a list, and the measured runs that the web page shows."""

import json
import threading
import time
from collections import Counter
from pathlib import Path

import pytest

from demo_site.playground import SiteInMemory
from demo_site.server import read_employees
from leavers.process import FAILED, NOT_TRIED, process_all
from leavers.validate import read_list

ROOT = Path(__file__).parents[1]
LIST = ROOT / "data" / "leavers-1000.csv"


class SharedSite(SiteInMemory):
    """One website that is opened in several browsers."""

    def __init__(self, employees, log, trouble=""):
        super().__init__(trouble, employees)
        self.log = log

    def find(self, employee_no):
        self.log.append((employee_no, threading.get_ident()))
        time.sleep(0.0005)
        return super().find(employee_no)


def test_several_browsers_give_the_same_answers_as_one():
    leavers = read_list(LIST)
    employees, log = read_employees(), []
    shared = process_all([SharedSite(employees, log) for _ in range(8)], leavers)
    assert shared == process_all(SiteInMemory(employees=read_employees()), leavers)
    assert len({browser for _, browser in log}) == 8
    browsers_per_person = Counter(number for number, _ in set(log))
    assert set(browsers_per_person.values()) == {1}


def test_several_browsers_stop_when_the_website_is_down():
    sites = [SharedSite(read_employees(), [], "down") for _ in range(4)]
    for site in sites:
        site.seen = [str(n) for n in range(10)]  # past the point where it goes down
    count = Counter(r.status for r in process_all(sites, read_list(LIST)))
    # Each browser may be in the middle of one person when the third failure comes.
    assert 3 <= count[FAILED] <= 3 + len(sites) - 1
    assert count[NOT_TRIED] > 900


@pytest.mark.parametrize("browsers", [1, 8])
def test_the_measured_run_has_the_answers_the_rules_give_today(browsers):
    run = json.loads((ROOT / "site" / f"run-{browsers}.json").read_text(encoding="utf-8"))
    statuses = ["registered", "already done", "needs review", "failed", "not tried"]
    expected = [r.status for r in process_all(SiteInMemory(employees=read_employees()), read_list(LIST))]
    assert [statuses[status] for _, status in run["done"]] == expected
    assert run["browsers"] == browsers
