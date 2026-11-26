"""An answer may state only numbers its sources gave."""

from capacity_planner.grounding import ungrounded


def test_separators_and_zeros_normalize() -> None:
    assert ungrounded("1,855 items, 11.40 weeks, week 05", ["1855 11.4 5"]) == set()


def test_percent_needs_the_percent_number() -> None:
    assert ungrounded("Juniper is 74% likely", ["0.74"]) == {"74"}
    assert ungrounded("Juniper is 74% likely", ['{"chance_on_time_percent": 74}']) == set()


def test_dates_ground_their_parts() -> None:
    assert ungrounded("done by Mar 12, 2027", ['"2027-03-12"']) == set()


def test_invented_number_is_caught() -> None:
    assert ungrounded("about 30 items a week", ['{"chance_on_time_percent": 48}']) == {"30"}
