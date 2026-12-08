import sqlite3
import pandas as pd

DB_PATH = "data/finpilot.db"

def get_connection():
    return sqlite3.connect(DB_PATH)

def calculate_product_cost(product_id, units_produced):
    """
    Calculates total production cost and cost per unit for a given product.
    """
    conn = get_connection()

    # Query cost components for the specific product
    query = """
        SELECT cost_type, name, unit_cost
        FROM cost_components
        WHERE product_id = ?
    """
    df = pd.read_sql(query, conn, params=(product_id,))
    conn.close()

    if df.empty:
        return {"error": "No cost components found for this product."}

    # Calculate total costs by type (assuming unit_cost entered is per unit produced)
    # For materials and labor, unit_cost is per unit. For overheads, we calculate share.
    total_material = df[df['cost_type'] == 'Material']['unit_cost'].sum() * units_produced
    total_labor = df[df['cost_type'] == 'Labor']['unit_cost'].sum() * units_produced
    total_overhead = df[df['cost_type'] == 'Overhead']['unit_cost'].sum() # Treated as batch or allocated

    total_production_cost = total_material + total_labor + total_overhead
    cost_per_unit = total_production_cost / units_produced if units_produced > 0 else 0

    return {
        "total_material": total_material,
        "total_labor": total_labor,
        "total_overhead": total_overhead,
        "total_production_cost": total_production_cost,
        "cost_per_unit": cost_per_unit,
        "components_breakdown": df
    }
