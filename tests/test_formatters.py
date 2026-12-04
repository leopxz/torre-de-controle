from datetime import UTC, datetime, timedelta

import pytest

from torre.models import Run
from torre.schemas import RunStatus
from torre.web.formatters import (
    format_duration,
    format_hours,
    format_local_time,
    format_percent,
    format_run_duration,
)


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


def test_format_run_duration() -> None:
    inicio = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
    finalizada = Run(
        status=RunStatus.SUCCEEDED, started_at=inicio, finished_at=inicio + timedelta(seconds=65)
    )
    rodando = Run(status=RunStatus.RUNNING, started_at=inicio, finished_at=None)

    assert format_run_duration(finalizada) == "1 min 05 s"
    assert format_run_duration(rodando) == "—"


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        (0, "0 h"),
        (0.75, "45 min"),
        (1.0, "1 h"),
        (1.5, "1,5 h"),
        (112.4, "112 h"),
    ],
)
def test_format_hours(hours: float, expected: str) -> None:
    assert format_hours(hours) == expected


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
