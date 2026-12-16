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
            return json.load(file)
    except FileNotFoundError:
        print("Create settings.json from settings.example.json first.")
        sys.exit(1)
    except json.JSONDecodeError:
        print("settings.json contains invalid JSON.")
        sys.exit(1)


def main():
    """Open the database, run the menu and close the connection."""
    settings = load_settings()
    connection = sqlite3.connect(HERE / settings["database"])

    try:
        database = Database(connection)
        run(database)
    except KeyboardInterrupt:
        print("\nShelf Control closed.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()