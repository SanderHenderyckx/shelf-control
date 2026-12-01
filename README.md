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

Run `database.py` to execute the demonstration:

```cmd
python database.py
```

In Spyder, open `database.py` and press F5.

The demonstration creates `shelf_control_demo.db` in the working directory.
Each run adds sample data. The database file is excluded from Git.

The interactive menu and remaining planned features are not implemented yet.
