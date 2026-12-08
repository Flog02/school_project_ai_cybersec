"""Known-value checks for the agreement statistic used in the paper."""
import numpy as np
import pytest

from src.analysis import cohen_kappa


def test_kappa_perfect_agreement():
    a = np.array(["yes", "no", "yes", "no"])
    assert cohen_kappa(a, a.copy()) == pytest.approx(1.0)


def test_kappa_textbook_example():
    # 2x2 table: yes/yes 20, yes/no 5, no/yes 10, no/no 15  -> po=0.70, pe=0.50, kappa=0.40
    a = np.array(["yes"] * 25 + ["no"] * 25)
    b = np.array(["yes"] * 20 + ["no"] * 5 + ["yes"] * 10 + ["no"] * 15)
    assert cohen_kappa(a, b) == pytest.approx(0.40)


def test_kappa_chance_level_is_zero():
    a = np.array(["yes", "yes", "no", "no"])
    b = np.array(["yes", "no", "yes", "no"])
    assert cohen_kappa(a, b) == pytest.approx(0.0)
