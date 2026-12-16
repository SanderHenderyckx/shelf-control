# -*- coding: utf-8 -*-

"""Start Shelf Control."""

import json
import sqlite3
import sys
from pathlib import Path

from shelf_control.cli import run
from shelf_control.database import Database


HERE = Path(__file__).parent
SETTINGS = HERE / "settings.json"


def load_settings():
    """Read settings or explain how to create the file."""
    try:
        with open(SETTINGS, encoding="utf-8") as file:
            settings = json.load(file)
    except FileNotFoundError:
        print("Create settings.json from settings.example.json first.")
        sys.exit(1)
    except (json.JSONDecodeError, UnicodeError):
        print("settings.json contains invalid JSON text.")
        sys.exit(1)
    except OSError:
        print("Cannot read settings.json. Check that the file is accessible.")
        sys.exit(1)

    filename = settings.get("database") if isinstance(settings, dict) else None
    if not isinstance(filename, str) or not filename.strip():
        print('Set "database" in settings.json to a database file name or path.')
        sys.exit(1)
    return settings


def main():
    """Open the database, run the menu and close the connection."""
    settings = load_settings()
    path = HERE / settings["database"]
    try:
        connection = sqlite3.connect(path)
    except (sqlite3.Error, ValueError):
        print(f"Cannot open the database at {path}. Check the path and permissions.")
        sys.exit(1)

    try:
        try:
            database = Database(connection)
        except sqlite3.Error:
            print(f"Cannot read or initialise the database at {path}. Check that it is a writable SQLite file.")
            sys.exit(1)
        run(database)
    except KeyboardInterrupt:
        print("\nShelf Control closed.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()