# -*- coding: utf-8 -*-
"""Database schema and data access for Shelf Control."""

from shelf_control.models import Material, MaterialNotFoundError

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
    """Store and retrieve Shelf Control data through SQLite."""

    def __init__(self, connection):
        """Set up the schema using the supplied connection."""
        self._connection = connection
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(SCHEMA)

    def add_material(self, name, unit, description=None):
        """Add a material and return it as a Material object."""
        with self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO material (name, unit, description)
                VALUES (?, ?, ?)
                """,
                (name, unit, description)
            )

        return Material(cursor.lastrowid, name, unit, description)

    def get_material(self, material_id):
        """Return a material by id or raise MaterialNotFoundError."""
        cursor = self._connection.execute(
            """
            SELECT id, name, unit, description
            FROM material
            WHERE id = ?
            """,
            (material_id,)
        )
        row = cursor.fetchone()

        if row is None:
            raise MaterialNotFoundError(
                f"Material {material_id} does not exist."
            )

        return Material(*row)

    def add_stock_entry(self, material_id, quantity, total_price=None):
        """Add stock for an existing material and return the entry id."""
        self.get_material(material_id)

        with self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO stock_entry (
                    material_id, quantity, total_price
                )
                VALUES (?, ?, ?)
                """,
                (material_id, quantity, total_price)
            )

        return cursor.lastrowid

    def get_stock_entries(self, material_id):
        """Return stock entries for an existing material."""
        self.get_material(material_id)

        cursor = self._connection.execute(
            """
            SELECT id, material_id, quantity, total_price
            FROM stock_entry
            WHERE material_id = ?
            ORDER BY id
            """,
            (material_id,)
        )

        return cursor.fetchall()

