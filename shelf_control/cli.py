# -*- coding: utf-8 -*-

"""Terminal menu for Shelf Control."""

import atexit
import math
import os
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from unicodedata import combining, normalize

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


def heading(title, blank=False):
    """Mark a screen title without adding new colors or separators."""
    print("\n" + accent(title, 1))
    if blank:
        print()


class QuitRequested(Exception):
    """The user entered the global quit key."""


def ask(prompt):
    answer = input(accent(prompt, 33))
    if answer.strip().casefold() == "q":
        raise QuitRequested
    return answer


def read_name(prompt):
    """Read text, allowing an exact navigation key when quoted."""
    answer = ask(prompt).strip()
    if answer.casefold() == "b":
        return None
    if len(answer) == 3 and answer[0] == answer[-1] == '"' and answer[1].casefold() in "bq":
        return answer[1]
    return answer


def search_key(text):
    """Match accented and unaccented spellings without renaming records."""
    return "".join(char for char in normalize("NFD", text.casefold()) if not combining(char))


def quantity_text(quantity):
    """Show fractional quantities with a decimal comma."""
    return f"{quantity:g}".replace(".", ",")


def amount_text(quantity, unit):
    unit_label = unit + "s" if unit in ("piece", "meter") and abs(quantity) != 1 else unit
    return f"{quantity_text(quantity)} {unit_label}"


def show_error(message):
    print(accent(str(message), 31))


@dataclass
class MaterialDraft:
    """A new material that has not been saved yet."""

    name: str
    unit: str
    description: str | None


def material_label(database, material, show_details=False, show_stock=False):
    label = f"{material.name} ({material.unit})"
    if show_details and material.description:
        label += f" | {material.description}"
    if show_details or show_stock:
        quantity, _, _ = database.get_material_stock_summary(material.id)
        label += f" | In stock: {amount_text(quantity, material.unit)}"
    return label


def choose_unit():
    units = ("piece", "meter", "m2")
    print("\n  1. Piece\n  2. Meter\n  3. Square meter (m2)\n  B. Back")
    choice = choose_number("Enter a unit number (B to cancel): ", len(units))
    return None if choice is CANCELLED else units[choice - 1]


def read_new_material(database, suggested_name="", back_to="search"):
    """Return a draft, an existing match, or None on cancellation."""
    heading("New material", blank=True)
    print(f"  B: cancel new material and return to {back_to}")
    prompt = "Material name (B to cancel): "
    if suggested_name:
        prompt = f"Material name (Enter for {suggested_name}, B to cancel): "
    while True:
        name_input = read_name(prompt)
        if name_input is None:
            return None
        name = name_input or suggested_name
        if any(character.isalpha() for character in name):
            break
        show_error("Enter a material name with at least one letter.")
        prompt = "Material name (B to cancel): "
        suggested_name = ""

    unit = choose_unit()
    if unit is None:
        return None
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

    description = read_name("Description (Enter to skip, B to cancel): ")
    if description is None:
        return None
    return MaterialDraft(name, unit, description or None)


def choose_material(database, allow_new=True, back_to="the main menu", initial_search=None,
                    title="Select material", show_stock=False):
    """Return the chosen material or draft and the last search term."""
    materials = database.get_materials()
    if not materials and not allow_new:
        heading(title, blank=True)
        print("No materials yet. Use Add stock from the main menu.")
        return None, None
    while True:
        if initial_search is None:
            heading(title, blank=True)
            print("Type a material name or part of it.")
            print("  Enter: show all materials")
            print(f"  B: back to {back_to}")
            search = read_name("Search: ")
            if search is None:
                return None, None
        else:
            search = initial_search
            initial_search = None
            if search:
                heading(f"Material results for: {search}")

        matches = [
            material
            for material in materials
            if search_key(search) in search_key(material.name)
        ]

        print()
        if not matches:
            print("No materials found.")
            if not allow_new:
                print(f"Type another name, or use B to return to {back_to}.")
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
            label = material_label(database, material, show_details=counts[key] > 1,
                                   show_stock=show_stock)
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


def parse_number(text):
    """Read comma or dot decimals without allowing digit grouping."""
    if "_" in text:
        raise ValueError("Digit grouping is not supported.")
    return float(text.replace(",", "."))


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
            value = parse_number(answer)
        except ValueError:
            show_error("Enter a number with a comma or dot for decimals, without thousands separators.")
            continue
        if math.isfinite(value) and (value > minimum or (allow_equal and value == minimum)):
            return value
        limit = "zero or more" if allow_equal else "greater than zero"
        show_error(f"Enter a number {limit}. Values like inf and nan are not allowed.")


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
        answer = ask(f"{question} (y/n): ").strip().casefold()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        show_error("Enter y for yes or n for no.")


def price_text(price):
    return "Unknown" if price is None else f"\u20ac {price:.2f}".replace(".", ",")


def format_local_time(timestamp):
    """Display SQLite's UTC timestamp in the computer's local time zone."""
    moment = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
    utc_moment = moment.replace(tzinfo=timezone.utc)
    return utc_moment.astimezone().strftime("%d/%m/%Y %H:%M")


def correct_stock(database):
    search = None
    while True:
        material, search = choose_material(
            database, allow_new=False, initial_search=search, title="Correct stock or material"
        )
        if material is None:
            return

        heading(f"Correct stock: {material.name} ({material.unit})", blank=True)
        print("  1. Correct a stock entry")
        print("  2. Rename material")
        print("  3. Correct usage without a project")
        print("  4. Edit material description")
        print("  5. Change unit")
        print("  6. Delete material")
        print("  B. Back to material selection")
        action = choose_number("Enter a menu number (B back to materials): ", 6)
        if action is CANCELLED:
            continue
        if action == 1:
            if correct_purchase(database, material):
                return
        elif action == 2:
            if rename_material(database, material):
                return
        elif action == 3:
            correct_standalone_usage(database, material)
            return
        elif action == 4:
            heading(f"Description: {material.name}", blank=True)
            print(f"Current description: {material.description}" if material.description
                  else "No description yet.")
            description = read_name("New description (Enter to clear, B to cancel): ")
            if description is not None and (description or None) != material.description:
                if confirm("Save description?"):
                    database.set_material_description(material.id, description or None)
                    print("Description updated.")
            return
        elif action == 5:
            if database.material_has_bookings(material.id):
                print("The unit cannot be changed after a booking.")
            else:
                heading(f"Change unit: {material.name}")
                unit = choose_unit()
                if unit is not None and unit != material.unit and confirm(f"Change {material.unit} to {unit}?"):
                    database.change_material_unit(material.id, unit)
                    print("Unit updated.")
            return
        elif action == 6:
            if database.material_has_bookings(material.id):
                print("This material cannot be deleted while it has bookings.")
            elif confirm(f'Delete empty material "{material.name}"?'):
                database.delete_material(material.id)
                print("Material deleted.")
            return


def correct_purchase(database, material):
    history = database.get_purchase_history(material.id)
    if not history:
        print("\nNo stock entries to correct for this material.")
        return False

    heading(f"Stock entries: {material.name}", blank=True)
    for number, (_, date, quantity, total_price) in enumerate(history, start=1):
        print(f"  {number}. {format_local_time(date)} | {amount_text(quantity, material.unit)}"
              f" | Total price: {price_text(total_price)}")
    print("  B. Back to material selection")
    selected = choose_number("Enter a stock entry number (B back to materials): ", len(history))
    if selected is CANCELLED:
        return False

    entry_id, date, old_quantity, old_price = history[selected - 1]
    heading(f"Stock entry: {material.name}", blank=True)
    print("  1. Change quantity or price")
    print("  2. Undo this purchase")
    print("  B. Back to material selection")
    action = choose_number("Choose: ", 2)
    if action is CANCELLED:
        return False
    remaining, _, _ = database.get_material_stock_summary(material.id)
    if action == 2:
        print(f"Stock: {amount_text(remaining, material.unit)} -> "
              f"{amount_text(remaining - old_quantity, material.unit)}")
        print("Project estimates may change when this purchase is removed.")
        if confirm("Undo this purchase?"):
            database.undo_purchase(entry_id)
            print("Purchase undone.")
        else:
            print("Correction cancelled.")
        return True

    quantity = read_number(
        f"Quantity ({material.unit}, Enter to keep {quantity_text(old_quantity)}, B to cancel): ",
        0, default=old_quantity
    )
    if quantity is CANCELLED:
        return True
    total_price = read_number(
        f"Total price (Enter to keep {price_text(old_price)}, U for unknown, B to cancel): ",
        0, allow_equal=True, default=old_price, allow_unknown=True
    )
    if total_price is CANCELLED:
        return True
    if quantity == old_quantity and total_price == old_price:
        print("No changes to save.")
        return True

    corrected_remaining = remaining - old_quantity + quantity
    print(f"{format_local_time(date)}: {quantity_text(old_quantity)} -> {quantity_text(quantity)} {material.unit}; "
          f"total {price_text(old_price)} -> {price_text(total_price)}")
    if corrected_remaining < 0:
        print(f"Warning: remaining stock will be {amount_text(corrected_remaining, material.unit)}.")
    if not confirm("Save correction?"):
        print("Correction cancelled.")
        return True
    database.correct_purchase(entry_id, quantity, total_price)
    print("Stock entry corrected. Project estimates use the updated price.")
    return True


def correct_standalone_usage(database, material):
    heading(f"Usage without a project: {material.name}", blank=True)
    entries = database.get_standalone_usage(material.id)
    if not entries:
        print("No standalone usage to correct for this material.")
        return
    for number, (_, date, quantity) in enumerate(entries, start=1):
        print(f"  {number}. {format_local_time(date)} | {amount_text(quantity, material.unit)}")
    print("  B. Back")
    selected = choose_number("Choose a usage entry: ", len(entries))
    if selected is CANCELLED:
        return
    entry_id, _, old_quantity = entries[selected - 1]
    correct_movement(
        database, material.id, material.name, material.unit, old_quantity,
        lambda new_quantity: database.correct_standalone_usage(material.id, entry_id, new_quantity),
        lambda: database.undo_standalone_usage(material.id, entry_id)
    )


def rename_material(database, material):
    """Rename one material without touching its purchases or usage."""
    while True:
        name = read_name("New material name (B back to materials): ")
        if name is None:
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
    print(f"  {source.name}: {quantity_text(source_quantity)} {unit} in stock")
    print(f"  {target.name}: {quantity_text(target_quantity)} {unit} in stock")
    print(f"  Combined stock: {quantity_text(source_quantity + target_quantity)} {unit}")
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
    heading("Projects")
    if not projects:
        print("No projects yet.")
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
            name = read_name(prompt)
            if name is None:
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


def read_usage(database, back_to, project_name=None):
    title = f"Record usage: {project_name}" if project_name else "Record material usage"
    material, _ = choose_material(
        database, allow_new=False, back_to=back_to, title=title, show_stock=True
    )
    if material is None:
        return None
    remaining, unit_price, _ = database.get_material_stock_summary(material.id)
    heading(f"Use material: {material.name}", blank=True)
    print(f"In stock: {amount_text(remaining, material.unit)}")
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
    save_usage(database, usage, project_id, project_name)


def save_usage(database, usage, project_id, project_name):
    material, quantity, unit_price, remaining = usage
    after = remaining - quantity
    if math.isclose(quantity, remaining, rel_tol=1e-12):
        after = 0
    cost = None if unit_price is None else quantity * unit_price
    heading("Confirm material usage", blank=True)
    print(f"Material: {material.name}")
    print(f"Quantity used: {amount_text(quantity, material.unit)}")
    print(f"Project: {project_name}" if project_name else "No project")
    print(f"Stock: {amount_text(remaining, material.unit)} -> {amount_text(after, material.unit)}")
    print(f"Estimated cost: {price_text(cost)}")
    if after < 0:
        print("Warning: this entry will leave negative stock.")
    print()
    if not confirm("Save usage?"):
        print("Usage cancelled.")
        return
    database.record_stock_out(
        material.id, quantity, project_id=project_id,
        project_name=project_name if project_id is None else None
    )
    print(f"Recorded {amount_text(quantity, material.unit)} used: {material.name}.")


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
            heading(f"Project: {name}", blank=True)
            description = database.get_project_description(project_id)
            if description:
                print(f"Description: {description}")
            show_project_cost(database, project_id)
            print("\n  1. Add material usage")
            print("  2. Correct material usage")
            print("  3. Rename project")
            print("  4. Delete project")
            print("  5. Edit project description")
            print("  B. Back to projects")
            print("  M. Main menu")
            choice = choose_number("Choose: ", 5, allow_main=True)
            if choice is MAIN_MENU:
                return
            if choice is CANCELLED:
                break
            if choice == 2:
                correct_usage(database, project_id)
            elif choice == 3:
                heading(f"Rename project: {name}", blank=True)
                new_name = read_name("New project name (B to cancel): ")
                if new_name and new_name != name and confirm(f'Rename project to "{new_name}"?'):
                    try:
                        database.rename_project(project_id, new_name)
                    except ValueError as error:
                        show_error(error)
                    else:
                        name = new_name
                        print("Project renamed.")
            elif choice == 4:
                if database.project_has_bookings(project_id):
                    print("This project cannot be deleted while it has bookings.")
                elif confirm(f'Delete empty project "{name}"?'):
                    database.delete_project(project_id)
                    print("Project deleted.")
                    break
            elif choice == 5:
                heading(f"Description: {name}", blank=True)
                print(f"Current description: {description}" if description
                      else "No description yet.")
                new_description = read_name("New description (Enter to clear, B to cancel): ")
                if new_description is not None and (new_description or None) != description:
                    if confirm("Save description?"):
                        database.set_project_description(project_id, new_description or None)
                        print("Description updated.")
            else:
                usage = read_usage(database, "the project menu", project_name=name)
                if usage is not None:
                    save_usage(database, usage, project_id, name)


def correct_usage(database, project_id):
    entries = database.get_project_usage(project_id)
    if not entries:
        print("\nNo material usage to correct in this project.")
        return

    heading("Recorded usage")
    for number, (_, _, name, unit, quantity, date) in enumerate(entries, start=1):
        print(f"  {number}. {name} | {amount_text(quantity, unit)} | {format_local_time(date)}")
    print("  B. Back to project")
    selected = choose_number("Enter a usage number (B back to project): ", len(entries))
    if selected is CANCELLED:
        return

    entry_id, material_id, name, unit, old_quantity, _ = entries[selected - 1]
    correct_movement(
        database, material_id, name, unit, old_quantity,
        lambda new_quantity: database.correct_project_usage(project_id, entry_id, new_quantity),
        lambda: database.undo_project_usage(project_id, entry_id)
    )


def correct_movement(database, material_id, name, unit, old_quantity, update, undo):
    print(f"\n{name}: {amount_text(old_quantity, unit)} recorded\n")
    print("  1. Change quantity")
    print("  2. Undo this usage entry")
    print("  B. Back")
    action = choose_number("Choose: ", 2)
    if action is CANCELLED:
        return
    if action == 2:
        if confirm(f"Undo this entry and return {amount_text(old_quantity, unit)} to stock?"):
            undo()
            print("\nUsage undone.")
        else:
            print("\nCorrection cancelled.")
        return

    quantity = read_number(f"New quantity used ({unit}, B to go back): ", 0)
    if quantity is CANCELLED:
        return
    if quantity == old_quantity:
        print("\nNo changes to save.")
        return
    remaining, _, _ = database.get_material_stock_summary(material_id)
    new_remaining = remaining + old_quantity - quantity
    print(f"\nUsage: {quantity_text(old_quantity)} -> {amount_text(quantity, unit)}")
    question = "Save correction?"
    if new_remaining < 0:
        print(f"Warning: stock after this correction will be {amount_text(new_remaining, unit)}.")
        question = "Save correction anyway?"
    if confirm(question):
        update(quantity)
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
        print(f"{name}: {amount_text(quantity, unit)} | Cost: {price_text(cost)}")
    if unknown_count:
        if unknown_count < len(lines):
            print(f"Known subtotal: {price_text(subtotal)}")
        print(f"Total cost unknown: {unknown_count} usage line(s) have no known price.")
    else:
        print(f"Estimated material cost: {price_text(subtotal)}")


def stock_amount(unit, quantity, average_price):
    price = "Unknown" if average_price is None else f"{price_text(average_price)} per {unit}"
    return f"{amount_text(quantity, unit)} | price: {price}"


def stock_line(row):
    name, unit, quantity, average_price = row
    return f"{name}: {stock_amount(unit, quantity, average_price)}"


def print_stock_table(rows):
    """Align the overview columns without changing the CSV or stored units."""
    columns = [("Material", "In stock", "Unit price")]
    columns.extend(
        (name, f"{amount_text(quantity, unit)}", "Unknown" if price is None else f"{price_text(price)} / {unit}")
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
        matches = [row for row in rows if search_key(search) in search_key(row[0])]
        heading("Stock report", blank=True)
        if search:
            print(f"Filter: {search}")
            print()
        if not rows:
            print("No materials yet. Use Add stock from the main menu.")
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
    return read_name("Search: ")


def show_detailed_stock_report(database, rows, search):
    heading("Detailed stock report")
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
    rows = database.get_stock_report()
    default_name = "stock_report.csv"
    heading("Export stock summary (CSV)")
    if not rows:
        print("No materials to export yet. Add stock first.")
        return
    while True:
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
            if filename.is_dir() or name.endswith(("/", "\\")):
                show_error("Enter a file name, not just a folder.")
                continue
            if not filename.suffix:
                filename = filename.with_name(filename.name + ".csv")
            elif filename.suffix.casefold() != ".csv":
                show_error("Use a .csv file name.")
                continue
            if filename.is_dir():
                show_error("Enter a file name, not just a folder.")
                continue
            if filename.exists():
                print(f"\nReport already exists: {filename}")
                if not confirm("Overwrite it?"):
                    default_name = ""
                    continue
            export_stock_report(rows, filename)
        except PermissionError:
            show_error(f"Cannot write {name}. Close it in Excel or choose another path.")
            continue
        except FileNotFoundError:
            show_error(f"The folder for {name} does not exist. Choose an existing folder.")
            continue
        except (OSError, RuntimeError, ValueError):
            show_error(f"Could not save {name}. Check the file name or choose another path.")
            continue
        print(f"\nReport saved to: {filename}")
        return


def run(database):
    """Run the menu and handle the quit key from any input prompt."""
    try:
        run_menu(database)
    except (QuitRequested, EOFError):
        print("\nShelf Control closed.")


def run_menu(database):
    while True:
        heading("Shelf Control")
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
                add_stock(database)
            except MaterialNotFoundError:
                show_error("That material no longer exists. Search again.")
            except sqlite3.IntegrityError:
                show_error("Could not save the stock entry. Check the quantity and price.")
            except sqlite3.OperationalError:
                show_error("The database could not save the stock entry. Check that it is writable.")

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
            except (ValueError, MaterialNotFoundError) as error:
                show_error(error)
            except sqlite3.IntegrityError:
                show_error("This change conflicts with existing bookings. Nothing was saved.")
            except sqlite3.OperationalError:
                show_error("The database could not save the change. Check that it is writable.")

        else:
            show_error("Unknown option.")

def add_stock(database):
    """Save each purchase independently and offer to book the next one."""
    while True:
        if database.get_materials():
            material, _ = choose_material(database, title="Add stock")
        else:
            heading("Add stock", blank=True)
            print("No materials yet. Add your first material.")
            material = read_new_material(database, back_to="the main menu")
        if material is None:
            return

        heading(f"Add stock: {material.name}", blank=True)
        print("  B: cancel stock entry")
        quantity = read_number(f"Quantity to add ({material.unit}): ", 0)
        if quantity is CANCELLED:
            print("Stock entry cancelled.")
            return
        price = read_number("Total price (Enter to skip, B to cancel): ", 0,
                            allow_equal=True, default=None)
        if price is CANCELLED:
            print("Stock entry cancelled.")
            return

        if isinstance(material, MaterialDraft):
            database.add_material_with_stock(
                material.name, material.unit, material.description, quantity, price
            )
        else:
            database.add_stock_entry(material.id, quantity, price)
        print(f"\nAdded {amount_text(quantity, material.unit)} of {material.name}.")
        print("\n  1. Add more stock\n  M. Main menu")
        while True:
            choice = ask("Choose: ").strip().casefold()
            if choice == "m":
                return
            if choice == "1":
                break
            show_error("Enter 1 to add more stock or M for the main menu.")
