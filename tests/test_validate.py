import pytest

from leavers.validate import Leaver, find_problems, read_list


def leaver(line=2, employee_no="1", name="Nora Eksempel", end_date="2026-11-30"):
    return Leaver(line, employee_no, name, end_date)


def test_a_correct_row_has_no_problems():
    assert find_problems([leaver()]) == {}


@pytest.mark.parametrize("text", ["30.11.2026", "2026-02-30", "20261130", "soon"])
def test_dates_must_be_real_and_written_as_iso(text):
    assert "is not a date" in find_problems([leaver(end_date=text)])[2]


def test_missing_values_are_named():
    assert find_problems([leaver(name="", end_date="")]) == {2: "missing name, end_date"}


def test_neither_row_is_used_when_an_employee_is_listed_twice():
    rows = [leaver(2, end_date="2026-11-30"), leaver(3, end_date="2026-12-31"), leaver(4, employee_no="2")]
    assert set(find_problems(rows)) == {2, 3}


def test_list_from_excel_with_byte_order_mark_and_spaces(tmp_path):
    path = tmp_path / "list.csv"
    path.write_text("employee_no,name,end_date\n 1 ,Ingrid Prøve, 2026-11-30\n", encoding="utf-8-sig")
    assert read_list(path) == [Leaver(2, "1", "Ingrid Prøve", "2026-11-30")]


def test_list_without_a_required_column_is_refused(tmp_path):
    path = tmp_path / "list.csv"
    path.write_text("employee_no,name\n1,Nora\n", encoding="utf-8")
    with pytest.raises(ValueError, match="end_date"):
        read_list(path)
