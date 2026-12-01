# Shelf Control

This is my Python course project. It tracks DIY materials and estimates project costs.

## What works now

- Add a material with a name, unit and optional description.
- Find a material by its id.
- Materials are saved in a SQLite database between runs.

Stock entry methods are available in the database code. Stock management through the menu, project costs and CSV reports are still planned.

## Setup (Windows CMD)

Open CMD in the project folder. Create a virtual environment and install the packages:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create your local settings file:

```cmd
copy settings.example.json settings.json
```

The `database` value in `settings.json` is the database filename. The example uses `shelf_control_demo.db`. The file is created next to `main.py` on the first run, with empty tables. An existing database is reused. You can choose a different filename to start with an empty database.

`settings.json`, database files and `.venv` stay on your computer and are not included in Git.

## Run

From the project folder:

```cmd
.venv\Scripts\python.exe main.py
```

Or run `main.py` in Spyder with the project interpreter selected. Always start with `main.py`.

Choose `2` to add a material, `1` to find one by id, or `0` to quit. Units are `piece`, `meter` and `m2`.

## Tests

Automated tests will be added in week 10.
