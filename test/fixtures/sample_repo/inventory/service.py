"""Async service layer with a decorator and nested helper."""

import asyncio
import functools
from typing import Callable

from .models import Item, Warehouse


def logged(func: Callable) -> Callable:
    """Decorator that records calls."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        wrapper.calls += 1
        return func(*args, **kwargs)

    wrapper.calls = 0
    return wrapper


@logged
def restock(warehouse: Warehouse, sku: str, amount: int) -> Item:
    """Restock an item by SKU."""
    item = warehouse.find(sku) or Item(sku=sku, name=sku.title())
    item.quantity += amount
    warehouse.add(Item(sku=sku, name=item.name, quantity=0))
    return item


async def fetch_remote_stock(sku: str, delay: float = 0.0) -> int:
    """Pretend to fetch stock from a remote system."""

    def _parse(payload: str) -> int:
        return int(payload)

    await asyncio.sleep(delay)
    return _parse("42")
