# Inventory Fixture

A tiny repository used to pin ChunkHive's chunking output.

## Installation

```bash
pip install inventory
```

## Usage

Create a warehouse and add items:

```python
from inventory import Item, Warehouse

w = Warehouse("main")
w.add(Item(sku="A1", name="Widget", quantity=3))
```

### Notes

- Capacity defaults to 100 units.
- SKUs are case-insensitive.
