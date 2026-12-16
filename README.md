# Shelf Control

A Python course project to track materials for DIY projects. I often use materials bought at different times, so Shelf Control keeps track of what I have and estimates what I spent on each project.

## What it does

- Add stock and record material usage, with or without a project.
- View and search stock, show the individual records, or export the summary to CSV (semicolons between columns, commas for decimals).
- Correct or undo purchases and material usage. Edit material and project details or merge duplicate materials.
- Delete materials or projects only when they have no linked bookings. Change a unit only when the material has no bookings.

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

Use `B` to go back, `M` for the main menu where shown, and `Q` to quit. To use a navigation letter as a name, put it in double quotes, for example `"Q"`. Use a comma or dot for decimals, without thousands separators. Booking times are displayed in your computer's local time zone.

## Example

With the demo database provided separately, choose **Show stock report**:

```text
Material     In stock   Unit price
MDF 18 mm        1 m2   10,00 / m2
Screws      80 pieces   0,10 / piece
Wood glue    0 pieces   6,00 / piece
```

Open **Wall shelf** under **Manage projects** to see an estimated material cost of 18,00.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest
```

The tests use separate databases and export files. Don't include your local settings, database or generated CSV files when committing.
