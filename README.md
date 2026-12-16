# Shelf Control

A Python course project to track materials for DIY projects. I often use materials bought at different times, so Shelf Control keeps track of what I have and estimates what I spent on each project.

## What it does

- Add stock and record material usage, with or without a project.
- View and search stock, show the individual records, or export the summary to CSV.
- Correct stock entries and project usage. Rename materials or merge duplicates after confirmation.

The data stays in a local SQLite database. Project estimates use the current weighted purchase price. Stock with no known purchase price still counts towards the quantity, but not towards that average.

## Setup

Run these commands in Windows CMD from the project folder:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If you don't have a `settings.json` yet, run `copy settings.example.json settings.json`.

The database file is set in `settings.json`. A relative path starts next to `main.py`. To use the demo database with the example settings, put `shelf_control_demo.db` next to `main.py`. If the file is missing, the program starts with an empty database.

## Run

```cmd
.venv\Scripts\python.exe main.py
```

Use `B` to go back, `M` for the main menu where shown, and `Q` to quit. Use a dot for decimals.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest
```

The tests use separate databases and export files. Local settings, databases and CSV exports are not included in Git.
