import sqlite3
import pytest
import csv
from shelf_control.database import Database
from shelf_control.reports import export_stock_report



@pytest.fixture
def database_connection():
    connection = sqlite3.connect(":memory:")
    try:
        yield Database(connection)
    finally:
        connection.close()
        
def test_add_and_get_material(database_connection):
    
    materials = [
    ('MDF 18 mm', 'm2', 'Houten meubelplaat'),
    ('OSB 3 12 mm', 'm2', 'Constructieplaat'),
    ('Vuren balk', 'meter', 'Balk 44 x 69 mm'),
    ('Eiken lat', 'meter', 'Afwerkingslat 20 x 40 mm'),
    ('Schroeven 4 x 40', 'piece', 'Houtschroeven'),
    ('Scharnier', 'piece', 'Meubelscharnier'),
    ('Hoekbeugel', 'piece', 'Bevestigingsbeugel'),
    ('Multiplex 15 mm', 'm2', 'Berken multiplexplaat'),
    ('PVC-buis 32 mm', 'meter', 'Kunststof afvoerbuis'),
    ('Muurplug 6 mm', 'piece', 'Nylon bevestigingsplug')
    ]
    
    for name, unit, description in materials:
        added = database_connection.add_material(name, unit, description)
        found = database_connection.get_material(added.id)
        
        assert found.id == added.id
        assert found.name == name
        assert found.unit == unit
        assert found.description == description

def test_add_stock_and_get_stock_summary(database_connection):
    
    material = database_connection.add_material("schroeven", "piece")
    
    stock = [(material.id, 20, 4.50),
             (material.id, 15, 5.00),
             (material.id, 5, None)
             ]
    
    for material_id, amount, price in stock:
        database_connection.add_stock_entry(material_id, amount, price)
        
    quantity, average_price, priced_quantity = database_connection.get_material_stock_summary(material.id)
    
    assert quantity == 20+15+5
    assert average_price == pytest.approx(9.5/35)
    assert priced_quantity == 20+15
    
def test_stock_decreases_after_usage(database_connection):
    material = database_connection.add_material("MDF 18mm", "m2", "houten meubelplaat")
    database_connection.add_stock_entry(material.id, 20, 12.50)
    database_connection.record_stock_out(material.id, 10, None, None)
    
    quantity, _ ,_ = database_connection.get_material_stock_summary(material.id)
    assert quantity == 10

def test_get_stock_report(database_connection, tmp_path):
    material_a = database_connection.add_material("MDF 18mm", "m2", "houten meubelplaat")
    database_connection.add_stock_entry(material_a.id, 20, 250)
    database_connection.add_stock_entry(material_a.id, 10, 125)
    material_b = database_connection.add_material("MDF 22mm", "m2", "houten meubelplaat")
    database_connection.add_stock_entry(material_b.id, 30, 300)
    database_connection.add_stock_entry(material_b.id, 40, 400)
    
    stock_report = tmp_path / "stock_report.csv"
    
    export_stock_report(database_connection.get_stock_report(),stock_report)
    
    with stock_report.open(encoding='utf-8-sig', newline='') as f:
        my_reader = csv.reader(f, delimiter=';')
        next(my_reader)
        
        rows = list(my_reader)
        assert len(rows) == 2

        material, unit, quantity, weighed_unit_price = rows[0]
        assert material == "MDF 18mm"
        assert unit == "m2"
        assert quantity == "30,0"
        assert weighed_unit_price == "12,50"
        
        material, unit, quantity, weighed_unit_price = rows[1]
        assert material == "MDF 22mm"
        assert unit == "m2"
        assert quantity == "70,0"
        assert weighed_unit_price == "10,00"
        
        