"""A small, made-up HR website without an API. It exists only so the automation has something to work on."""

import argparse
import csv
import sys
import threading
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DATA = Path(__file__).resolve().parent.parent / "data" / "employees.csv"
THOUSAND = DATA.with_name("employees-1000.csv")  # made by scripts/make_big_list.py

NO_SALARY = '<p id="no-salary">No salary is registered</p>'
FIELDS = {"end_date": "End date", "contract_status": "Contract status"}

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>
<style>body{{font:16px system-ui;color:#1f2933;max-width:640px;margin:32px auto;padding:0 16px}}
h1{{color:#1b4965}}h2{{font-size:18px;border-top:1px solid #d9dee4;padding-top:16px}}
dl{{display:grid;grid-template-columns:160px 1fr;gap:8px}}dt{{font-weight:600}}dd{{margin:0}}
label{{display:block;margin:12px 0}}
input,select,button{{font:inherit;padding:6px 10px;border:1px solid #9aa5b1;border-radius:4px}}
button{{background:#1b4965;color:#fff}}
.saved{{background:#e3f4e8;color:#176b34;padding:8px 12px;border-radius:4px}}
iframe{{width:100%;height:640px;border:1px solid #d9dee4;border-radius:6px}}</style>{body}</html>"""

SEARCH = """<h1>Demo HR</h1><label>Employee number <input id="employee-no"></label><button id="search">Search</button>
<div id="result"></div><script>
document.getElementById('search').onclick = async () => {
  const no = document.getElementById('employee-no').value;
  const reply = await fetch('/lookup?no=' + encodeURIComponent(no));
  document.getElementById('result').innerHTML = await reply.text();
};</script>"""

# The details are in a frame, as they often are in older systems.
EMPLOYEE = """<h1>Demo HR</h1><p><a href="/">Back to search</a></p>
<iframe title="Employee form" src="/form/{employee_no}"></iframe>"""

FORM = """{message}
<dl><dt>Employee number</dt><dd id="number">{employee_no}</dd><dt>Name</dt><dd id="name">{name}</dd>
<dt>Company</dt><dd id="company">{company}</dd><dt>Start date</dt><dd id="start-date">{start_date}</dd>
<dt>Contract status</dt><dd id="contract-status">{contract_status}</dd></dl>
<h2>Salary</h2>{salary}
<h2>Contract</h2><form method="post"><label>New status <select name="contract_status" id="new-status">
<option>Active</option><option>Ended</option><option>Never started</option></select></label>
<button id="save-status">Save status</button></form>"""

SALARY = """<p id="salary">Monthly salary: {monthly_salary}</p>
<dl><dt>End date</dt><dd id="end-date">{end_date}</dd></dl>
<form method="post"><label>New end date (YYYY-MM-DD) <input name="end_date" id="new-end-date"></label>
<button type="button" id="save">Save</button>
<p id="confirm" hidden>Register this end date? <button id="confirm-save">Yes, register</button></p></form>
<script>document.getElementById('save').onclick = () => document.getElementById('confirm').hidden = false;</script>"""


def read_employees(paths=(DATA, THOUSAND)):
    employees = {}
    for path in paths:
        with path.open(encoding="utf-8", newline="") as file:
            employees |= {row["employee_no"]: row for row in csv.DictReader(file)}
    return employees


class DemoSite(ThreadingHTTPServer):
    """Holds the employees in memory. Restarting the site resets everything."""

    daemon_threads = True

    def __init__(self, port=0, delay=0.2, lose_reply_for=()):
        super().__init__(("127.0.0.1", port), Handler)
        self.employees = read_employees()
        self.delay = delay
        # For these employees the first save goes through, but the site answers with an error.
        self.lose_reply_for = set(lose_reply_for)
        self.saves = []
        self.lock = threading.Lock()  # every request has its own thread

    def __exit__(self, *args):
        self.shutdown()
        super().__exit__(*args)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # a browser that closes is not a problem
            super().handle_error(request, client_address)

    def start(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.reply(200, PAGE.format(title="Search", body=SEARCH))
        elif url.path == "/lookup":
            time.sleep(self.server.delay)
            number = parse_qs(url.query).get("no", [""])[0].strip()
            if number in self.server.employees:
                self.reply(200, f'<p><a id="open" href="/employee/{number}">Open employee {number}</a></p>')
            else:
                self.reply(200, '<p id="not-found">No employee found</p>')
        elif self.employee("/employee"):
            self.reply(200, PAGE.format(title="Employee", body=EMPLOYEE.format(**self.employee("/employee"))))
        elif self.employee("/form"):
            self.show_form()
        else:
            self.reply(404, "Not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
        field = next((name for name in FIELDS if name in form), None)
        with self.server.lock:
            employee = self.employee("/form")
            if employee and field:
                number = employee["employee_no"]
                employee[field] = form[field][0].strip()
                self.server.saves.append((number, field, employee[field]))
                lose_reply = number in self.server.lose_reply_for
                self.server.lose_reply_for.discard(number)
        if not employee or not field:
            return self.reply(404, "Not found")
        if lose_reply:
            return self.reply(500, "Internal error")
        self.show_form(f'<p class="saved" id="saved-{field}">{FIELDS[field]} saved</p>')

    def employee(self, page):
        prefix, _, number = urlparse(self.path).path.rpartition("/")
        return self.server.employees.get(number) if prefix == page else None

    def show_form(self, message=""):
        with self.server.lock:
            values = {key: escape(value) for key, value in self.employee("/form").items()}
        salary = (SALARY if values["monthly_salary"] else NO_SALARY).format(**values)
        self.reply(200, PAGE.format(title="Employee form", body=FORM.format(message=message, salary=salary, **values)))

    def reply(self, status, text):
        content = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the made-up HR website")
    parser.add_argument("--port", type=int, default=8000)
    site = DemoSite(port=parser.parse_args().port)
    print(f"Demo HR is running at {site.url}. Press Ctrl+C to stop.")
    try:
        site.serve_forever()
    except KeyboardInterrupt:
        pass
