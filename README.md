# Shelf Control

A Python course project to keep track of materials for DIY projects.
I often use materials bought at different times, so it is difficult to know how much a project has cost.

## Current version

You can add materials and find them by id.
The data is saved in a SQLite database.

Stock tracking, project cost estimates and CSV export will be added later.

## Setup

Run these commands in Windows CMD from the project folder:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy settings.example.json settings.json
```

The database filename is set in `settings.json`.
The database is created next to `main.py` when you first run the program.
A new database starts empty.

## Run

```cmd
.venv\Scripts\python.exe main.py
```

The menu lets you find a material, add one or quit.
Supported units are `piece`, `meter` and `m2`.

## Tests

Run the tests from the project folder:

```cmd
.venv\Scripts\python.exe -m pytest
```

The four tests check adding and retrieving materials and stock entries,
and handling missing materials.

Each test uses a fresh in-memory SQLite database, so the tests do not
change your saved data.
