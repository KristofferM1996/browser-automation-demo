"""Makes 1000 made-up employees and a list where all of them leave. The same every time."""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).parents[1] / "data"
FIRST = "Nora Emil Ingrid Jonas Sara Oskar Maja Filip Thea Lukas Ella Noah Sofie Henrik Amalie Jakob Leah Aksel".split()
LAST = "Eksempel Testmann Prøve Demodal Fiktiv Mønster Øvelse Utkast Skisse Kladd Modell Påfunn".split()
COMPANIES = ["Fjordbris AS", "Nordlys Verksted AS", "Solsiden Drift AS", "Lyngheia Kantine AS", "Tindebrus AS"]


def main():
    pick = random.Random(1000)  # noqa: S311
    employees, leavers = [], []
    for number in range(2001, 3001):
        name = f"{pick.choice(FIRST)} {pick.choice(LAST)}"
        start = date(2016, 1, 4) + timedelta(days=pick.randrange(3800))
        end = date(2026, 11, 30) - timedelta(days=pick.choice([0, 0, 0, 0, 10, 15, 17]))
        row = {
            "employee_no": number,
            "name": name,
            "company": pick.choice(COMPANIES),
            "start_date": start,
            "end_date": "",
            "monthly_salary": pick.randrange(36000, 62000, 500),
            "contract_status": "Active",
        }
        leaver = {"employee_no": number, "name": name, "end_date": end}
        chance = pick.random()
        if chance < 0.06:
            # Never started: no salary, and a start date close to the end date
            row |= {"monthly_salary": "", "start_date": end - timedelta(days=number % 60)}
        elif chance < 0.08:
            row |= {"end_date": end, "contract_status": "Ended"}  # done before
        elif chance < 0.095:
            row |= {"end_date": end - timedelta(days=30), "contract_status": "Ended"}  # another end date
        elif chance < 0.11:
            leaver["name"] = name[:-1]
        elif chance < 0.12:
            leaver["end_date"] = f"{end:%d.%m.%Y}"
        employees.append(row)
        leavers.append(leaver)
    for name, rows in (("employees-1000.csv", employees), ("leavers-1000.csv", leavers)):
        with (DATA / name).open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
