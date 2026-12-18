"""History seasons used by the Phase 3 model (taken from the Phase 2 season calendar)."""

from __future__ import annotations

from app.datasets.synthetic.config import SyntheticDatasetConfig
from app.datasets.synthetic.generator import build_seasons

_ALL = build_seasons(SyntheticDatasetConfig().history_start_year)
_HIST = _ALL[_ALL["is_history"]]

#: The five observed seasons before the loan-sanction prediction point, in order.
HISTORY_SEASONS: tuple[str, ...] = tuple(_HIST["season_id"])
SEASON_TYPE: dict[str, str] = dict(zip(_ALL["season_id"], _ALL["season_type"], strict=True))
SEASON_INDEX: dict[str, int] = {s: i + 1 for i, s in enumerate(HISTORY_SEASONS)}
OUTCOME_SEASON: str = str(_ALL[~_ALL["is_history"]]["season_id"].iloc[0])
N_HISTORY = len(HISTORY_SEASONS)


def check_history_seasons(season_ids: list[str], what: str) -> list[str]:
    """Return problems if ``season_ids`` is not exactly the five history seasons (any order)."""
    problems = []
    if OUTCOME_SEASON in season_ids:
        problems.append(f"{what}: {OUTCOME_SEASON} is the financed (outcome) season and is not available at the "
                        "prediction point")
    unknown = sorted(set(season_ids) - set(HISTORY_SEASONS) - {OUTCOME_SEASON})
    if unknown:
        problems.append(f"{what}: unknown season ids {unknown}; expected {list(HISTORY_SEASONS)}")
    dupes = sorted({s for s in season_ids if season_ids.count(s) > 1})
    if dupes:
        problems.append(f"{what}: duplicate seasons {dupes}")
    missing = [s for s in HISTORY_SEASONS if s not in season_ids]
    if missing:
        problems.append(f"{what}: missing seasons {missing}")
    return problems
