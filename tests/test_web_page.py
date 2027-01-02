"""The built web page in a real browser. Python runs inside the page, like it does for a visitor."""

import functools
import os
import threading
from http.server import ThreadingHTTPServer

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from leavers.hr_site import open_browser
from scripts import build_demo


@pytest.fixture(scope="module")
def address():
    build_demo.build()
    handler = functools.partial(build_demo.Handler, directory=build_demo.OUT)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


@pytest.fixture(scope="module")
def driver():
    driver = open_browser(os.environ.get("BROWSER", "chrome"))
    yield driver
    driver.quit()


@pytest.fixture
def page(driver, address):
    driver.set_window_size(1200, 900)
    driver.get(address)
    WebDriverWait(driver, 30).until(lambda d: d.find_element(By.ID, "run").is_enabled())
    return driver


def run(page, trouble="", **changes):
    """Changes the end dates of some employees, runs the bot, and returns the headline and the explanation."""
    page.execute_script("""
        for (const row of document.querySelectorAll('.row')) {
          const date = arguments[0]['n' + row.querySelector('[data-field=employee_no]').value];
          const field = row.querySelector('[data-field=end_date]');
          if (date !== undefined) { field.value = date; field.dispatchEvent(new Event('input')); }
        }
        document.querySelector(`[name=trouble][value="${arguments[1]}"]`).click();
        document.getElementById('run').click();
        document.getElementById('run').click();""", changes, trouble)  # the second click shows the result at once
    WebDriverWait(page, 10).until(lambda d: d.find_element(By.ID, "verdict").is_displayed())
    return page.find_element(By.ID, "headline").text, page.find_element(By.ID, "why").text


def test_the_mistake_buttons_wait_for_the_list(driver, address):
    driver.get(address)
    early = """const waiting = document.getElementById('run').disabled;
        return [...document.querySelectorAll('#tricks button')].map(button => button.disabled === waiting)"""
    assert driver.execute_script(early) == [True] * 4
    WebDriverWait(driver, 30).until(lambda d: d.find_element(By.CSS_SELECTOR, "#tricks button").is_enabled())


def test_the_example_list(page):
    headline, why = run(page)
    assert headline == "12 people, and one question for a person."
    assert "10 registered" in why


def test_no_question_when_every_row_is_clear(page):
    headline, why = run(page, n1008="2026-09-30")
    assert headline == "Nothing was left for a person."
    assert "0 for a person" in why and "another end date" not in why


def test_failures_are_counted_when_the_website_goes_down_at_the_end(page):
    mistakes = {f"n{number}": "soon" for number in (1001, 1002, 1011, 1012, 1006)}
    headline, why = run(page, "down", **mistakes)
    assert headline == "The website went down at the end."
    assert "3 failed" in why


def test_three_people_are_listed_with_commas(page):
    headline, _ = run(page, n1001="2026-11-01", n1011="2026-11-01", n1013="2026-11-01")
    assert headline == "You got 1001, 1011 and 1013 through."


@pytest.mark.parametrize("trouble, headline", [
    ("lost", "An answer got lost, and nothing was saved twice."),
    ("down", "It stopped instead of going on."),
    ("wrong", "The website opened the wrong person, and nothing was saved."),
    ("no-start", "A start date was missing, and nothing was saved."),
    ("cut", "It was cut off halfway, and nobody was forgotten."),
])
def test_each_kind_of_trouble_is_explained(page, trouble, headline):
    assert run(page, trouble)[0] == headline


def test_the_field_that_lost_its_answer_is_the_one_that_is_marked(page):
    """Without row 2 the fifth save is an end date, and not a status."""
    page.execute_script("""
        window.marked = [];
        new MutationObserver(() => {
          if (!document.getElementById('now').textContent.startsWith('It was saved')) return;
          const field = document.querySelector('#hr dd.use');
          if (field) window.marked.push(field.previousElementSibling.textContent);
        }).observe(document.body, { childList: true, subtree: true, characterData: true });""")
    run(page, "lost", n1002="soon")
    assert set(page.execute_script("return window.marked")) == {"End date"}


def test_the_clock_and_the_count_by_hand_agree(page):
    page.execute_script("document.getElementById('pace').dispatchEvent(new Event('input'))")
    WebDriverWait(page, 20).until(lambda d: d.find_element(By.ID, "again").is_enabled())
    minutes, seconds = page.find_element(By.ID, "clock").text.split(":")
    by_hand = (int(minutes) * 60 + int(seconds)) // 30
    assert page.find_element(By.ID, "hand-count").text == f"{by_hand} of 1,000"
    assert " 60 s" not in page.find_element(By.ID, "bars").text


def test_nothing_is_cut_off_on_a_phone(page):
    page.set_window_size(500, 900)
    run(page, "lost")
    fits = "const e = document.getElementById('hr'); return e.scrollHeight <= e.clientHeight + 1"
    assert page.execute_script(fits)
    assert page.execute_script("return document.documentElement.scrollWidth <= innerWidth")
