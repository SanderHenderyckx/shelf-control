# Shelf Control

A Python course project to track materials for DIY projects. I often use materials bought at different times, so Shelf Control keeps track of what I have and estimates what I spent on each project.

## What it does

- Add stock and record material usage, with or without a project.
- View and search stock, show the individual records, or export the summary to CSV (semicolons between columns, commas for decimals).
- Correct or undo purchases and material usage. Edit material and project details or merge duplicate materials.
- Delete materials or projects only when they have no linked bookings. Change a unit only when the material has no bookings.

The data stays in a local SQLite database. Project estimates use the current weighted purchase price. The project total is rounded after adding up the costs. Stock with no known purchase price still counts towards the quantity, but not towards that average.

## Setup

Tested with Python 3.14.7. From Windows CMD, run:

```cmd
git clone https://github.com/SanderHenderyckx/shelf-control.git
cd shelf-control
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Shelf Control requires a `settings.json` file. On a fresh clone, create it with:

```cmd
copy settings.example.json settings.json
```

Keep your existing `settings.json` if you already have one. Its `database` setting names the file to open; a relative path starts next to `main.py`.

To use the demo data, place `shelf_control_demo.db` next to `main.py`.

## Run

```cmd
.venv\Scripts\python.exe main.py
```

Use `B` to go back, `M` for the main menu where shown, and `Q` to quit. To use a navigation letter as a name, put it in double quotes, for example `"Q"`. Use a comma or dot for decimals, without thousands separators. Booking times are displayed in your computer's local time zone.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest
```

Database and CSV tests are in `tests/test_database.py`; additional terminal tests are in `tests/test_cli.py`. They use separate databases and export files. Don't include your local settings, database or generated CSV files when committing.
