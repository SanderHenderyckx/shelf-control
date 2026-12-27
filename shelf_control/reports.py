"""Export the Shelf Control stock report as a CSV file."""

import csv

def export_stock_report(rows, filename):
    """Write semicolon-separated stock data with Belgian decimal commas."""
    # utf-8-sig adds a marker at the start of the CSV so Excel recognises UTF-8
    with open(filename, 'w', newline='', encoding='utf-8-sig') as file:
        writer = csv.writer(file, delimiter=';')
        writer.writerow(['material', 'unit', 'quantity', 'weighted_unit_price'])
        for name, unit, quantity, average_price in rows:
            quantity_text = str(round(quantity, 3)).replace('.', ',')
            price = '' if average_price is None else f'{average_price:.2f}'.replace('.', ',')
            writer.writerow([name, unit, quantity_text, price])