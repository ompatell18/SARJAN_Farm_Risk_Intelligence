"""Repository interface for stored results and the in-memory implementation."""

from __future__ import annotations

import copy
import threading
from abc import ABC, abstractmethod
from collections import OrderedDict
from typing import Any


class ResultRepository(ABC):
    """Key -> JSON-like result document. Implementations must return copies, never shared objects."""

    @abstractmethod
    def put(self, key: str, document: dict[str, Any]) -> None: ...

    @abstractmethod
    def get(self, key: str) -> dict[str, Any] | None: ...

    @abstractmethod
    def __len__(self) -> int: ...

    @abstractmethod
    def describe(self) -> dict[str, Any]:
        """Backend name and durability, reported in API responses so durability is never overstated."""


class InMemoryResultRepository(ResultRepository):
    """Bounded, thread-safe LRU kept in process memory (not durable, not shared across workers)."""

    backend = "in_memory"

    def __init__(self, max_items: int = 1000, name: str = "results") -> None:
        self.max_items = max(1, int(max_items))
        self.name = name
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, key: str, document: dict[str, Any]) -> None:
        with self._lock:
            self._data[key] = copy.deepcopy(document)
            self._data.move_to_end(key)
            while len(self._data) > self.max_items:
                self._data.popitem(last=False)

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            self._data.move_to_end(key)
            return copy.deepcopy(item)

    def __len__(self) -> int:
        return len(self._data)

    def describe(self) -> dict[str, Any]:
        return {"backend": self.backend, "name": self.name, "durable": False, "shared_across_workers": False,
                "max_items": self.max_items, "stored": len(self),
                "note": "In-memory storage: results are lost on restart and are not shared between workers"}
