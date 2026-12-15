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

- **1. Find material:** search by name or part of a name. Press Enter to list all materials. Select a result to see its remaining stock and weighted purchase price.
- **2. Add stock:** select a material, or create one from the search results. Enter the quantity and optionally the total purchase price for that quantity. Press Enter for an unknown price, or enter 0 if it was free.
- **3. Show stock report / 4. Export stock report:** view or export remaining quantities and weighted prices. The CSV is saved as `stock_report.csv` in the folder you launched the command from. The app asks before replacing an existing export.
- **5. Correct a purchase:** select a material and a dated purchase line. Correct its quantity or total price. Enter keeps a value; `U` clears the price. Confirm before saving.
- **6. Record material usage:** deduct a quantity and optionally link it to an existing or new project. If you enter more than is available, the app warns you and asks whether to continue. This lets you record usage before entering a missing purchase.
- **7. Show project material cost:** view the usage lines and the estimated material cost for a project. If a material has no known purchase price, the app marks the total as unknown and shows the known subtotal when there is one.

Supported units: `piece`, `meter` and `m2`. Use a dot for decimals. Use `Q` to go back or cancel where shown.

## How stock and prices are calculated

Remaining stock is purchases minus usage. The stock report combines material records with the same name and unit. Purchases, corrections and usage still belong to the material record you select.

The weighted unit price is the sum of known purchase prices divided by the total quantity from those purchases. Purchases with an unknown price count towards stock but not the average. This is a purchase-history average, not a valuation of individual batches remaining on the shelf.

Opening a project report recalculates the estimate using the weighted purchase prices known at that moment. A new purchase or a corrected price can change an earlier estimate; the app does not save a fixed project total. The project report estimates material cost only; it does not calculate labour, overhead or a selling price.

## Tests

```cmd
.venv\Scripts\python.exe -m pytest
```

The tests use separate databases and temporary export files. They cover material lookup, stock calculations, corrections, project costs, older databases and CSV export without touching your saved data.
