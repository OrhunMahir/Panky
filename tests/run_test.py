import time

import pytest

from panky.run import safe_cell, with_timeout


@pytest.mark.parametrize("cell", ["=HYPERLINK(\"x\")", "+1", "-2+3", "@SUM(A1)", "\tx", "\rx"])
def test_formula_cells_are_neutralised(cell):
    assert safe_cell(cell) == "'" + cell


@pytest.mark.parametrize("cell", ["{}", "{\"number\": \"=1\"}", "doc-0123", "pay", "not_pay", ""])
def test_normal_cells_are_unchanged(cell):
    assert safe_cell(cell) == cell


def test_with_timeout_returns_the_value():
    assert with_timeout(lambda: 42, 1) == 42


def test_with_timeout_gives_up_on_a_hanging_call():
    start = time.time()
    with pytest.raises(TimeoutError):
        with_timeout(lambda: time.sleep(5), 0.2)
    assert time.time() - start < 2


def test_with_timeout_passes_errors_on():
    def boom():
        raise ValueError("bad pdf")

    with pytest.raises(ValueError, match="bad pdf"):
        with_timeout(boom, 1)
