"""A small, made-up HR website without an API. It exists only so the automation has something to work on."""

import argparse
import csv
import threading
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DATA = Path(__file__).resolve().parent.parent / "data" / "employees.csv"

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>{title}</title>
<style>body{{font:16px system-ui;max-width:640px;margin:40px auto;padding:0 16px}}
dt{{font-weight:600;margin-top:8px}}dd{{margin:0}}label{{display:block;margin:12px 0}}
.error{{color:#a00}}.saved{{color:#060}}</style><h1>Demo HR</h1>{body}</html>"""

SEARCH = """<label>Employee number <input id="employee-no"></label><button id="search">Search</button>
<div id="result"></div><script>
document.getElementById('search').onclick = async () => {
  const no = document.getElementById('employee-no').value;
  const reply = await fetch('/lookup?no=' + encodeURIComponent(no));
  document.getElementById('result').innerHTML = await reply.text();
};</script>"""

EMPLOYEE = """<p><a href="/">Back to search</a></p>{message}
<dl><dt>Employee number</dt><dd id="number">{employee_no}</dd><dt>Name</dt><dd id="name">{name}</dd>
<dt>Company</dt><dd id="company">{company}</dd><dt>Start date</dt><dd id="start-date">{start_date}</dd>
<dt>End date</dt><dd id="end-date">{end_date}</dd></dl>
<form method="post"><label>New end date (YYYY-MM-DD) <input name="end_date" id="new-end-date"></label>
<button type="button" id="save">Save</button>
<p id="confirm" hidden>Register this end date? <button id="confirm-save">Yes, register</button></p></form>
<script>document.getElementById('save').onclick = () => document.getElementById('confirm').hidden = false;</script>"""


class DemoSite(ThreadingHTTPServer):
    """Holds the employees in memory. Restarting the site resets everything."""

    daemon_threads = True

    def __init__(self, port=0, delay=0.2, lose_reply_for=()):
        super().__init__(("127.0.0.1", port), Handler)
        with DATA.open(encoding="utf-8", newline="") as file:
            self.employees = {row["employee_no"]: row for row in csv.DictReader(file)}
        self.delay = delay
        # For these employees the first save goes through, but the site answers with an error.
        self.lose_reply_for = set(lose_reply_for)
        self.saves = []

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"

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
        elif self.employee():
            self.show_employee()
        else:
            self.reply(404, "Not found")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        employee = self.employee()
        if not employee:
            return self.reply(404, "Not found")
        number = employee["employee_no"]
        employee["end_date"] = form.get("end_date", [""])[0].strip()
        self.server.saves.append((number, employee["end_date"]))
        if number in self.server.lose_reply_for:
            self.server.lose_reply_for.discard(number)
            return self.reply(500, "Internal error")
        self.show_employee('<p class="saved" id="saved">End date registered</p>')

    def employee(self):
        prefix, _, number = urlparse(self.path).path.rpartition("/")
        return self.server.employees.get(number) if prefix == "/employee" else None

    def show_employee(self, message=""):
        values = {key: escape(value) for key, value in self.employee().items()}
        self.reply(200, PAGE.format(title="Employee", body=EMPLOYEE.format(message=message, **values)))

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
