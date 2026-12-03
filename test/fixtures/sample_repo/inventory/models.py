"""Domain models for a tiny inventory system."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional

DEFAULT_CAPACITY = 100


@dataclass
class Item:
    """A stock-keeping unit."""

    sku: str
    name: str
    quantity: int = 0
    tags: List[str] = field(default_factory=list)

    @property
    def in_stock(self) -> bool:
        """Return True when at least one unit is available."""
        return self.quantity > 0

    def to_json(self) -> str:
        return json.dumps({"sku": self.sku, "name": self.name, "quantity": self.quantity})


class Warehouse:
    """Holds items and enforces a capacity limit."""

    def __init__(self, name: str, capacity: int = DEFAULT_CAPACITY) -> None:
        self.name = name
        self.capacity = capacity
        self._items: Dict[str, Item] = {}

    def add(self, item: Item) -> None:
        """Add an item, merging quantities for an existing SKU."""
        if self.total_units() + item.quantity > self.capacity:
            raise ValueError("capacity exceeded")
        existing = self._items.get(item.sku)
        if existing:
            existing.quantity += item.quantity
        else:
            self._items[item.sku] = item

    def find(self, sku: str) -> Optional[Item]:
        return self._items.get(sku)

    def total_units(self) -> int:
        return sum(item.quantity for item in self._items.values())

    @staticmethod
    def normalise_sku(raw: str) -> str:
        """Upper-case and strip a SKU."""
        return raw.strip().upper()

    class Report:
        """Nested class producing a plain-text summary."""

        def __init__(self, warehouse: "Warehouse") -> None:
            self.warehouse = warehouse

        def render(self) -> str:
            lines = [f"{sku}: {item.quantity}" for sku, item in self.warehouse._items.items()]
            return "\n".join(lines)
