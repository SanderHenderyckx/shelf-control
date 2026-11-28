# -*- coding: utf-8 -*-

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN (
            'planned', 'in_progress', 'completed', 'cancelled'
        )),
    consumables_percentage REAL NOT NULL DEFAULT 0
        CHECK (consumables_percentage >= 0),
    consumables_override REAL
        CHECK (consumables_override >= 0)
);

CREATE TABLE IF NOT EXISTS material (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    unit TEXT NOT NULL
        CHECK (unit IN ('piece', 'meter', 'm2')),
    description TEXT
);

CREATE TABLE IF NOT EXISTS stock_entry (
    id INTEGER PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES material(id),
    quantity REAL NOT NULL CHECK (quantity > 0),
    total_price REAL CHECK (total_price >= 0),
    price_is_estimated INTEGER NOT NULL DEFAULT 0
        CHECK (price_is_estimated IN (0, 1)),
    original_project_id INTEGER REFERENCES project(id),
    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    note TEXT
);

CREATE TABLE IF NOT EXISTS stock_movement (
    id INTEGER PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES material(id),
    project_id INTEGER REFERENCES project(id),
    quantity REAL NOT NULL CHECK (quantity > 0),
    movement_type TEXT NOT NULL
        CHECK (movement_type IN ('used', 'discarded')),
    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    note TEXT,
    CHECK (movement_type != 'used' OR project_id IS NOT NULL)
);

"""

class Database:
    def __init__(self, connection):
        self._connection = connection
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)

if __name__ == "__main__":
    connection = sqlite3.connect(":memory:")

    try:
        database = Database(connection)
        print("Database tables created successfully.")
    finally:
        connection.close()