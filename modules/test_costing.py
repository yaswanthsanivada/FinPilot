import sqlite3
from modules.costing import calculate_product_cost

DB_PATH = "data/finpilot.db"

def seed_test_data():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Insert a test product
    cursor.execute("""
        INSERT OR IGNORE INTO products (id, name, sku, target_selling_price)
        VALUES (1, 'Ergonomic Study Desk', 'DESK-001', 120.0)
    """)

    # Insert cost components
    cursor.execute("DELETE FROM cost_components WHERE product_id = 1") # Clean slate for test
    cursor.executemany("""
        INSERT INTO cost_components (product_id, cost_type, name, unit_cost)
        VALUES (?, ?, ?, ?)
    """, [
        (1, 'Material', 'Wood & Hardware', 40.0),
        (1, 'Labor', 'Carpenter Assembly', 15.0),
        (1, 'Overhead', 'Monthly Factory Rent Allocation', 2000.0) # Note: Handled as fixed batch or per batch share
    ])

    conn.commit()
    conn.close()
    print("Test data inserted successfully!")

if __name__ == "__main__":
    seed_test_data()

    # Test for 100 units produced
    result = calculate_product_cost(product_id=1, units_produced=100)
    print("\n--- Costing Calculation Results ---")
    print(f"Total Material Cost: ${result['total_material']:,.2f}")
    print(f"Total Labor Cost:    ${result['total_labor']:,.2f}")
    print(f"Total Overhead Cost: ${result['total_overhead']:,.2f}")
    print(f"Total Production Cost: ${result['total_production_cost']:,.2f}")
    print(f"Cost Per Unit (100 units): ${result['cost_per_unit']:,.2f}")
