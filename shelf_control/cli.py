# -*- coding: utf-8 -*-

"""Terminal menu for Shelf Control."""

import atexit
import math
import os
import sqlite3
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from shelf_control.models import MaterialNotFoundError
from shelf_control.reports import export_stock_report


@lru_cache(maxsize=1)
def enable_windows_colors():
    """Enable escape-sequence colors in the current Windows console only."""
    from ctypes import WinDLL, byref, wintypes
    from msvcrt import get_osfhandle

    try:
        handle = get_osfhandle(sys.stdout.fileno())
        kernel = WinDLL("kernel32")
        kernel.GetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.LPDWORD)
        kernel.GetConsoleMode.restype = wintypes.BOOL
        kernel.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.SetConsoleMode.restype = wintypes.BOOL
        previous = wintypes.DWORD()
        if not kernel.GetConsoleMode(handle, byref(previous)):
            return False

        # Process ordinary control characters and ANSI sequences.
        mode = previous.value | 0x0001 | 0x0004
        if mode == previous.value:
            return True
        if not kernel.SetConsoleMode(handle, mode):
            return False
    except (OSError, ValueError):
        return False

    atexit.register(kernel.SetConsoleMode, handle, previous.value)
    return True


def accent(text, code):
    """Use normal-intensity ANSI colors only in compatible terminals."""
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return text
    if os.environ.get("TERM") == "dumb":
        return text
    if os.name == "nt" and not enable_windows_colors():
        return text
    return f"\033[{code}m{text}\033[0m"


class QuitRequested(Exception):
    """The user entered the global quit key."""


def ask(prompt):
    answer = input(accent(prompt, 33))
    if answer.strip().casefold() == "q":
        raise QuitRequested
    return answer


def show_error(message):
    print(accent(str(message), 31))


@dataclass
class MaterialDraft:
    """A new material that has not been saved yet."""

    name: str
    unit: str
    description: str | None


def material_label(database, material, show_details=False):
    label = f"{material.name} ({material.unit})"
    if show_details:
        quantity, _, _ = database.get_material_stock_summary(material.id)
        description = material.description or "No description"
        label += f" | {description} | Stock: {quantity:g} {material.unit} | #{material.id}"
    return label


def read_new_material(database, suggested_name=""):
    """Return a draft, an existing match, or None on cancellation."""
    print("\nNew material")
    print("  B: cancel new material and return to search")
    prompt = "Material name (B to cancel): "
    if suggested_name:
        prompt = f"Material name (Enter for {suggested_name}, B to cancel): "
    while True:
        name_input = ask(prompt).strip()
        if name_input.casefold() == "b":
            return None
        name = name_input or suggested_name
        if any(character.isalpha() for character in name):
            break
        show_error("Enter a material name with at least one letter.")
        prompt = "Material name (B to cancel): "
        suggested_name = ""

    print()
    units = {"1": "piece", "2": "meter", "3": "m2"}
    print("  1. Piece")
    print("  2. Meter")
    print("  3. Square meter (m2)")
    print("  B. Cancel new material and return to search")

    while True:
        unit_choice = ask("Enter a unit number (B to cancel): ").strip().casefold()
        if unit_choice == "b":
            return None
        if unit_choice in units:
            break
        show_error("Please choose 1, 2, 3 or B to cancel the new material.")

    unit = units[unit_choice]
    existing = [
        material for material in database.get_materials()
        if material.name.strip().casefold() == name.casefold() and material.unit == unit
    ]
    if existing:
        print("A material with this name and unit already exists.")
        for number, material in enumerate(existing, start=1):
            print(f"  {number}. {material_label(database, material, show_details=True)}")
        print("  B. Back to search")
        while True:
            answer = ask("Enter an existing material number (B to go back): ").strip().casefold()
            if answer == "b":
                return None
            try:
                selection = int(answer)
            except ValueError:
                selection = 0
            if 1 <= selection <= len(existing):
                return existing[selection - 1]
            show_error("Choose an option from the list.")

    description = ask("Description (Enter to skip, B to cancel): ").strip()
    if description.casefold() == "b":
        return None
    return MaterialDraft(name, unit, description or None)


def choose_material(database, allow_new=True, back_to="the main menu", initial_search=None):
    """Return the chosen material or draft and the last search term."""
    while True:
        if initial_search is None:
            print("\nType a material name or part of it.")
            print("  Enter: show all materials")
            print(f"  B: back to {back_to}")
            search = ask("Search: ").strip()
            if search.casefold() == "b":
                return None, None
        else:
            search = initial_search
            initial_search = None
            if search:
                print(f"\nMaterial results for: {search}")

        matches = [
            material
            for material in database.get_materials()
            if search.casefold() in material.name.casefold()
        ]

        print()
        if not matches:
            print("No materials found.")
        if allow_new:
            print("  0. Add new material")
        elif not matches:
            continue
        counts = {}
        for material in matches:
            key = (material.name.strip().casefold(), material.unit)
            counts[key] = counts.get(key, 0) + 1
        for number, material in enumerate(matches, start=1):
            key = (material.name.strip().casefold(), material.unit)
            label = material_label(database, material, show_details=counts[key] > 1)
            print(f"  {number}. {label}")
        print("  B. Back to search")

        while True:
            answer = ask("Enter a material number (B to search again): ").strip().casefold()
            if answer == "b":
                break
            if answer == "0" and allow_new:
                suggested_name = "" if matches else search
                material = read_new_material(database, suggested_name)
                if material is None:
                    break
                return material, search
            try:
                selection = int(answer)
            except ValueError:
                show_error("Enter a number from the list, or B to search again.")
                continue
            if 1 <= selection <= len(matches):
                return matches[selection - 1], search
            show_error("Enter a number from the list, or B to search again.")



CANCELLED = object()
BACK_TO_PROJECTS = object()
MAIN_MENU = object()


def read_number(prompt, minimum, allow_equal=False, default=CANCELLED, allow_unknown=False):
    """Retry a numeric input without asking for the other fields again."""
    while True:
        answer = ask(prompt).strip()
        if answer.casefold() == "b":
            return CANCELLED
        if not answer and default is not CANCELLED:
            return default
        if allow_unknown and answer.casefold() == "u":
            return None
        try:
            value = float(answer)
        except ValueError:
            show_error("Enter a number. Use a dot for decimals.")
            continue
        if math.isfinite(value) and (value > minimum or (allow_equal and value == minimum)):
            return value
        limit = "zero or more" if allow_equal else "greater than zero"
        show_error(f"Enter a finite number {limit}.")


def choose_number(prompt, count, allow_empty=False, allow_zero=False, allow_main=False):
    """Read a numbered choice and the shortcuts shown in that menu."""
    while True:
        answer = ask(prompt).strip().casefold()
        if answer == "b":
            return CANCELLED
        if allow_main and answer == "m":
            return MAIN_MENU
        if allow_empty and not answer:
            return None
        if allow_zero and answer == "0":
            return 0
        try:
            number = int(answer)
        except ValueError:
            number = 0
        if 1 <= number <= count:
            return number
        if allow_main:
            show_error("Enter a number, B for projects, or M for the main menu.")
        else:
            show_error("Enter a number from the list, or B to go back.")


def confirm(question):
    while True:
        answer = ask(f"{question} (y/n, Enter = no): ").strip().casefold()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        show_error("Enter y for yes or n for no.")


def price_text(price):
    return "Unknown" if price is None else f"{price:.2f}"


def correct_stock(database):
    search = None
    while True:
        material, search = choose_material(database, allow_new=False, initial_search=search)
        if material is None:
            return
        print(f"\nCorrect: {material.name} ({material.unit})")
        print("  1. Correct a stock entry")
        print("  2. Rename material")
        print("  B. Back to material selection")
        action = choose_number("Enter a menu number (B back to materials): ", 2)
        if action is CANCELLED:
            continue
        if action == 2:
            if rename_material(database, material):
                return
            continue

        history = database.get_purchase_history(material.id)
        if not history:
            print("No stock entries to correct for this material.")
            return

        print(f"\nStock entries: {material.name}")
        for number, (_, date, quantity, total_price) in enumerate(history, start=1):
            print(f"  {number}. {date} | {quantity:g} {material.unit} | Total price: {price_text(total_price)}")
        print("  B. Back to material selection")
        selected = choose_number("Enter a stock entry number (B back to materials): ", len(history))
        if selected is not CANCELLED:
            break

    entry_id, date, old_quantity, old_price = history[selected - 1]
    quantity = read_number(
        f"Quantity ({material.unit}, Enter to keep {old_quantity:g}, B to cancel): ",
        0, default=old_quantity
    )
    if quantity is CANCELLED:
        return
    total_price = read_number(
        f"Total price (Enter to keep {price_text(old_price)}, U for unknown, B to cancel): ",
        0, allow_equal=True, default=old_price, allow_unknown=True
    )
    if total_price is CANCELLED:
        return
    if quantity == old_quantity and total_price == old_price:
        print("No changes to save.")
        return

    remaining, _, _ = database.get_material_stock_summary(material.id)
    corrected_remaining = remaining - old_quantity + quantity
    print(f"{date}: {old_quantity:g} -> {quantity:g} {material.unit}; "
          f"total {price_text(old_price)} -> {price_text(total_price)}")
    if corrected_remaining < 0:
        print(f"Warning: remaining stock will be {corrected_remaining:g} {material.unit}.")
    if not confirm("Save correction?"):
        print("Correction cancelled.")
        return
    database.correct_purchase(entry_id, quantity, total_price)
    print("Stock entry corrected. Project estimates use the updated price.")


def rename_material(database, material):
    """Rename one material without touching its purchases or usage."""
    while True:
        name = ask("New material name (B back to materials): ").strip()
        if name.casefold() == "b":
            return False
        if not any(character.isalpha() for character in name):
            show_error("Enter a material name with at least one letter.")
            continue
        if name == material.name:
            print("No changes to save.")
            return True
        matches = [record for record in database.get_material_records(name, material.unit)
                   if record.id != material.id]
        if matches:
            if confirm_material_merge(database, material, matches):
                return True
            continue
        print(f'\nRename "{material.name}" to "{name}"?')
        print("Existing stock and project usage keep their quantities and prices.")
        if not confirm("Save new name?"):
            print("Rename cancelled.")
            return True
        database.rename_material(material.id, name)
        print(f"Material renamed: {material.name} -> {name}.")
        return True


def confirm_material_merge(database, source, matches):
    """Offer a merge after a name conflict; do not write without explicit consent."""
    print(f'\nA material named "{matches[0].name.strip()}" already exists with the same unit.')
    if len(matches) == 1:
        target = matches[0]
    else:
        print("Choose which existing material to keep:")
        for number, material in enumerate(matches, start=1):
            print(f"  {number}. {material_label(database, material, show_details=True)}")
        selected = choose_number("Enter a material number (B back to rename): ", len(matches))
        if selected is CANCELLED:
            return False
        target = matches[selected - 1]

    source_quantity, _, _ = database.get_material_stock_summary(source.id)
    target_quantity, _, _ = database.get_material_stock_summary(target.id)
    unit = source.unit
    print(f"  {source.name}: {source_quantity:g} {unit} in stock")
    print(f"  {target.name}: {target_quantity:g} {unit} in stock")
    print(f"  Combined stock: {source_quantity + target_quantity:g} {unit}")
    print("Stock entries and project usage stay recorded. Project cost estimates may change.")
    print("This merge cannot be undone in the app.")
    if not confirm(f'Merge into "{target.name}"?'):
        print("Merge cancelled. No changes were saved.")
        return False

    database.merge_materials(source.id, target.id)
    print(f"Materials merged into {target.name}.")
    return True


def choose_project(database, for_usage=False, allow_new=False):
    projects = database.get_projects()
    print("\nProjects")
    if for_usage or allow_new:
        print("  0. New project")
    for number, (_, name) in enumerate(projects, start=1):
        print(f"  {number}. {name}")
    if for_usage:
        print()
        if projects:
            print("  Number: link to that project")
        print("  Enter: record without a project")
        print("  B: cancel usage")
    else:
        print("  B. Back")
    selection = choose_number(
        "Choose: ", len(projects),
        allow_empty=for_usage, allow_zero=for_usage or allow_new
    )
    if selection is CANCELLED or selection is None:
        return selection, None
    if selection == 0:
        while True:
            prompt = ("Project name (B to cancel usage): " if for_usage
                      else "Project name (B back to projects): ")
            name = ask(prompt).strip()
            if name.casefold() == "b":
                return (CANCELLED if for_usage else BACK_TO_PROJECTS), None
            if not name:
                show_error("Project name cannot be empty.")
                continue
            for project_id, existing_name in projects:
                if existing_name.strip().casefold() == name.casefold():
                    if confirm(f'Project "{existing_name}" already exists. Open it?'):
                        return project_id, existing_name
                    break
            else:
                return None, name
    return projects[selection - 1]


def read_usage(database, back_to):
    material, _ = choose_material(database, allow_new=False, back_to=back_to)
    if material is None:
        return None
    remaining, unit_price, _ = database.get_material_stock_summary(material.id)
    print(f"\nUse material: {material.name} | In stock: {remaining:g} {material.unit}")
    quantity = read_number(f"Quantity used ({material.unit}, B to cancel): ", 0)
    if quantity is CANCELLED:
        print("Usage cancelled.")
        return
    return material, quantity, unit_price, remaining


def use_stock(database):
    usage = read_usage(database, "the main menu")
    if usage is None:
        return
    project_id, project_name = choose_project(database, for_usage=True)
    if project_id is CANCELLED:
        print("Usage cancelled.")
        return
    if project_name is None:
        print("No project will be charged.")
    else:
        print(f"Project: {project_name}")
    save_usage(database, usage, project_id, project_name)


def save_usage(database, usage, project_id, project_name):
    material, quantity, unit_price, remaining = usage
    if project_name is not None:
        cost = None if unit_price is None else quantity * unit_price
        print(f"Cost for this entry: {price_text(cost)}")
    question = "Record usage?"
    if quantity > remaining and not math.isclose(quantity, remaining, rel_tol=1e-12):
        print(f"Warning: stock after this entry will be {remaining - quantity:g} {material.unit}.")
        question = "Record usage anyway?"
    if not confirm(question):
        print("Usage cancelled.")
        return
    database.record_stock_out(
        material.id, quantity, project_id=project_id,
        project_name=project_name if project_id is None else None
    )
    print(f"Recorded {quantity:g} {material.unit} used: {material.name}.")


def manage_projects(database):
    while True:
        project_id, name = choose_project(database, allow_new=True)
        if project_id is BACK_TO_PROJECTS:
            continue
        if project_id is CANCELLED:
            return
        if project_id is None:
            project_id = database.add_project(name)
            print(f"Project created: {name}")
        while True:
            print(f"\nProject: {name}")
            show_project_cost(database, project_id)
            print("\n  1. Add material usage")
            print("  2. Correct material usage")
            print("  B. Back to projects")
            print("  M. Main menu")
            choice = choose_number("Choose: ", 2, allow_main=True)
            if choice is MAIN_MENU:
                return
            if choice is CANCELLED:
                break
            if choice == 2:
                correct_usage(database, project_id)
            else:
                usage = read_usage(database, "the project menu")
                if usage is not None:
                    save_usage(database, usage, project_id, name)


def correct_usage(database, project_id):
    entries = database.get_project_usage(project_id)
    if not entries:
        print("\nNo material usage to correct in this project.")
        return

    print("\nRecorded usage")
    for number, (_, _, name, unit, quantity, date) in enumerate(entries, start=1):
        print(f"  {number}. {name} | {quantity:g} {unit} | {date}")
    print("  B. Back to project")
    selected = choose_number("Enter a usage number (B back to project): ", len(entries))
    if selected is CANCELLED:
        return

    entry_id, material_id, name, unit, old_quantity, _ = entries[selected - 1]
    print(f"\n{name}: {old_quantity:g} {unit} recorded")
    print("  1. Change quantity")
    print("  2. Undo this usage entry")
    print("  B. Back to project")
    action = choose_number("Enter a menu number (B back to project): ", 2)
    if action is CANCELLED:
        return
    if action == 2:
        if confirm(f"Undo this entry and return {old_quantity:g} {unit} to stock?"):
            database.undo_project_usage(project_id, entry_id)
            print("\nUsage undone.")
        else:
            print("\nCorrection cancelled.")
        return

    quantity = read_number(f"New quantity used ({unit}, B back to project): ", 0)
    if quantity is CANCELLED:
        return
    if quantity == old_quantity:
        print("\nNo changes to save.")
        return
    remaining, _, _ = database.get_material_stock_summary(material_id)
    new_remaining = remaining + old_quantity - quantity
    print(f"\nUsage: {old_quantity:g} -> {quantity:g} {unit}")
    question = "Save correction?"
    if new_remaining < 0:
        print(f"Warning: stock after this correction will be {new_remaining:g} {unit}.")
        question = "Save correction anyway?"
    if confirm(question):
        database.correct_project_usage(project_id, entry_id, quantity)
        print("\nUsage corrected.")
    else:
        print("\nCorrection cancelled.")


def show_project_cost(database, project_id):
    lines, _, unknown_count = database.get_project_cost(project_id)
    if not lines:
        print("No material usage recorded yet.")
        return
    subtotal = 0
    for name, unit, quantity, unit_price in lines:
        cost = None if unit_price is None else round(quantity * unit_price, 2)
        if cost is not None:
            subtotal += cost
        print(f"{name}: {quantity:g} {unit} | Cost: {price_text(cost)}")
    if unknown_count:
        if unknown_count < len(lines):
            print(f"Known subtotal: {subtotal:.2f}")
        print(f"Total cost unknown: {unknown_count} usage line(s) have no known price.")
    else:
        print(f"Estimated material cost: {subtotal:.2f}")


def stock_amount(unit, quantity, average_price):
    price = "Unknown" if average_price is None else f"{average_price:.2f} per {unit}"
    return f"{quantity:g} {unit} | price: {price}"


def stock_line(row):
    name, unit, quantity, average_price = row
    return f"{name}: {stock_amount(unit, quantity, average_price)}"


def print_stock_table(rows):
    """Align the overview columns without changing the CSV or stored units."""
    columns = [("Material", "In stock", "Unit price")]
    columns.extend(
        (name, f"{quantity:g} {unit}", "Unknown" if price is None else f"{price:.2f} / {unit}")
        for name, unit, quantity, price in rows
    )
    name_width = max(len(row[0]) for row in columns)
    stock_width = max(len(row[1]) for row in columns)
    for name, stock, price in columns:
        print(f"{name:<{name_width}}   {stock:>{stock_width}}   {price}")


def show_stock_report(database):
    """Show grouped stock first, with optional search and a full breakdown."""
    rows = database.get_stock_report()
    search = ""
    while True:
        matches = [row for row in rows if search.casefold() in row[0].casefold()]
        print("\nStock report")
        print()
        if search:
            print(f"Filter: {search}")
            print()
        if not rows:
            print("No materials to show yet.")
            while ask("\nPress B to return to the main menu: ").strip().casefold() != "b":
                show_error("Enter B to return to the main menu.")
            return
        if matches:
            print_stock_table(matches)
        else:
            print("No materials match this search.")

        print()
        print("  D: detailed report for the materials shown")
        print("  S: search by material name")
        print("  B: back to the main menu")
        while True:
            choice = ask("Choose: ").strip().casefold()
            if choice == "b":
                return
            if choice == "d":
                while True:
                    detail_choice = show_detailed_stock_report(database, matches, search)
                    if detail_choice == "m":
                        return
                    if detail_choice == "b":
                        break
                    query = read_stock_search("the detailed report")
                    if query is not None:
                        search = query
                        break
                break
            if choice == "s":
                query = read_stock_search("the stock report")
                if query is not None:
                    search = query
                break
            show_error("Enter D for details, S to search, or B to go back.")


def read_stock_search(back_to):
    print("\nType a material name or part of it.")
    print("  Enter: show all materials")
    print(f"  B: back to {back_to} without changing the filter")
    query = ask("Search: ").strip()
    return None if query.casefold() == "b" else query


def show_detailed_stock_report(database, rows, search):
    print("\nDetailed stock report")
    if search:
        print(f"Filter: {search}")
    if not rows:
        print("No materials match this search.")
    for row in rows:
        name, unit, _, _ = row
        print(f"\nTotal: {stock_line(row)}")
        for material in database.get_material_records(name, unit):
            quantity, price, _ = database.get_material_stock_summary(material.id)
            description = f" | Description: {material.description}" if material.description else ""
            print(f"  {stock_amount(unit, quantity, price)}{description}")
    print("\n  S: search by material name")
    print("  B: back to the stock report")
    print("  M: main menu")
    while True:
        choice = ask("Choose: ").strip().casefold()
        if choice in ("s", "b", "m"):
            return choice
        show_error("Enter S to search, B to go back, or M for the main menu.")


def export_report(database):
    default_name = "stock_report.csv"
    while True:
        print("\nExport stock summary (CSV)")
        print("Includes all materials, regardless of any search filter.")
        print("Type a CSV file name to save here, or a full path to save elsewhere.")
        if default_name:
            print(f"  Enter: save as {default_name} in this folder")
        else:
            print("  Choose a different file name or path.")
        print("  B: back to the main menu")
        answer = ask("Save as: ").strip()
        if answer.casefold() == "b":
            print("\nExport cancelled.")
            return
        name = answer.strip('"') if answer else default_name
        if not name:
            show_error("Enter a file name or path, or B to cancel.")
            continue
        try:
            filename = Path(name).expanduser().absolute()
            if filename.is_dir():
                show_error("Enter a file name, not just a folder.")
                continue
            if filename.exists():
                print(f"\nReport already exists: {filename}")
                if not confirm("Overwrite it?"):
                    default_name = ""
                    continue
            export_stock_report(database.get_stock_report(), filename)
        except (OSError, RuntimeError, ValueError) as error:
            show_error(f"Could not save the report: {error}")
            continue
        print(f"\nReport saved to: {filename}")
        return


def run(database):
    """Run the menu and handle the quit key from any input prompt."""
    try:
        run_menu(database)
    except QuitRequested:
        print("\nShelf Control closed.")


def run_menu(database):
    while True:
        print("\nShelf Control")
        print("\nStock")
        print("  1. Show stock report")
        print("  2. Add stock")
        print("  3. Record material usage")
        print("  4. Export stock summary (CSV)")
        print("  5. Correct stock or material")
        print("\nProjects")
        print("  6. Manage projects")
        print("\nExit")
        print("  Q: quit from any screen")
        print()

        choice = ask("Choose: ").strip().casefold()

        if choice == "1":
            show_stock_report(database)

        elif choice == "2":
            try:
                material, _ = choose_material(database)
                if material is None:
                    continue

                print(f"\nAdd stock: {material.name}")
                print("  B: cancel stock entry")

                while True:
                    quantity_input = ask(
                        f"Quantity to add ({material.unit}): "
                    ).strip()
                    if quantity_input.casefold() == "b":
                        break

                    try:
                        quantity = float(quantity_input)
                    except ValueError:
                        show_error("Enter a number.")
                        continue

                    if math.isfinite(quantity) and quantity > 0:
                        break

                    show_error("Enter a finite quantity greater than zero.")

                if quantity_input.casefold() == "b":
                    print("Stock entry cancelled.")
                    continue

                while True:
                    price_input = ask(
                        "Total price (Enter to skip, B to cancel): "
                    ).strip()
                    if price_input.casefold() == "b":
                        break
                    if not price_input:
                        total_price = None
                        break

                    try:
                        total_price = float(price_input)
                    except ValueError:
                        show_error("Enter a number or press Enter to skip.")
                        continue

                    if math.isfinite(total_price) and total_price >= 0:
                        break

                    show_error("Enter a finite price of zero or more, or press Enter to skip.")

                if price_input.casefold() == "b":
                    print("Stock entry cancelled.")
                    continue

                if isinstance(material, MaterialDraft):
                    database.add_material_with_stock(
                        material.name, material.unit, material.description, quantity, total_price
                    )
                else:
                    database.add_stock_entry(material.id, quantity, total_price)
                print(f"Added {quantity:g} {material.unit} of {material.name}.")

            except ValueError:
                show_error("Please enter valid numbers. Use a dot for decimals.")
            except MaterialNotFoundError as error:
                show_error(error)
            except sqlite3.IntegrityError:
                print(
                    "Quantity must be greater than zero "
                    "and price cannot be negative."
                )

        elif choice == "4":
            export_report(database)

        elif choice in ("3", "5", "6"):
            actions = {
                "3": use_stock,
                "5": correct_stock,
                "6": manage_projects,
            }
            try:
                actions[choice](database)
            except (ValueError, sqlite3.Error) as error:
                show_error(f"Could not complete the action: {error}")

        else:
            show_error("Unknown option.")