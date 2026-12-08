from io import BytesIO
import sqlite3
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DB_PATH = "data/finpilot.db"


def _read_uploaded_file(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded_file)
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded_file, engine="openpyxl")
    raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")


def import_budgets_from_file(uploaded_file) -> dict:
    """
    Expected columns: category, month_year (YYYY-MM), planned_amount
    """
    df = _read_uploaded_file(uploaded_file)
    df.columns = [str(c).strip().lower() for c in df.columns]

    required = {"category", "month_year", "planned_amount"}
    missing = required - set(df.columns)
    if missing:
        return {"inserted": 0, "errors": [f"Missing required columns: {', '.join(sorted(missing))}"]}

    df["category"] = df["category"].astype(str).str.strip()
    df["month_year"] = df["month_year"].astype(str).str.strip()
    df["planned_amount"] = pd.to_numeric(df["planned_amount"], errors="coerce")

    valid = df.dropna(subset=["planned_amount"])
    valid = valid[(valid["category"] != "") & (valid["month_year"] != "") & (valid["planned_amount"] >= 0)]
    skipped = len(df) - len(valid)

    if valid.empty:
        return {"inserted": 0, "errors": ["No valid budget rows found after checking columns and amounts."]}

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    rows = list(zip(valid["category"], valid["month_year"], valid["planned_amount"].astype(float)))
    cursor.executemany(
        "INSERT INTO budgets (category, month_year, planned_amount) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()

    errors = [f"{skipped} invalid row(s) skipped."] if skipped > 0 else []
    return {"inserted": len(rows), "errors": errors}


def import_expenses_from_file(uploaded_file) -> dict:
    """
    Expected columns: category, expense_date (YYYY-MM-DD), actual_amount, description (optional)
    """
    df = _read_uploaded_file(uploaded_file)
    df.columns = [str(c).strip().lower() for c in df.columns]

    required = {"category", "expense_date", "actual_amount"}
    missing = required - set(df.columns)
    if missing:
        return {"inserted": 0, "errors": [f"Missing required columns: {', '.join(sorted(missing))}"]}

    if "description" not in df.columns:
        df["description"] = ""

    df["category"] = df["category"].astype(str).str.strip()
    parsed_dates = pd.to_datetime(df["expense_date"], errors="coerce")
    df["expense_date"] = parsed_dates.dt.strftime("%Y-%m-%d")
    df["actual_amount"] = pd.to_numeric(df["actual_amount"], errors="coerce")
    df["description"] = df["description"].fillna("").astype(str).str.strip()

    valid = df.dropna(subset=["expense_date", "actual_amount"])
    valid = valid[(valid["category"] != "") & (valid["actual_amount"] >= 0)]
    skipped = len(df) - len(valid)

    if valid.empty:
        return {"inserted": 0, "errors": ["No valid expense rows found after checking dates and amounts."]}

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    rows = list(
        zip(
            valid["category"],
            valid["expense_date"],
            valid["actual_amount"].astype(float),
            valid["description"],
        )
    )
    cursor.executemany(
        "INSERT INTO actual_expenses (category, expense_date, actual_amount, description) VALUES (?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()

    errors = [f"{skipped} invalid row(s) skipped."] if skipped > 0 else []
    return {"inserted": len(rows), "errors": errors}


def generate_excel_report(
    product_name: str,
    units_produced: int,
    costing_result: dict,
    variance_df: pd.DataFrame,
    report_month: str,
) -> bytes:
    wb = Workbook()

    # Sheet 1: Product Costing
    ws_cost = wb.active
    assert ws_cost is not None
    ws_cost.title = "Product Costing"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws_cost.append(["FinPilot Product Cost Sheet"])
    ws_cost.append(["Product", product_name])
    ws_cost.append(["Units Produced", units_produced])
    ws_cost.append([])

    summary_rows = [
        ["Metric", "Amount"],
        ["Total Material Cost", round(float(costing_result["total_material"]), 2)],
        ["Total Labor Cost", round(float(costing_result["total_labor"]), 2)],
        ["Total Overhead Cost", round(float(costing_result["total_overhead"]), 2)],
        ["Total Production Cost", round(float(costing_result["total_production_cost"]), 2)],
        ["Cost Per Unit", round(float(costing_result["cost_per_unit"]), 2)],
    ]
    for idx, row in enumerate(summary_rows):
        ws_cost.append(row)
        if idx == 0:
            for cell in ws_cost[ws_cost.max_row]:
                cell.fill = header_fill
                cell.font = header_font

    # Sheet 2: Budget Variance
    ws_var = wb.create_sheet(title="Budget Variance")
    ws_var.append([f"Budget vs. Actual Variance ({report_month})"])
    ws_var.append([])

    if variance_df.empty:
        ws_var.append(["No variance records available for this period."])
    else:
        headers = list(variance_df.columns)
        ws_var.append(headers)
        for cell in ws_var[ws_var.max_row]:
            cell.fill = header_fill
            cell.font = header_font

        for _, r in variance_df.iterrows():
            ws_var.append([
                round(float(val), 2) if isinstance(val, (int, float)) else val
                for val in r.tolist()
            ])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()


def generate_pdf_report(
    product_name: str,
    units_produced: int,
    costing_result: dict,
    variance_df: pd.DataFrame,
    report_month: str,
) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("FinPilot — Cost & Variance Report", styles["Title"]))
    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            f"<b>Product:</b> {product_name} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Units Produced:</b> {units_produced} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Variance Period:</b> {report_month}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("Product Costing Summary", styles["Heading2"]))
    cost_table_data = [
        ["Cost Component", "Amount"],
        ["Direct Material", f"{costing_result['total_material']:,.2f}"],
        ["Direct Labor", f"{costing_result['total_labor']:,.2f}"],
        ["Manufacturing Overhead", f"{costing_result['total_overhead']:,.2f}"],
        ["Total Production Cost", f"{costing_result['total_production_cost']:,.2f}"],
        ["Cost Per Unit", f"{costing_result['cost_per_unit']:,.2f}"],
    ]
    t_cost = Table(cost_table_data, colWidths=[260, 140])
    t_cost.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F9")]),
            ]
        )
    )
    elements.append(t_cost)
    elements.append(Spacer(1, 18))

    elements.append(Paragraph(f"Budget vs. Actual Variance ({report_month})", styles["Heading2"]))
    if variance_df.empty:
        elements.append(Paragraph("No budget or expense records for this month.", styles["Normal"]))
    else:
        var_data = [["Category", "Budget", "Actual", "Variance", "Var %", "Status"]]
        for _, r in variance_df.iterrows():
            var_data.append(
                [
                    str(r["category"]),
                    f"{r['budgeted_amount']:,.2f}",
                    f"{r['actual_amount']:,.2f}",
                    f"{r['variance']:+,.2f}",
                    f"{r['variance_pct']:+.1f}%",
                    str(r["status"]),
                ]
            )
        t_var = Table(var_data, colWidths=[95, 75, 75, 75, 55, 95])
        t_var.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E78")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ALIGN", (1, 1), (4, -1), "RIGHT"),
                ]
            )
        )
        elements.append(t_var)

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()