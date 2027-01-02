import urllib.error
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

from demo_site.server import DemoSite


def save(site, number, form):
    try:
        return urlopen(f"{site.url}/form/{number}", form.encode(), timeout=5).status
    except urllib.error.HTTPError as error:
        return error.code


def test_an_empty_end_date_can_be_saved():
    with DemoSite(delay=0).start() as site:
        assert save(site, "1006", "end_date=") == 200
        assert site.employees["1006"]["end_date"] == ""


def test_only_one_answer_is_lost_when_many_save_at_once():
    with DemoSite(delay=0, lose_reply_for=["1001"]).start() as site, ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: save(site, "1001", "contract_status=Ended"), range(40)))
    assert codes.count(500) == 1 and len(site.saves) == 40
