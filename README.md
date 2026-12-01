# Shelf Control

A Python CLI tool for tracking DIY material inventory and project costs.

## Planned features

- Register material purchases and available stock.
- Record material usage per project.
- Track unused materials bought for planned projects.
- Calculate project material costs.
- Estimate small consumables separately.
- Export reports to CSV.

## Status

Week 8 database foundation completed.

Implemented:

- SQLite schema with four related tables.
- Material creation and retrieval.
- Stock entry creation and retrieval.
- Custom exception for missing materials.
- Demonstration of persistent storage.

Currently, only the database demonstration is available. Run `python database.py` twice to check that data is saved between runs.
