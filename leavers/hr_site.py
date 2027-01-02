"""Everything that knows what the HR website looks like."""

import json
import logging
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.request import urlopen

from selenium import webdriver
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchWindowException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from selenium.webdriver.support.ui import Select, WebDriverWait
from urllib3.exceptions import HTTPError
from websocket import WebSocketException, create_connection

from .errors import BrowserLost, PageChanged, SaveNotConfirmed, SiteTimeout, SiteUnavailable
from .process import Employee

BROWSERS = {
    "chrome": (webdriver.ChromeOptions, webdriver.Chrome),
    "edge": (webdriver.EdgeOptions, webdriver.Edge),
}
# Selenium talks to the browser over HTTP, so a browser that is gone gives errors that are not Selenium's own.
CONNECTION_ERRORS = (HTTPError, ConnectionError)
BROWSER_ERRORS = (WebDriverException, *CONNECTION_ERRORS)
GONE = ("not reachable", "disconnected", "tab crashed", "session deleted")

log = logging.getLogger("leavers")


def open_browser(name: str = "chrome", show: bool = False):
    if name not in BROWSERS:
        raise ValueError(f"Unknown browser: {name}")
    make_options, browser = BROWSERS[name]
    options = make_options()
    if not show:
        options.add_argument("--headless=new")
    return browser(options=options)


def close_without_driver(driver) -> None:
    """Asks the browser itself to close. Without its driver, a hidden browser would stay open for ever."""
    options = driver.capabilities.get("goog:chromeOptions") or driver.capabilities.get("ms:edgeOptions") or {}
    address = options.get("debuggerAddress")
    if not address:
        return
    try:
        with urlopen(f"http://{address}/json/version", timeout=3) as answer:
            socket_address = json.load(answer)["webSocketDebuggerUrl"]
        connection = create_connection(socket_address, timeout=3, suppress_origin=True)
        connection.send(json.dumps({"id": 1, "method": "Browser.close"}))
        connection.recv()
        connection.close()
    except (OSError, ValueError, KeyError, WebSocketException):
        pass  # it is already closed


@contextmanager
def explain_errors() -> Iterator[None]:
    """Turns the many errors from Selenium into the few that the program needs to tell apart."""
    try:
        yield
    except TimeoutException as error:
        raise SiteTimeout from error
    except (InvalidSessionIdException, NoSuchWindowException, *CONNECTION_ERRORS) as error:
        raise BrowserLost from error
    except WebDriverException as error:
        message = str(error.msg)
        if "net::ERR" in message:
            raise SiteUnavailable from error
        if any(words in message for words in GONE):
            raise BrowserLost from error
        raise PageChanged from error


class HrSite:
    def __init__(self, driver, url: str, timeout: float = 10, reopen: Callable | None = None):
        self.url = url
        self.timeout = timeout
        self.reopen = reopen
        self.lost = False
        self._use(driver)

    def _use(self, driver) -> None:
        self.driver = driver
        driver.set_page_load_timeout(self.timeout)  # the default is five minutes
        self.wait = WebDriverWait(driver, self.timeout, poll_frequency=0.05)  # the default looks only twice a second

    def restart(self) -> None:
        """Opens a new browser instead of one that stopped working."""
        self.close()
        try:
            if not self.reopen:
                raise BrowserLost
            self._use(self.reopen())
        except (BrowserLost, *BROWSER_ERRORS) as error:
            self.lost = True
            raise BrowserLost from error

    def close(self) -> None:
        """A browser that cannot be closed must never stop the report from being written."""
        try:
            if self.driver.service.process.poll() is None:
                self.driver.quit()
            else:
                close_without_driver(self.driver)
        except BROWSER_ERRORS as error:
            log.warning("A browser could not be closed: %s", type(error).__name__)

    def find(self, employee_no: str) -> Employee | None:
        """Searches for the employee and opens the page. Returns None if the site has no such employee."""
        with explain_errors():
            self.driver.get(self.url)
            self.wait.until(expected.element_to_be_clickable((By.ID, "employee-no"))).send_keys(employee_no)
            self.driver.find_element(By.ID, "search").click()
            # The result loads after the page, so wait for one of the two possible answers.
            answer = self.wait.until(expected.element_to_be_clickable((By.CSS_SELECTOR, "#open, #not-found")))
            if answer.get_attribute("id") == "not-found":
                return None
            answer.click()
            self.wait.until(
                expected.frame_to_be_available_and_switch_to_it((By.CSS_SELECTOR, "iframe[title='Employee form']"))
            )
            # The page must say that there is no salary. A slow page gives a timeout, never a "no".
            salary = self.wait.until(expected.presence_of_element_located((By.CSS_SELECTOR, "#salary, #no-salary")))
            has_salary = salary.get_attribute("id") == "salary"
            number, name, start_date, status = map(self.text, ("number", "name", "start-date", "contract-status"))
            return Employee(number, name, start_date, status, has_salary, self.text("end-date") if has_salary else "")

    def set_end_date(self, end_date: str) -> None:
        """Fills in the end date for the open employee and confirms it."""
        with explain_errors():
            field = self.driver.find_element(By.ID, "new-end-date")
            field.clear()
            field.send_keys(end_date)
            self.driver.find_element(By.ID, "save").click()
            self.wait.until(expected.element_to_be_clickable((By.ID, "confirm-save"))).click()
            self.wait_for_answer("saved-end_date")

    def set_contract_status(self, status: str) -> None:
        with explain_errors():
            Select(self.driver.find_element(By.ID, "new-status")).select_by_visible_text(status)
            self.driver.find_element(By.ID, "save-status").click()
            self.wait_for_answer("saved-contract_status")

    def wait_for_answer(self, element_id: str) -> None:
        try:
            self.wait.until(expected.presence_of_element_located((By.ID, element_id)))
        except TimeoutException as error:
            raise SaveNotConfirmed from error

    def text(self, element_id: str) -> str:
        return self.driver.find_element(By.ID, element_id).text.strip()


@contextmanager
def open_sites(
    number: int, url: str, browser: str = "chrome", show: bool = False, timeout: float = 10
) -> Iterator[list[HrSite]]:
    """Opens the website in several browsers at the same time, and closes every one, also if another one failed."""
    if not number:
        yield []
        return

    def open_one(_=None):
        return open_browser(browser, show)

    with ThreadPoolExecutor(number) as pool:
        opening = [pool.submit(open_one) for _ in range(number)]
    sites = [HrSite(one.result(), url, timeout, open_one) for one in opening if not one.exception()]
    try:
        for one in opening:
            one.result()
        yield sites
    finally:
        with ThreadPoolExecutor(number) as pool:
            list(pool.map(HrSite.close, sites))
