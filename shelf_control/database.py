# -*- coding: utf-8 -*-
"""Database schema and data access for Shelf Control."""

import math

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
            return self._insert_material(name, unit, description)

    def _insert_material(self, name, unit, description):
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

    def rename_material(self, material_id, name):
        """Correct a material name without changing the material's identity."""
        name = name.strip()
        if not any(character.isalpha() for character in name):
            raise ValueError("Material name must contain at least one letter.")
        material = self.get_material(material_id)
        with self._connection:
            if any(record.id != material_id for record in self.get_material_records(name, material.unit)):
                raise ValueError("A different material already has that name and unit.")
            self._connection.execute(
                "UPDATE material SET name = ? WHERE id = ?", (name, material_id)
            )

    def material_has_bookings(self, material_id):
        """Check purchases and usage before editing a unit or deleting a material."""
        return bool(self._connection.execute(
            """
            SELECT EXISTS(SELECT 1 FROM stock_entry WHERE material_id = ?)
                OR EXISTS(SELECT 1 FROM stock_movement WHERE material_id = ?)
            """,
            (material_id, material_id)
        ).fetchone()[0])

    def set_material_description(self, material_id, description):
        """Update the optional description independently of stock."""
        self.get_material(material_id)
        with self._connection:
            self._connection.execute(
                "UPDATE material SET description = ? WHERE id = ?",
                (description, material_id)
            )

    def change_material_unit(self, material_id, unit):
        """Change units only before any purchases or usage are recorded."""
        material = self.get_material(material_id)
        if unit not in ("piece", "meter", "m2"):
            raise ValueError("Choose piece, meter or m2.")
        if material.unit == unit:
            return
        if self.get_material_records(material.name, unit):
            raise ValueError("A material with this name and unit already exists.")
        with self._connection:
            updated = self._connection.execute(
                """
                UPDATE material SET unit = ?
                WHERE id = ?
                  AND NOT EXISTS(SELECT 1 FROM stock_entry WHERE material_id = ?)
                  AND NOT EXISTS(SELECT 1 FROM stock_movement WHERE material_id = ?)
                """,
                (unit, material_id, material_id, material_id)
            )
            if updated.rowcount == 0:
                raise ValueError("The unit cannot be changed after a booking.")

    def delete_material(self, material_id):
        """Remove an empty material; foreign keys protect its bookings."""
        self.get_material(material_id)
        if self.material_has_bookings(material_id):
            raise ValueError("This material still has bookings.")
        with self._connection:
            self._connection.execute("DELETE FROM material WHERE id = ?", (material_id,))

    def merge_materials(self, source_id, target_id):
        """Keep the target material and move the source's full history to it."""
        if source_id == target_id:
            raise ValueError("Choose two different materials.")
        with self._connection:
            source = self.get_material(source_id)
            target = self.get_material(target_id)
            if source.unit != target.unit:
                raise ValueError("Only materials with the same unit can be merged.")

            self._connection.execute(
                "UPDATE stock_entry SET material_id = ? WHERE material_id = ?",
                (target_id, source_id)
            )
            self._connection.execute(
                "UPDATE stock_movement SET material_id = ? WHERE material_id = ?",
                (target_id, source_id)
            )
            if source.description and source.description != target.description:
                description = " | ".join(
                    value for value in (target.description, source.description) if value
                )
                self._connection.execute(
                    "UPDATE material SET description = ? WHERE id = ?",
                    (description, target_id)
                )
            self._connection.execute("DELETE FROM material WHERE id = ?", (source_id,))

    def get_materials(self):
        """Return all materials sorted by name."""
        cursor = self._connection.execute(
            """
            SELECT id, name, unit, description
            FROM material
            ORDER BY name, id
            """
        )

        return [Material(*row) for row in cursor.fetchall()]

    def add_stock_entry(self, material_id, quantity, total_price=None):
        """Add stock for an existing material and return the entry id."""
        self.get_material(material_id)

        with self._connection:
            return self._insert_stock_entry(material_id, quantity, total_price)

    def add_material_with_stock(self, name, unit, description, quantity, total_price=None):
        """Save the new material and its first stock entry together."""
        with self._connection:
            material = self._insert_material(name, unit, description)
            self._insert_stock_entry(material.id, quantity, total_price)
        return material

    def _insert_stock_entry(self, material_id, quantity, total_price):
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

    def get_material_stock_summary(self, material_id):
        """Return remaining stock, weighted purchase price and priced quantity."""
        total_quantity = 0
        priced_quantity = 0
        total_known_price = 0

        for _, _, quantity, total_price in self.get_stock_entries(material_id):
            total_quantity += quantity
            if total_price is not None:
                priced_quantity += quantity
                total_known_price += total_price

        average_price = None
        if priced_quantity > 0:
            average_price = total_known_price / priced_quantity

        outflow = self._connection.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM stock_movement WHERE material_id = ?",
            (material_id,)
        ).fetchone()[0]
        return total_quantity - outflow, average_price, priced_quantity

    def get_purchase_history(self, material_id):
        """Return the newest purchase bookings for a material."""
        return self._connection.execute(
            """
            SELECT id, registered_at, quantity, total_price
            FROM stock_entry
            WHERE material_id = ?
            ORDER BY registered_at DESC, id DESC
            """,
            (material_id,)
        ).fetchall()

    def correct_purchase(self, entry_id, quantity, total_price):
        """Correct a booking without changing its original date."""
        self._validate_amounts(quantity, total_price)
        with self._connection:
            cursor = self._connection.execute(
                """
                UPDATE stock_entry
                SET quantity = ?, total_price = ?, price_is_estimated = 0
                WHERE id = ?
                """,
                (quantity, total_price, entry_id)
            )
            if cursor.rowcount == 0:
                raise ValueError("This stock entry no longer exists.")

    def undo_purchase(self, entry_id):
        """Remove only the selected mistaken purchase."""
        with self._connection:
            deleted = self._connection.execute(
                "DELETE FROM stock_entry WHERE id = ?", (entry_id,)
            )
            if deleted.rowcount == 0:
                raise ValueError("This stock entry no longer exists.")

    def get_standalone_usage(self, material_id):
        """Return outflow entries with no project for the chosen material."""
        return self._connection.execute(
            """
            SELECT id, registered_at, quantity
            FROM stock_movement
            WHERE material_id = ? AND project_id IS NULL
            ORDER BY registered_at DESC, id DESC
            """,
            (material_id,)
        ).fetchall()

    def correct_standalone_usage(self, material_id, entry_id, quantity):
        """Correct a loose booking without affecting any project's usage."""
        self._validate_amounts(quantity)
        with self._connection:
            updated = self._connection.execute(
                """
                UPDATE stock_movement SET quantity = ?
                WHERE id = ? AND material_id = ? AND project_id IS NULL
                """,
                (quantity, entry_id, material_id)
            )
            if updated.rowcount == 0:
                raise ValueError("This entry is not standalone usage for this material.")

    def undo_standalone_usage(self, material_id, entry_id):
        """Remove one standalone outflow and return its quantity to stock."""
        with self._connection:
            deleted = self._connection.execute(
                """
                DELETE FROM stock_movement
                WHERE id = ? AND material_id = ? AND project_id IS NULL
                """,
                (entry_id, material_id)
            )
            if deleted.rowcount == 0:
                raise ValueError("This entry is not standalone usage for this material.")

    @staticmethod
    def _validate_amounts(quantity, price=None):
        if not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("Quantity must be a finite number greater than zero.")
        if price is not None and (not math.isfinite(price) or price < 0):
            raise ValueError("Price must be a finite number of zero or more.")

    def get_projects(self):
        """Return the project ids and names for the terminal picker."""
        return self._connection.execute(
            "SELECT id, name FROM project ORDER BY name COLLATE NOCASE, id"
        ).fetchall()

    def rename_project(self, project_id, name):
        """Rename a project while retaining all of its bookings."""
        name = name.strip()
        if not name:
            raise ValueError("Project name cannot be empty.")
        if any(pid != project_id and existing.strip().casefold() == name.casefold()
               for pid, existing in self.get_projects()):
            raise ValueError("A project with that name already exists.")
        with self._connection:
            updated = self._connection.execute(
                "UPDATE project SET name = ? WHERE id = ?", (name, project_id)
            )
            if updated.rowcount == 0:
                raise ValueError("This project no longer exists.")

    def get_project_description(self, project_id):
        """Return the optional description of a project."""
        row = self._connection.execute(
            "SELECT description FROM project WHERE id = ?", (project_id,)
        ).fetchone()
        if row is None:
            raise ValueError("This project no longer exists.")
        return row[0]

    def set_project_description(self, project_id, description):
        """Change only the optional project description."""
        with self._connection:
            updated = self._connection.execute(
                "UPDATE project SET description = ? WHERE id = ?", (description, project_id)
            )
            if updated.rowcount == 0:
                raise ValueError("This project no longer exists.")

    def project_has_bookings(self, project_id):
        """Check all ways a booking can refer to this project."""
        return bool(self._connection.execute(
            """
            SELECT EXISTS(SELECT 1 FROM stock_movement WHERE project_id = ?)
                OR EXISTS(SELECT 1 FROM stock_entry WHERE original_project_id = ?)
            """,
            (project_id, project_id)
        ).fetchone()[0])

    def delete_project(self, project_id):
        """Remove an empty project without deleting stock or usage."""
        if self.project_has_bookings(project_id):
            raise ValueError("This project still has bookings.")
        with self._connection:
            deleted = self._connection.execute("DELETE FROM project WHERE id = ?", (project_id,))
            if deleted.rowcount == 0:
                raise ValueError("This project no longer exists.")

    def add_project(self, name):
        """Create a project before any material usage is recorded."""
        name = name.strip()
        if not name:
            raise ValueError("Project name cannot be empty.")
        with self._connection:
            return self._connection.execute(
                "INSERT INTO project (name) VALUES (?)", (name,)
            ).lastrowid

    def record_stock_out(self, material_id, quantity, project_id=None, project_name=None):
        """Deduct stock and optionally link it to a project."""
        self._validate_amounts(quantity)
        if project_id is not None and project_name is not None:
            raise ValueError("Choose an existing project or enter a new name, not both.")
        if project_name is not None:
            project_name = project_name.strip()
            if not project_name:
                raise ValueError("Project name cannot be empty.")
        self.get_material(material_id)
        with self._connection:
            if project_name is not None:
                project_id = self._connection.execute(
                    "INSERT INTO project (name) VALUES (?)", (project_name,)
                ).lastrowid
            # The existing schema uses "discarded" for an outflow not charged to a project.
            movement_type = "used" if project_id is not None else "discarded"
            self._connection.execute(
                """
                INSERT INTO stock_movement
                    (material_id, project_id, quantity, movement_type)
                VALUES (?, ?, ?, ?)
                """,
                (material_id, project_id, quantity, movement_type)
            )

    def get_project_usage(self, project_id):
        """Return the individual usage entries that belong to this project."""
        return self._connection.execute(
            """
            SELECT s.id, s.material_id, m.name, m.unit, s.quantity, s.registered_at
            FROM stock_movement AS s
            JOIN material AS m ON m.id = s.material_id
            WHERE s.project_id = ? AND s.movement_type = 'used'
            ORDER BY s.registered_at DESC, s.id DESC
            """,
            (project_id,)
        ).fetchall()

    def correct_project_usage(self, project_id, entry_id, quantity):
        """Change the quantity on one usage entry in this project."""
        self._validate_amounts(quantity)
        with self._connection:
            cursor = self._connection.execute(
                """
                UPDATE stock_movement
                SET quantity = ?
                WHERE id = ? AND project_id = ? AND movement_type = 'used'
                """,
                (quantity, entry_id, project_id)
            )
            if cursor.rowcount == 0:
                raise ValueError("This usage entry no longer exists in this project.")

    def undo_project_usage(self, project_id, entry_id):
        """Remove one mistaken usage entry; stock and project cost recalculate."""
        with self._connection:
            cursor = self._connection.execute(
                """
                DELETE FROM stock_movement
                WHERE id = ? AND project_id = ? AND movement_type = 'used'
                """,
                (entry_id, project_id)
            )
            if cursor.rowcount == 0:
                raise ValueError("This usage entry no longer exists in this project.")

    def get_project_cost(self, project_id):
        """Return usage lines, known cost subtotal and number of unknown costs."""
        rows = self._connection.execute(
            """
            WITH purchase_prices AS (
                SELECT material_id, SUM(total_price) / SUM(quantity) AS unit_price
                FROM stock_entry
                WHERE total_price IS NOT NULL
                GROUP BY material_id
            )
            SELECT m.name, m.unit, s.quantity, p.unit_price
            FROM stock_movement AS s
            JOIN material AS m ON m.id = s.material_id
            LEFT JOIN purchase_prices AS p ON p.material_id = m.id
            WHERE s.project_id = ? AND s.movement_type = 'used'
            ORDER BY s.registered_at, s.id
            """,
            (project_id,)
        ).fetchall()
        subtotal = sum(
            quantity * price for _, _, quantity, price in rows if price is not None
        )
        unknown_count = sum(price is None for _, _, _, price in rows)
        return rows, subtotal, unknown_count

    def get_material_records(self, name, unit):
        """Return the records behind a grouped stock-report line."""
        rows = self._connection.execute(
            """
            SELECT id, name, unit, description
            FROM material
            WHERE TRIM(name) COLLATE NOCASE = ? AND unit = ?
            ORDER BY id
            """,
            (name, unit)
        ).fetchall()
        return [Material(*row) for row in rows]

    def get_stock_report(self):
        """Return remaining stock and weighted purchase prices per name and unit."""
        cursor = self._connection.execute(
            """
            WITH purchases AS (
                SELECT material_id, SUM(quantity) AS quantity,
                       SUM(total_price) AS total_price,
                       SUM(CASE WHEN total_price IS NOT NULL THEN quantity END)
                           AS priced_quantity
                FROM stock_entry
                GROUP BY material_id
            ), outflows AS (
                SELECT material_id, SUM(quantity) AS quantity
                FROM stock_movement
                GROUP BY material_id
            )
            SELECT MIN(TRIM(m.name)) AS material_name,
                   m.unit,
                   SUM(COALESCE(p.quantity, 0) - COALESCE(o.quantity, 0)) AS quantity,
                   SUM(p.total_price) / NULLIF(SUM(p.priced_quantity), 0)
                       AS weighted_unit_price
            FROM material AS m
            LEFT JOIN purchases AS p ON p.material_id = m.id
            LEFT JOIN outflows AS o ON o.material_id = m.id
            GROUP BY TRIM(m.name) COLLATE NOCASE, m.unit
            ORDER BY material_name COLLATE NOCASE, m.unit
            """
        )
        return cursor.fetchall()
