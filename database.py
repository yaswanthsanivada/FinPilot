import sqlite3
import os

DB_PATH = "data/finpilot.db"

def initialize_database():
    # Ensure the 'data' directory exists
    os.makedirs("data", exist_ok=True)
    
    # Connect to SQLite (creates the file if it doesn't exist)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Products Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT UNIQUE,
            target_selling_price REAL NOT NULL
        )
    """)
    
    # 2. Cost Components Table (Direct Materials, Labor, Overheads)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cost_components (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            cost_type TEXT CHECK(cost_type IN ('Material', 'Labor', 'Overhead')),
            name TEXT NOT NULL,
            unit_cost REAL NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    """)
    
    # 3. Budgets Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            month_year TEXT NOT NULL,
            planned_amount REAL NOT NULL
        )
    """)
    
    # 4. Actual Expenses Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS actual_expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            expense_date TEXT NOT NULL,
            actual_amount REAL NOT NULL,
            description TEXT
        )
    """)
    
    conn.commit()
    conn.close()
    print("Database and tables created successfully!")

if __name__ == "__main__":
    initialize_database()