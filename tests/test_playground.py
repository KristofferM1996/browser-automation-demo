import json
from collections import Counter

from demo_site.playground import example_list, run


def results(rows, tmp_path, trouble=""):
    return json.loads(run(json.dumps(rows), trouble, tmp_path))["results"]


def changed(number, **new):
    return [row | new if row["employee_no"] == number else row for row in json.loads(example_list())]


def test_the_example_list(tmp_path):
    found = Counter(r["status"] for r in results(json.loads(example_list()), tmp_path))
    assert found == {"registered": 10, "already done": 1, "needs review": 1}


def test_a_lost_answer_is_looked_up_and_not_saved_twice(tmp_path):
    answer = json.loads(run(example_list(), "lost", tmp_path))
    (lost,) = [step for step in answer["steps"] if not step["answered"]]
    same = [s for s in answer["steps"] if (s["no"], s["do"]) == (lost["no"], lost["do"])]
    assert len(same) == 1
    assert Counter(r["status"] for r in answer["results"])["registered"] == 10


def test_it_stops_when_the_website_is_down(tmp_path):
    found = Counter(r["status"] for r in results(json.loads(example_list()), tmp_path, "down"))
    assert (found["failed"], found["not tried"]) == (3, 5)


def test_a_visitors_mistakes_are_stopped(tmp_path):
    for new in ({"name": "Ella Fiktive"}, {"end_date": "30.11.2026"}, {"end_date": "2019-08-31"}, {"end_date": ""}):
        (row,) = [r for r in results(changed("1011", **new), tmp_path) if r["employee_no"] == "1011"]
        assert row["status"] == "needs review", new
