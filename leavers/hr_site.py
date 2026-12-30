"""Everything that knows what the HR website looks like."""

from dataclasses import dataclass

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from selenium.webdriver.support.ui import WebDriverWait


@dataclass(frozen=True)
class Employee:
    employee_no: str
    name: str
    start_date: str
    end_date: str


def open_browser(name="chrome", show=False):
    options = webdriver.EdgeOptions() if name == "edge" else webdriver.ChromeOptions()
    if not show:
        options.add_argument("--headless=new")
    return webdriver.Edge(options=options) if name == "edge" else webdriver.Chrome(options=options)


class HrSite:
    def __init__(self, driver, url, timeout=10):
        self.driver = driver
        self.url = url
        self.wait = WebDriverWait(driver, timeout)

    def find(self, employee_no):
        """Searches for the employee and opens the page. Returns None if the site has no such employee."""
        self.driver.get(self.url)
        self.driver.find_element(By.ID, "employee-no").send_keys(employee_no)
        self.driver.find_element(By.ID, "search").click()
        # The result loads after the page, so wait for one of the two possible answers.
        answer = self.wait.until(expected.presence_of_element_located((By.CSS_SELECTOR, "#open, #not-found")))
        if answer.get_attribute("id") == "not-found":
            return None
        answer.click()
        self.wait.until(expected.presence_of_element_located((By.ID, "end-date")))
        return Employee(*(self.text(field) for field in ("number", "name", "start-date", "end-date")))

    def register(self, end_date):
        """Fills in the end date on the open employee page and confirms it."""
        self.driver.find_element(By.ID, "new-end-date").send_keys(end_date)
        self.driver.find_element(By.ID, "save").click()
        self.wait.until(expected.element_to_be_clickable((By.ID, "confirm-save"))).click()
        self.wait.until(expected.presence_of_element_located((By.ID, "saved")))

    def text(self, element_id):
        return self.driver.find_element(By.ID, element_id).text.strip()
