# -*- coding: utf-8 -*-

"""Functional tests for database operations, prices and CSV export."""

import csv
import sqlite3

import pytest

from shelf_control.database import Database
from shelf_control.models import MaterialNotFoundError
from shelf_control.reports import export_stock_report


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    try:
        yield Database(connection)
    finally:
        connection.close()

def test_add_and_get_material(db):
    added = db.add_material("Schroeven", "piece", "Voor hout")
    found = db.get_material(added.id)

    assert found.id == added.id
    assert found.name == "Schroeven"
    assert found.unit == "piece"
    assert found.description == "Voor hout"

def test_get_missing_material(db):
    with pytest.raises(MaterialNotFoundError):
        db.get_material(999)

def test_add_and_get_stock_entry(db):
    material = db.add_material("Schroeven", "piece")
    entry_id = db.add_stock_entry(material.id, 20, 4.50)
    entries = db.get_stock_entries(material.id)

    assert entries == [
        (entry_id, material.id, 20, pytest.approx(4.50))
    ]

def test_add_stock_entry_for_missing_material(db):
    with pytest.raises(MaterialNotFoundError):
        db.add_stock_entry(999, 20, 4.50)

def test_export_stock_report(db, tmp_path):
    screws = db.add_material('Schroeven', 'piece')
    db.add_material('MDF', 'm2')
    db.add_stock_entry(screws.id, 400.5)
    db.add_stock_entry(screws.id, 100, 8)

    report = tmp_path / 'stock_report.csv'
    export_stock_report(db.get_stock_report(), report)

    with report.open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file, delimiter=';'))

    actual = [
        (r['material'], r['unit'], r['quantity'], r['weighted_unit_price'])
        for r in rows
    ]
    assert actual == [('MDF', 'm2', '0', ''), ('Schroeven', 'piece', '500,5', '0,08')]


def test_stock_report_groups_by_name_and_unit(db):
    first = db.add_material("MDF 18 mm", "m2")
    second = db.add_material(" mdf 18 mm ", "m2")
    other_unit = db.add_material("MDF 18 mm", "piece")

    db.add_stock_entry(first.id, 2, 20)
    db.add_stock_entry(second.id, 8, 48)
    db.add_stock_entry(second.id, 5)
    db.add_stock_entry(other_unit.id, 1, 0)

    area, pieces = db.get_stock_report()
    assert area[:3] == ("MDF 18 mm", "m2", 15)
    assert area[3] == pytest.approx(6.80)
    assert pieces == ("MDF 18 mm", "piece", 1, 0)


def test_material_stock_summary_uses_weighted_purchase_price(db):
    wheel = db.add_material("Wheel", "piece")
    db.add_stock_entry(wheel.id, 2, 20)
    db.add_stock_entry(wheel.id, 8, 48)
    db.add_stock_entry(wheel.id, 5)

    quantity, average_price, priced_quantity = db.get_material_stock_summary(
        wheel.id
    )
    assert quantity == 15
    assert average_price == pytest.approx(6.80)
    assert priced_quantity == 10


def test_material_stock_summary_distinguishes_unknown_and_free(db):
    wheel = db.add_material("Wheel", "piece")
    assert db.get_material_stock_summary(wheel.id) == (0, None, 0)
    db.add_stock_entry(wheel.id, 3)
    assert db.get_material_stock_summary(wheel.id) == (3, None, 0)
    db.add_stock_entry(wheel.id, 2, 0)
    assert db.get_material_stock_summary(wheel.id) == (5, 0, 2)

def test_outflows_reduce_stock_without_multiplying_purchases(db):
    first = db.add_material("MDF", "m2")
    second = db.add_material("mdf", "m2")
    db.add_stock_entry(first.id, 10, 20)
    db.add_stock_entry(first.id, 10, 40)
    db.add_stock_entry(second.id, 5)
    db.record_stock_out(first.id, 4)
    db.record_stock_out(first.id, 3)
    db.record_stock_out(second.id, 1)
    assert db.get_material_stock_summary(first.id) == (13, 3, 20)
    assert db.get_stock_report() == [("MDF", "m2", 17, 3)]
    assert db.get_projects() == []


def test_project_cost_updates_after_purchases_and_corrections(db):
    material = db.add_material("Handle", "piece")
    purchase = db.add_stock_entry(material.id, 10, 20)
    db.record_stock_out(material.id, 4, project_name="Cabinet")
    project_id, name = db.get_projects()[0]
    assert name == "Cabinet"
    assert db.get_project_cost(project_id)[1:] == (8, 0)
    db.add_stock_entry(material.id, 10, 40)
    assert db.get_project_cost(project_id)[1:] == (12, 0)
    previous_date = db.get_purchase_history(material.id)[-1][1]
    db.correct_purchase(purchase, 8, 32)
    assert db.get_purchase_history(material.id)[-1] == (purchase, previous_date, 8, 32)
    assert db.get_material_stock_summary(material.id) == (14, 4, 18)
    db.record_stock_out(material.id, 2, project_id=project_id)
    assert db.get_project_cost(project_id)[1:] == (24, 0)


def test_unknown_cost_is_not_zero_and_free_material_is_known(db):
    wood = db.add_material("Wood", "meter")
    screws = db.add_material("Screws", "piece")
    first = db.add_stock_entry(wood.id, 5)
    db.add_stock_entry(screws.id, 10, 0)
    db.record_stock_out(wood.id, 2, project_name="Shelf")
    project_id, _ = db.get_projects()[0]
    db.record_stock_out(screws.id, 1, project_id=project_id)
    rows, known_subtotal, unknown_count = db.get_project_cost(project_id)
    assert rows == [("Wood", "meter", 2, None), ("Screws", "piece", 1, 0)]
    assert (known_subtotal, unknown_count) == (0, 1)
    db.correct_purchase(first, 5, 15)
    assert db.get_stock_report() == [("Screws", "piece", 9, 0), ("Wood", "meter", 3, 3)]
    assert db.get_project_cost(project_id)[1:] == (6, 0)


def test_invalid_correction_does_not_change_purchase(db):
    material = db.add_material("Wood", "meter")
    entry_id = db.add_stock_entry(material.id, 5, 20)
    with pytest.raises(ValueError):
        db.correct_purchase(entry_id, float("inf"), 20)
    assert db.get_stock_entries(material.id) == [(entry_id, material.id, 5, 20)]


def test_existing_movements_are_costed_from_purchases_after_restart(tmp_path):
    from shelf_control.database import SCHEMA

    file = tmp_path / "previous.db"
    old = sqlite3.connect(file)
    try:
        old.executescript(SCHEMA)
        old.execute("INSERT INTO material (id, name, unit) VALUES (?, ?, ?)", (1, "Wood", "meter"))
        old.execute("INSERT INTO project (id, name) VALUES (?, ?)", (1, "Shelf"))
        old.execute("INSERT INTO stock_entry (material_id, quantity, total_price) VALUES (?, ?, ?)",
                    (1, 5, 25))
        old.execute(
            "INSERT INTO stock_movement (material_id, project_id, quantity, movement_type) "
            "VALUES (?, ?, ?, ?)",
            (1, 1, 2, "used")
        )
        old.commit()
    finally:
        old.close()

    for _ in range(2):
        connection = sqlite3.connect(file)
        try:
            reopened = Database(connection)
            assert reopened.get_stock_report() == [("Wood", "meter", 3, 5)]
            assert reopened.get_project_cost(1) == ([("Wood", "meter", 2, 5)], 10, 0)
        finally:
            connection.close()
