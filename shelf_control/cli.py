# -*- coding: utf-8 -*-

"""Terminal menu for Shelf Control."""

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from shelf_control.models import MaterialNotFoundError
from shelf_control.reports import export_stock_report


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
    prompt = "Material name (Q to cancel): "
    if suggested_name:
        prompt = f"Material name (Enter for {suggested_name}, Q to cancel): "
    name_input = input(prompt).strip()
    if name_input.casefold() == "q":
        return None
    name = name_input or suggested_name
    if not name:
        print("Material name cannot be empty.")
        return None

    units = {"1": "piece", "2": "meter", "3": "m2"}
    print("1. Piece")
    print("2. Meter")
    print("3. Square meter (m2)")
    print("Q. Back")

    while True:
        unit_choice = input("Choose a unit (Q to cancel): ").strip().casefold()
        if unit_choice == "q":
            return None
        if unit_choice in units:
            break
        print("Please choose 1, 2, 3 or Q to go back.")

    unit = units[unit_choice]
    existing = [
        material for material in database.get_materials()
        if material.name.strip().casefold() == name.casefold() and material.unit == unit
    ]
    if existing:
        print("A material with this name and unit already exists.")
        for number, material in enumerate(existing, start=1):
            print(f"{number}. {material_label(database, material, show_details=True)}")
        print("Q. Back to search")
        while True:
            answer = input("Choose an existing material: ").strip().casefold()
            if answer == "q":
                return None
            try:
                selection = int(answer)
            except ValueError:
                selection = 0
            if 1 <= selection <= len(existing):
                return existing[selection - 1]
            print("Choose an option from the list.")

    description = input("Description (Enter to skip, Q to cancel): ").strip()
    if description.casefold() == "q":
        return None
    return MaterialDraft(name, unit, description or None)


def choose_material(database, allow_new=True):
    """Return an existing material, an unsaved draft, or None."""
    while True:
        print("\nType a material name or part of it.")
        print("  Enter: show all materials")
        print("  Q: back to the main menu")
        search = input("Search: ").strip()
        if search.casefold() == "q":
            return None

        matches = [
            material
            for material in database.get_materials()
            if search.casefold() in material.name.casefold()
        ]

        if not matches:
            print("No materials found.")
        if allow_new:
            print("0. Add new material")
        elif not matches:
            continue
        counts = {}
        for material in matches:
            key = (material.name.strip().casefold(), material.unit)
            counts[key] = counts.get(key, 0) + 1
        for number, material in enumerate(matches, start=1):
            key = (material.name.strip().casefold(), material.unit)
            label = material_label(database, material, show_details=counts[key] > 1)
            print(f"{number}. {label}")
        print("Q. Back to search")

        while True:
            answer = input("Choose a material: ").strip().casefold()
            if answer == "q":
                break
            if answer == "0" and allow_new:
                suggested_name = "" if matches else search
                material = read_new_material(database, suggested_name)
                if material is None:
                    break
                return material
            try:
                selection = int(answer)
            except ValueError:
                print("Choose an option from the list.")
                continue
            if 1 <= selection <= len(matches):
                return matches[selection - 1]
            print("Choose an option from the list.")



CANCELLED = object()


def read_number(prompt, minimum, allow_equal=False, default=CANCELLED, allow_unknown=False):
    """Retry a numeric input without asking for the other fields again."""
    while True:
        answer = input(prompt).strip()
        if answer.casefold() == "q":
            return CANCELLED
        if not answer and default is not CANCELLED:
            return default
        if allow_unknown and answer.casefold() == "u":
            return None
        try:
            value = float(answer)
        except ValueError:
            print("Enter a number. Use a dot for decimals.")
            continue
        if math.isfinite(value) and (value > minimum or (allow_equal and value == minimum)):
            return value
        limit = "zero or more" if allow_equal else "greater than zero"
        print(f"Enter a finite number {limit}.")


def choose_number(prompt, count, allow_empty=False, allow_zero=False):
    """Read a list choice; Q cancels and optional Enter means no selection."""
    while True:
        answer = input(prompt).strip().casefold()
        if answer == "q":
            return CANCELLED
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
        print("Choose an option from the list.")


def price_text(price):
    return "Unknown" if price is None else f"{price:.2f}"


def correct_stock(database):
    material = choose_material(database, allow_new=False)
    if material is None:
        return
    history = database.get_purchase_history(material.id)
    if not history:
        print("No purchases to correct for this material.")
        return

    print(f"\nPurchases: {material.name}")
    for number, (_, date, quantity, total_price) in enumerate(history, start=1):
        print(f"{number}. {date} | {quantity:g} {material.unit} | Total: {price_text(total_price)}")
    selected = choose_number("Choose a purchase (Q to cancel): ", len(history))
    if selected is CANCELLED:
        return
    entry_id, date, old_quantity, old_price = history[selected - 1]
    quantity = read_number(
        f"Quantity ({material.unit}, Enter to keep {old_quantity:g}, Q to cancel): ",
        0, default=old_quantity
    )
    if quantity is CANCELLED:
        return
    total_price = read_number(
        f"Total price (Enter to keep {price_text(old_price)}, U for unknown, Q to cancel): ",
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
    if input("Save correction? (y/N): ").strip().casefold() not in ("y", "yes"):
        print("Correction cancelled.")
        return
    database.correct_purchase(entry_id, quantity, total_price)
    print("Purchase corrected. Project estimates use the updated price.")


def choose_project(database, for_usage=False):
    projects = database.get_projects()
    if not projects and not for_usage:
        print("No projects yet. You can create one when recording material usage.")
        return CANCELLED, None
    print("\nProjects")
    if for_usage:
        print("0. New project")
        print("Enter: record usage without a project")
    for number, (_, name) in enumerate(projects, start=1):
        print(f"{number}. {name}")
    selection = choose_number(
        "Choose a project (Q to cancel): ", len(projects),
        allow_empty=for_usage, allow_zero=for_usage
    )
    if selection is CANCELLED or selection is None:
        return selection, None
    if selection == 0:
        while True:
            name = input("Project name (Q to cancel): ").strip()
            if name.casefold() == "q":
                return CANCELLED, None
            if name:
                break
            print("Project name cannot be empty.")
        for project_id, existing_name in projects:
            if existing_name.strip().casefold() == name.casefold():
                print(f"Using existing project: {existing_name}")
                return project_id, existing_name
        return None, name
    return projects[selection - 1]


def use_stock(database):
    material = choose_material(database, allow_new=False)
    if material is None:
        return
    remaining, unit_price, _ = database.get_material_stock_summary(material.id)
    print(f"\nUse material: {material.name} | In stock: {remaining:g} {material.unit}")
    quantity = read_number(f"Quantity used ({material.unit}, Q to cancel): ", 0)
    if quantity is CANCELLED:
        print("Usage cancelled.")
        return
    if quantity > remaining and not math.isclose(quantity, remaining, rel_tol=1e-12):
        print("This will leave negative stock. You can register a missing purchase later.")
        if input("Continue? (y/N): ").strip().casefold() not in ("y", "yes"):
            print("Usage cancelled.")
            return

    project_id, project_name = choose_project(database, for_usage=True)
    if project_id is CANCELLED:
        print("Usage cancelled.")
        return
    if project_name is None:
        print("No project will be charged.")
    else:
        cost = None if unit_price is None else quantity * unit_price
        print(f"Project: {project_name} | Estimated cost: {price_text(cost)}")
    if input("Record usage? (y/N): ").strip().casefold() not in ("y", "yes"):
        print("Usage cancelled.")
        return
    database.record_stock_out(
        material.id, quantity, project_id=project_id,
        project_name=project_name if project_id is None else None
    )
    print(f"Recorded {quantity:g} {material.unit} used: {material.name}.")


def show_project_cost(database):
    project_id, name = choose_project(database)
    if project_id is CANCELLED:
        return
    lines, subtotal, unknown_count = database.get_project_cost(project_id)
    if not lines:
        print(f"No material usage recorded for {name}.")
        return
    print(f"\nMaterial cost estimate: {name}")
    for name, unit, quantity, unit_price in lines:
        cost = None if unit_price is None else quantity * unit_price
        print(f"{name}: {quantity:g} {unit} | Cost: {price_text(cost)}")
    if unknown_count:
        if unknown_count < len(lines):
            print(f"Known subtotal: {subtotal:.2f}")
        print(f"Total cost unknown: {unknown_count} usage line(s) have no known price.")
    else:
        print(f"Estimated material cost: {subtotal:.2f}")


def run(database):
    """Run the menu until the user quits."""
    while True:
        print("\nShelf Control")
        print("1. Find material")
        print("2. Add stock")
        print("3. Show stock report")
        print("4. Export stock report")
        print("5. Correct a purchase")
        print("6. Record material usage")
        print("7. Show project material cost")
        print("Q. Quit")

        choice = input("Choose an option: ").strip().casefold()

        if choice == "q":
            break

        elif choice == "1":
            material = choose_material(database)
            if material is None:
                continue
            if isinstance(material, MaterialDraft):
                try:
                    database.add_material(material.name, material.unit, material.description)
                    print(f"Material added: {material.name} ({material.unit})")
                except sqlite3.IntegrityError:
                    print("Could not save the material.")
                continue

            quantity, average_price, _ = (
                database.get_material_stock_summary(material.id)
            )
            print(f"Material: {material.name}")
            print(f"Unit: {material.unit}")
            print(f"Description: {material.description or 'No description'}")
            print(f"quantity: {quantity:g} {material.unit}")
            if average_price is None:
                print("price: Unknown")
            else:
                print(f"price: {average_price:.2f} per {material.unit}")

        elif choice == "2":
            try:
                material = choose_material(database)
                if material is None:
                    continue

                print(f"\nAdd stock: {material.name}")
                print("  Q: cancel stock entry")

                while True:
                    quantity_input = input(
                        f"Quantity to add ({material.unit}): "
                    ).strip()
                    if quantity_input.casefold() == "q":
                        break

                    try:
                        quantity = float(quantity_input)
                    except ValueError:
                        print("Enter a number.")
                        continue

                    if math.isfinite(quantity) and quantity > 0:
                        break

                    print("Enter a finite quantity greater than zero.")

                if quantity_input.casefold() == "q":
                    print("Stock entry cancelled.")
                    continue

                while True:
                    price_input = input(
                        "Total price (Enter to skip, Q to cancel): "
                    ).strip()
                    if price_input.casefold() == "q":
                        break
                    if not price_input:
                        total_price = None
                        break

                    try:
                        total_price = float(price_input)
                    except ValueError:
                        print("Enter a number or press Enter to skip.")
                        continue

                    if math.isfinite(total_price) and total_price >= 0:
                        break

                    print("Enter a finite price of zero or more, or press Enter to skip.")

                if price_input.casefold() == "q":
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
                print("Please enter valid numbers. Use a dot for decimals.")
            except MaterialNotFoundError as error:
                print(error)
            except sqlite3.IntegrityError:
                print(
                    "Quantity must be greater than zero "
                    "and price cannot be negative."
                )

        elif choice == "3":
            rows = database.get_stock_report()
            if not any(row[2] for row in rows):
                print("No stock to show yet.")
                continue
            for name, unit, quantity, average_price in rows:
                price = "Unknown"
                if average_price is not None:
                    price = f"{average_price:.2f} per {unit}"
                print(f"{name}: {quantity:g} {unit} | price: {price}")

        elif choice == "4":
            filename = Path.cwd() / 'stock_report.csv'
            try:
                if filename.exists():
                    print(f"Report already exists: {filename}")
                    answer = input("Overwrite it? (y/N): ").strip().casefold()
                    if answer not in ("y", "yes"):
                        print("Export cancelled.")
                        continue
                export_stock_report(database.get_stock_report(), filename)
                print(f"Report saved to: {filename}")
            except OSError as error:
                print(f"Could not save the report: {error}")

        elif choice in ("5", "6", "7"):
            actions = {
                "5": correct_stock,
                "6": use_stock,
                "7": show_project_cost,
            }
            try:
                actions[choice](database)
            except (ValueError, sqlite3.Error) as error:
                print(f"Could not complete the action: {error}")

        else:
            print("Unknown option.")