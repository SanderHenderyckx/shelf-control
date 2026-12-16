# Shelf Control

Shelf Control is a Python command-line tool for tracking DIY materials and estimating what I spent on materials used in a project. It stores purchases and usage in a local SQLite database. No separate database server is needed.

## Setup

In Windows CMD, open the project folder and run:

```cmd
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy settings.example.json settings.json
```

If you already have a `settings.json`, keep it. The `database` setting gives the filename or path. Relative paths start from the folder containing `main.py`. With the example settings, put the demo database supplied with the submission next to `main.py` and name it `shelf_control_demo.db`. If that file does not exist when you start the program, the app creates a new, empty database instead.

The working settings, database and exported CSV are local files and are not committed.

## Run

```cmd
.venv\Scripts\python.exe main.py
```

- **1. Show stock report:** view remaining quantities and weighted prices. Use `D` to see the same material groups in one detailed report, with the individual records and descriptions indented under each total. Use `S` to search by name; press `B` in the report to go back to the main menu.
- **2. Add stock:** select a material, or create one from the search results. Use a name with at least one letter, and include a grade in the name if you need to keep grades separate. Enter the quantity and optionally the total purchase price for that quantity. Press Enter for an unknown price, or enter 0 if it was free.
- **3. Record material usage:** deduct a quantity and optionally link it to an existing or new project. If you enter more than is available, the app warns you and asks whether to continue. This lets you record usage before entering a missing purchase.
- **4. Export stock summary (CSV):** always includes all materials, even if you searched for a name in the on-screen report. enter a CSV file name or path, or press Enter for `stock_report.csv` in the current folder. If you decline to overwrite a file, you can choose another path or cancel.
- **5. Correct stock or material:** select a material, then choose a dated stock entry to correct its quantity or total price, or choose Rename material. Renaming keeps quantities and prices unchanged. If the name and unit already exist, the app previews the stock of both materials and offers a merge only after confirmation. A merge keeps the individual purchases and usage records, but project estimates may change because prices are recalculated. Enter keeps a value; `U` clears the price. Confirm before saving.
- **6. Manage projects:** open a project or enter 0 to create one. Choose Add material usage as often as needed without leaving the project. Each confirmed entry is saved immediately and the updated material cost is shown. Choose Correct material usage to fix a quantity or undo a mistaken project booking. If a material has no known purchase price, the app marks the total as unknown and shows the known subtotal when there is one.

Supported units: `piece`, `meter` and `m2`. Use a dot for decimals. In the detailed report, press `B` to return to the stock report or `S` to go straight to search. Windows CMD and other compatible terminals use standard yellow for prompts and red for errors; set `NO_COLOR` to disable them. Use `B` to go back or cancel where shown. Type `Q` and press Enter to quit from any prompt; unsaved input is discarded. Use `M` to go directly to the main menu from a project or the detailed stock report. Ctrl+C closes the app from any screen.

## How stock and prices are calculated

Remaining stock is purchases minus usage. The stock report combines material records with the same name and unit. Purchases, corrections and usage still belong to the material record you select.

The weighted unit price is the sum of known purchase prices divided by the total quantity from those purchases. Purchases with an unknown price count towards stock but not the average. This is a purchase-history average, not a valuation of individual batches remaining on the shelf.

Opening a project report recalculates the estimate using the weighted purchase prices known at that moment. A new purchase or a corrected price can change an earlier estimate; the app does not save a fixed project total. The displayed project total adds up the line costs rounded to two decimal places. The project report estimates material cost only; it does not calculate labour, overhead or a selling price.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest
```

The tests use separate databases and temporary export files. They cover material lookup, stock calculations, corrections, project costs, older databases and CSV export without touching your saved data.
