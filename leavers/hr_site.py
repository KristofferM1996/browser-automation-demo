"""Everything that knows what the HR website looks like."""

from dataclasses import dataclass

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as expected
from selenium.webdriver.support.ui import Select, WebDriverWait


@dataclass(frozen=True)
class Employee:
    employee_no: str
    name: str
    start_date: str
    contract_status: str
    has_salary: bool
    end_date: str = ""


def open_browser(name="chrome", show=False):
    options = webdriver.EdgeOptions() if name == "edge" else webdriver.ChromeOptions()
    if not show:
        options.add_argument("--headless=new")
    return webdriver.Edge(options=options) if name == "edge" else webdriver.Chrome(options=options)


class HrSite:
    def __init__(self, driver, url, timeout=10):
        self.driver = driver
        self.url = url
        self.wait = WebDriverWait(driver, timeout, poll_frequency=0.05)  # the default looks only twice a second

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
        self.wait.until(
            expected.frame_to_be_available_and_switch_to_it((By.CSS_SELECTOR, "iframe[title='Employee form']"))
        )
        # The page must say that there is no salary. A slow page gives a timeout, never a "no".
        salary = self.wait.until(expected.presence_of_element_located((By.CSS_SELECTOR, "#salary, #no-salary")))
        has_salary = salary.get_attribute("id") == "salary"
        details = [self.text(field) for field in ("number", "name", "start-date", "contract-status")]
        return Employee(*details, has_salary, self.text("end-date") if has_salary else "")

    def set_end_date(self, end_date):
        """Fills in the end date for the open employee and confirms it."""
        self.driver.find_element(By.ID, "new-end-date").send_keys(end_date)
        self.driver.find_element(By.ID, "save").click()
        self.wait.until(expected.element_to_be_clickable((By.ID, "confirm-save"))).click()
        self.wait.until(expected.presence_of_element_located((By.ID, "saved-end_date")))

    def set_contract_status(self, status):
        Select(self.driver.find_element(By.ID, "new-status")).select_by_visible_text(status)
        self.driver.find_element(By.ID, "save-status").click()
        self.wait.until(expected.presence_of_element_located((By.ID, "saved-contract_status")))

    def text(self, element_id):
        return self.driver.find_element(By.ID, element_id).text.strip()
