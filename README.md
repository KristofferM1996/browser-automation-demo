# Offboarding Bot

[![Tests](https://github.com/KristofferM1996/offboarding-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/KristofferM1996/offboarding-bot/actions/workflows/tests.yml)

## [Try to fool the bot in your browser](https://kristofferm1996.github.io/offboarding-bot/)

Put mistakes in the list, and see what it refuses to save. The rules are the real Python code, running in the browser.

A Python program that registers people who have left their jobs, in an HR website without an API. It sets the end date and the contract status. It uses Selenium, checks every row before saving, and reads the result back afterwards.

**Everything here is made up:** the website, the companies and the people. It is based on a program I made in my own time, which was then used at work. The logic is the same, but the code is rewritten, and it contains no data, screenshots or internal names from any employer.

<img src="docs/demo.gif" width="560" alt="The program finds two employees, saves the changes and opens each person again to check">

*A real run in the made-up HR website, slowed down.*

![The report after a run: ten registered, one already done and one that needs review](docs/report.png)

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
git clone https://github.com/KristofferM1996/offboarding-bot.git
cd offboarding-bot
python -m pip install -r requirements.txt
python -m leavers data/leavers.csv --dry-run
python -m leavers data/leavers.csv
```

The program starts the demo website itself. `--dry-run` checks everything without saving. Add `--show` to watch the browser, or `--browser edge` to use Edge.

The example list has 12 rows. Ten are registered, one was done before, and one is left for a person because the system already has another end date:

```
   10  registered
    1  already done
    1  needs review
```

The report in `output/` gives the reason for each row.

### See what it stops

A second list has mistakes on purpose, to show what the program refuses to save:

```
python -m leavers data/leavers-with-mistakes.csv
```

| Employee | Result | Reason |
|---|---|---|
| 1003 | needs review | '30.11.2026' is not a date written as YYYY-MM-DD |
| 1004 | needs review | the name does not match the system |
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

There are 35 tests. Most check the rules without a browser. Eight run the whole flow in a real browser against the demo website, and two of them check that the web page gives the same answers. GitHub Actions runs them all.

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
| `demo_site/playground.py`, `site/` | The web page where you can change the list. Build it with `python scripts/build_demo.py --serve` |
| `data/` | Made-up employees and leavers |

The code was written with AI coding agents.
