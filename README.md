# Offboarding Bot

[![Tests](https://github.com/KristofferM1996/offboarding-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/KristofferM1996/offboarding-bot/actions/workflows/tests.yml)

**Registers people who have left their jobs, in an HR website without an API. 1,000 people take just over three minutes on the demo website.**

## [Watch it register 1,000 people, then try to fool it](https://kristofferm1996.github.io/offboarding-bot/)

| 1,000 people | Time |
|---|---|
| By hand, 30 seconds each | 8 hours 20 minutes |
| The bot with one browser | 18 minutes 3 seconds |
| **The bot with eight browsers** | **3 minutes 10 seconds** |

The two runs with the bot were measured in real Chrome, and every registered person was checked in the website afterwards. 30 seconds by hand is my own estimate, from doing this kind of work.

The program sets the end date and the contract status. It checks every row before saving, and reads the result back afterwards.

**Everything here is made up:** the website, the companies and the people. It is based on a program I made in my own time, which was then used at work. The logic is the same, but the code is rewritten, and it contains no data, screenshots or internal names from any employer.

<img src="docs/demo.gif" width="560" alt="The program finds two employees, saves the changes and opens each person again to check">

*A real run in the made-up HR website, slowed down.*

![The report after a run: ten registered, one already done and one that needs review](docs/report.png)

*The report from the example list. The program makes it as an Excel file and a CSV file.*

`Python` · `Selenium` · `openpyxl` · `pytest` · `HTML and JavaScript` · `GitHub Actions`

## The problem

Someone gets a list of leavers and updates each person in a website by hand. It is slow, and mistakes are easy to make. Automating the clicks is the simple part. The program must also know when *not* to save.

## What it does

For each row in the list, the program:

1. checks for missing values, invalid dates, dates that have not come yet and people listed twice
2. finds the person and compares the name with the system
3. checks whether the person has a registered salary, which decides what to save:

   | Salary registered | End date | Contract status |
   |---|---|---|
   | Yes | the date in the list | Ended |
   | No, the person never started | none | Never started |

4. compares this with the start date, end date and status already in the system
5. saves only what is missing
6. opens the person again and checks that everything was stored

Anything unclear is left for a person to look at. That includes a missing start date, and someone without a salary who started more than 90 days before the end date. The program never guesses.

## Try it

You need Python 3.12 or newer and Chrome or Edge.

```
git clone https://github.com/KristofferM1996/offboarding-bot.git
cd offboarding-bot
python -m pip install -r requirements.txt
python -m leavers data/leavers.csv --dry-run
python -m leavers data/leavers.csv
```

To run the 1,000 people yourself, with eight browsers that share the list:

```
python -m leavers data/leavers-1000.csv --browsers 8
```

The program starts the demo website itself. `--dry-run` checks everything without saving. Add `--show` to watch the browser, or `--browser edge` to use Edge.

The example list has 12 rows. Ten are registered, one was done before, and one is left for a person because the system already has another end date:

```
   10  registered
    1  already done
    1  needs review
```

The report in `output/` gives the reason for each row, and the end date and status before and after. The list can be separated with commas or semicolons, so a CSV file from a Norwegian Excel also works.

### Go on after a stop

Every person is written to the report as soon as they are finished. If a run stops halfway, the same command with `--resume` skips everyone who is finished, and looks up the rest again:

```
python -m leavers data/leavers.csv --resume output/report-20261231-120000.csv
```

The demo website forgets everything when it stops. To try this, keep it running with `python -m demo_site.server`, and add `--url http://127.0.0.1:8000` to both commands.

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

**Several browsers share one list.** Each of them takes the next person when it is ready. Two browsers can never work on the same person, because someone who is listed twice is not used at all. The default is one browser, since more of them put more load on the website. Ask the people who run it first.

**It looks more often, instead of waiting longer.** Selenium checks the page twice a second as standard. Checking 20 times a second almost halved the time, and the limit for a slow page is the same as before.

**A browser that stops is replaced.** When Chrome's driver dies, the errors come from the network library and not from Selenium. An earlier version did not catch them, so the program stopped without a report. Now it closes the old browser, opens a new one and looks the person up again. A test ends the driver in the middle of a run.

**Neither row is used when a person is listed twice.** The list does not say which row is right.

**The run stops after three failures in a row.** By then the website is probably down or has changed. The remaining rows are marked `not tried`. With several browsers, a person who is saved a moment later does not start the run again.

**One file knows the website.** Buttons, fields and the frame around the form are only named in `leavers/hr_site.py`. If the website changes, that is the file to update.

**Logs and reports use employee numbers, not names.** If a name is in the wrong column, it is not shown. The numbers can still identify people, so real logs would need the same care as the list.

## Where to look

| Path | Contents |
|---|---|
| `leavers/validate.py` | Checks on the list |
| `leavers/process.py` | Rules for what to save, skip or stop |
| `leavers/hr_site.py` | Selenium code for the website |
| `leavers/report.py` | The Excel and CSV reports, and who to skip with `--resume` |
| `demo_site/server.py` | The made-up HR website |
| `demo_site/playground.py`, `site/` | The web page where you can change the list. Build it with `python scripts/build_demo.py --serve` |
| `data/` | Made-up employees and leavers |

## Tests

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m mypy
python -m pytest
```

There are 104 tests. Most check the rules without a browser. Thirteen run the whole flow in a real browser against the demo website, and thirteen use the web page like a visitor. GitHub Actions runs them in Chrome, and the whole flow also in Edge on Windows.

## Limits

- The demo website has no login, and it forgets all changes when it stops.
- The times are from my own PC and a made-up website that waits 0.2 seconds before each search result. A slower website makes the bot slower. `scripts/time_big_list.py` repeats the measurement.
- If a website has an API, use that instead. Browser automation breaks more easily.

The code was written with AI coding agents. [MIT licence](LICENSE).
