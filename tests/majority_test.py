from panky.majority import voted


def test_two_readings_outvote_the_base():
    base = {"issuer": {"name": "Aciers Berset Särl", "uid": "CHE-017.290.527"}, "total": 10.0}
    readings = [base, {"issuer": {"name": "Aciers Berset Sàrl", "uid": None}, "total": 10.0},
                {"issuer": {"name": "Aciers Berset Sàrl", "uid": None}, "total": 10.0}]
    out = voted(base, readings)
    assert out["issuer"]["name"] == "Aciers Berset Sàrl"
    assert out["issuer"]["uid"] == "CHE-017.290.527"  # an empty majority never empties a field


def test_one_reading_is_not_enough_and_empty_stays_empty():
    base = {"total": 10.0, "subtotal": None}
    readings = [base, {"total": 12.0, "subtotal": 9.0}, {"total": 13.0, "subtotal": 9.0}]
    assert voted(base, readings) == base


def test_dates_go_together_and_keep_the_terms():
    base = {"issued_on": "2025-09-28", "due_on": "2025-10-28"}
    good = {"issued_on": "2025-09-14", "due_on": "2025-09-28"}
    assert voted(base, [base, good, good]) == good
    odd = {"issued_on": "2025-09-14", "due_on": "2025-09-29"}  # 15 days: no payment term
    assert voted(base, [base, odd, odd]) == base
