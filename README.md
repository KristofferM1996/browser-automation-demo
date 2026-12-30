# Browser Automation Demo

A Python program that registers end dates for people who have left their jobs, in an HR website without an API. It uses Selenium, checks every row before saving, and reads the result back afterwards.

**Everything here is made up:** the website, the companies and the people. I have automated similar tasks at work. This is new code, with no code, data or screenshots from any employer.

## The problem

Someone gets a list of leavers and types each end date into a website by hand. It is slow, and mistakes are easy to make. Automating the clicks is the simple part. The program must also know when *not* to save.

## What it does

For each row in the list, the program:

1. checks for missing values, invalid dates and people listed twice
2. finds the person and compares the name with the system
3. compares the end date with the start date and any end date already registered
4. saves the date
5. opens the person again and checks that the right date was stored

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

The example list has 12 rows, and most of them contain a mistake on purpose:

```
    8  needs review
    3  registered
    1  already done
```

The report in `output/` gives the reason for each row:

| Employee | Result | Reason |
|---|---|---|
| 1001 | registered | read back and checked |
| 1003 | needs review | '30.11.2026' is not a date written as YYYY-MM-DD |
| 1004 | needs review | the name does not match the system |
| 1006 | already done | |
| 1009 | needs review | the employee is in the list more than once |

## Choices worth explaining

**A failed save is never simply repeated.** The website may store the date and still answer with an error. The program therefore looks the person up again before a second attempt. If the date is there, it does not save again. A test covers this case.

**Neither row is used when a person is listed twice.** The list does not say which row is right.

**The run stops after three failures in a row.** By then the website is probably down or has changed. The remaining rows are marked `not tried`.

**One file knows the website.** Buttons and fields are only named in `leavers/hr_site.py`. If the website changes, that is the file to update.

**Logs and reports use employee numbers, not names.** The numbers can still identify people, so real logs would need the same care as the list.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
```

There are 21 tests. Most check the rules without a browser. Three run the whole flow in a real browser against the demo website. GitHub Actions runs them all.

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
