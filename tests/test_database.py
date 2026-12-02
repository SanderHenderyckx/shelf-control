# -*- coding: utf-8 -*-

import sqlite3

import pytest

from shelf_control.database import Database
from shelf_control.models import MaterialNotFoundError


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