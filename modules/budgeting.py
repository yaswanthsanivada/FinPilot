import sqlite3
import pandas as pd

DB_PATH = "data/finpilot.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


def add_budget(category: str, month_year: str, planned_amount: float):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO budgets (category, month_year, planned_amount)
        VALUES (?, ?, ?)
        """,
        (category.strip(), month_year.strip(), float(planned_amount)),
    )
    conn.commit()
    conn.close()


def add_actual_expense(category: str, expense_date: str, actual_amount: float, description: str = ""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO actual_expenses (category, expense_date, actual_amount, description)
        VALUES (?, ?, ?, ?)
        """,
        (category.strip(), expense_date.strip(), float(actual_amount), description.strip()),
    )
    conn.commit()
    conn.close()


def get_variance_report(month_year: str) -> pd.DataFrame:
    """
    Compares budgeted amounts vs. actual expenses for a given YYYY-MM period.
    Positive variance = spent more than budget (Unfavorable for costs).
    """
    conn = get_connection()

    budgets_df = pd.read_sql(
        """
        SELECT category, SUM(planned_amount) AS budgeted_amount
        FROM budgets
        WHERE month_year = ?
        GROUP BY category
        """,
        conn,
        params=(month_year,),
    )

    # expense_date is stored as YYYY-MM-DD, so strftime('%Y-%m', expense_date) matches YYYY-MM
    actuals_df = pd.read_sql(
        """
        SELECT category, SUM(actual_amount) AS actual_amount
        FROM actual_expenses
        WHERE strftime('%Y-%m', expense_date) = ?
        GROUP BY category
        """,
        conn,
        params=(month_year,),
    )
    conn.close()

    report = pd.merge(budgets_df, actuals_df, on="category", how="outer").fillna(0.0)
    if report.empty:
        return pd.DataFrame(
            columns=[
                "category",
                "budgeted_amount",
                "actual_amount",
                "variance",
                "variance_pct",
                "utilization_pct",
                "status",
            ]
        )

    report["variance"] = report["actual_amount"] - report["budgeted_amount"]
    report["variance_pct"] = report.apply(
        lambda r: (r["variance"] / r["budgeted_amount"] * 100.0) if r["budgeted_amount"] > 0 else 0.0,
        axis=1,
    )
    report["utilization_pct"] = report.apply(
        lambda r: (r["actual_amount"] / r["budgeted_amount"] * 100.0) if r["budgeted_amount"] > 0 else 0.0,
        axis=1,
    )

    def classify_status(row):
        if row["budgeted_amount"] == 0 and row["actual_amount"] > 0:
            return "Unbudgeted Spend"
        if row["variance"] > 0:
            return "Unfavorable (Over)"
        if row["variance"] < 0:
            return "Favorable (Under)"
        return "On Target"

    report["status"] = report.apply(classify_status, axis=1)
    return report.sort_values("category").reset_index(drop=True)