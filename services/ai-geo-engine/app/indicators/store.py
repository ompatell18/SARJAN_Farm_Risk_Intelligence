"""Process-local store of calculated indicator results (Phase 4).

Since Phase 5 this is the in-memory implementation of :class:`app.storage.repository.ResultRepository`;
results are lost when the process restarts and are not shared between worker processes.
"""

from __future__ import annotations

from app.storage.repository import InMemoryResultRepository


class IndicatorStore(InMemoryResultRepository):
    def __init__(self, max_items: int = 1000) -> None:
        super().__init__(max_items, name="indicator_results")
