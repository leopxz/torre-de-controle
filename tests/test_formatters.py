from datetime import UTC, datetime

import pytest

from torre.web.formatters import format_duration, format_local_time, format_percent


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (None, "—"),
        (42, "42 s"),
        (59.6, "1 min 00 s"),
        (65, "1 min 05 s"),
        (3725, "1 h 02 min"),
    ],
)
def test_format_duration(seconds: float | None, expected: str) -> None:
    assert format_duration(seconds) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "—"), (0.5, "50%"), (1.0, "100%"), (2 / 3, "67%")],
)
def test_format_percent(value: float | None, expected: str) -> None:
    assert format_percent(value) == expected


def test_format_local_time_without_value() -> None:
    assert format_local_time(None) == "—"


def test_format_local_time_converts_utc_to_brasilia() -> None:
    meio_dia_em_brasilia = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)

    assert format_local_time(meio_dia_em_brasilia) == "03/12 12:00"


def test_format_local_time_accepts_custom_format() -> None:
    value = datetime(2026, 12, 3, 15, 0, 7, tzinfo=UTC)

    assert format_local_time(value, "%H:%M:%S") == "12:00:07"
