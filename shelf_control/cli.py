# -*- coding: utf-8 -*-

"""Terminal menu for Shelf Control."""

import sqlite3
from shelf_control.models import MaterialNotFoundError


def run(database):
    """Run the menu until the user quits."""
    while True:
        print("\nShelf Control")
        print("1. Find material")
        print("2. Add material")
        print("0. Quit")

        choice = input("Choose an option: ")

        if choice == "0":
            break

        elif choice == "1":
            try:
                material_id = int(input("Material id: "))
                material = database.get_material(material_id)
                print(material)
            except ValueError:
                print("Please enter a whole number.")
            except MaterialNotFoundError as error:
                print(error)
        
        elif choice == "2":
            name = input("Material name: ").strip()
            unit = input("Unit (piece, meter, m2): ").strip()
            description = input("Description (optional): ").strip()
        
            if not name:
                print("Material name cannot be empty.")
                continue
        
            try:
                material = database.add_material(
                    name, unit, description or None
                )
                print(f"Material added: {material}")
            except sqlite3.IntegrityError:
                print("Use a valid unit: piece, meter or m2.")

        else:
            print("Unknown option.")