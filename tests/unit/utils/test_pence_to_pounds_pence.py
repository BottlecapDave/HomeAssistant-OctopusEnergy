import pytest

from custom_components.octopus_energy.utils.conversions import pence_to_pounds_pence


@pytest.mark.parametrize(
  "value_in_pence,expected",
  [
    (None, None),
    (0, 0),
    (12345, 123.45),
    (-12345, -123.45),
    (1, 0.01),
    (-1, -0.01),
  ],
)
def test_when_pence_provided_then_pounds_returned(value_in_pence: float | None, expected: float | None):
  assert pence_to_pounds_pence(value_in_pence) == expected
