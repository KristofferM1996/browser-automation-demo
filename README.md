# Browser Automation Demo

A Python program that registers people who have left their jobs, in an HR website without an API. It sets the end date and the contract status. It uses Selenium, checks every row before saving, and reads the result back afterwards.

**Everything here is made up:** the website, the companies and the people. It is based on a program I made in my own time, which was then used at work. The logic is the same, but the code is rewritten, and it contains no data, screenshots or internal names from any employer.

![The report after a run: registered, already done and needs review](docs/report.png)

*The report from the example list, shown as a table.*

## The problem

Someone gets a list of leavers and updates each person in a website by hand. It is slow, and mistakes are easy to make. Automating the clicks is the simple part. The program must also know when *not* to save.

## What it does

For each row in the list, the program:

1. checks for missing values, invalid dates and people listed twice
2. finds the person and compares the name with the system
3. checks whether the person has a registered salary, which decides what to save:

   | Salary registered | End date | Contract status |
   |---|---|---|
   | Yes | the date in the list | Ended |
   | No, the person never started | none | Never started |

4. compares this with the start date, end date and status already in the system
5. saves only what is missing
6. opens the person again and checks that everything was stored

Anything unclear is left for a person to look at. The program never guesses.

## Try it

You need Python 3.12 or newer and Chrome or Edge.

```
git clone https://github.com/KristofferM1996/browser-automation-demo.git
cd browser-automation-demo
python -m pip install -r requirements.txt
python -m leavers data/leavers.csv --dry-run
python -m leavers data/leavers.csv
```

The program starts the demo website itself. `--dry-run` checks everything without saving. Add `--show` to watch the browser, or `--browser edge` to use Edge.

<img src="docs/demo-site.png" width="420" alt="The made-up HR website after an end date was saved">

*The made-up HR website, right after the program saved an end date.*

The example list has 12 rows, and most of them contain a mistake on purpose:

```
    8  needs review
    3  registered
    1  already done
```

The report in `output/` gives the reason for each row:

| Employee | Result | Reason |
|---|---|---|
| 1001 | registered | Ended, read back and checked |
| 1002 | registered | Never started, read back and checked |
| 1003 | needs review | '30.11.2026' is not a date written as YYYY-MM-DD |
| 1004 | needs review | the name does not match the system |
| 1006 | already done | |
| 1009 | needs review | the employee is in the list more than once |

## Choices worth explaining

**A slow page is never read as "no salary".** My first version waited two seconds for the salary row. If the row did not appear, it treated the person as someone who never started. A slow page could then give the wrong status. Now the page must say that there is no salary, and anything else is an error. A test covers this case.

**A failed save is never simply repeated.** The website may store a change and still answer with an error. The program therefore looks the person up again before a second attempt, and only saves what is missing. This also completes a person who was left half finished. Tests cover both cases.

**Neither row is used when a person is listed twice.** The list does not say which row is right.

**The run stops after three failures in a row.** By then the website is probably down or has changed. The remaining rows are marked `not tried`.

**One file knows the website.** Buttons, fields and the frame around the form are only named in `leavers/hr_site.py`. If the website changes, that is the file to update.

**Logs and reports use employee numbers, not names.** The numbers can still identify people, so real logs would need the same care as the list.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

There are 28 tests. Most check the rules without a browser. Five run the whole flow in a real browser against the demo website. GitHub Actions runs them all.

## Limits

- The demo website has no login, and it forgets all changes when it stops.
- It handles one person at a time.
- If a website has an API, use that instead. Browser automation breaks more easily.

## Files

| Path | Contents |
|---|---|
| `leavers/validate.py` | Checks on the list |
| `leavers/process.py` | Rules for what to save, skip or stop |
| `leavers/hr_site.py` | Selenium code for the website |
| `demo_site/server.py` | The made-up HR website |
| `data/` | Made-up employees and leavers |

The code was written with AI coding agents.
