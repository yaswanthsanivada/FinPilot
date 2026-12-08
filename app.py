import sqlite3
import pandas as pd
import plotly.express as px
import streamlit as st

from database import DB_PATH, initialize_database
from modules.budgeting import add_actual_expense, add_budget, get_variance_report
from modules.costing import calculate_product_cost
from modules.io_reports import (
    generate_excel_report,
    generate_pdf_report,
    import_budgets_from_file,
    import_expenses_from_file,
)

st.set_page_config(
    page_title="FinPilot - Cost & Management Intelligence",
    layout="wide",
)

initialize_database()


def get_connection():
    return sqlite3.connect(DB_PATH)


def load_products():
    conn = get_connection()
    df = pd.read_sql("SELECT id, name, sku, target_selling_price FROM products ORDER BY id", conn)
    conn.close()
    return df


def add_product(name, sku, target_selling_price):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO products (name, sku, target_selling_price) VALUES (?, ?, ?)",
        (name.strip(), sku.strip() or None, float(target_selling_price)),
    )
    conn.commit()
    conn.close()


def add_cost_component(product_id, cost_type, name, unit_cost):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO cost_components (product_id, cost_type, name, unit_cost) VALUES (?, ?, ?, ?)",
        (int(product_id), cost_type, name.strip(), float(unit_cost)),
    )
    conn.commit()
    conn.close()


st.title("FinPilot — Financial & Cost Management Intelligence")
st.caption("Phase 1 MVP: Product Costing, Budgeting & Variance Analysis")

products_df = load_products()

with st.sidebar:
    st.header("Data Entry")

    with st.expander("Add New Product", expanded=products_df.empty):
        with st.form("add_product_form", clear_on_submit=True):
            p_name = st.text_input("Product Name", placeholder="e.g., Ergonomic Study Desk")
            p_sku = st.text_input("SKU (optional)", placeholder="e.g., DESK-001")
            p_price = st.number_input("Target Selling Price", min_value=0.0, value=120.0, step=1.0)
            if st.form_submit_button("Save Product"):
                if not p_name.strip():
                    st.error("Please enter a product name.")
                else:
                    try:
                        add_product(p_name, p_sku, p_price)
                        st.success(f"Added '{p_name}'.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("That SKU already exists.")

    products_df = load_products()
    if not products_df.empty:
        with st.expander("Add Cost Component"):
            with st.form("add_cost_form", clear_on_submit=True):
                product_options = {
                    f"{row['name']} ({row['sku'] or 'No SKU'})": int(row["id"])
                    for _, row in products_df.iterrows()
                }
                selected_label = st.selectbox("Product", list(product_options.keys()))
                cost_type = st.selectbox("Cost Classification", ["Material", "Labor", "Overhead"])
                c_name = st.text_input("Cost Item Name", placeholder="e.g., Timber Board")
                c_amount = st.number_input(
                    "Cost Amount (unit for Material/Labor; batch total for Overhead)",
                    min_value=0.0,
                    value=10.0,
                    step=1.0,
                )
                if st.form_submit_button("Add Cost Item"):
                    if not c_name.strip():
                        st.error("Please enter a cost item name.")
                    else:
                        add_cost_component(product_options[selected_label], cost_type, c_name, c_amount)
                        st.success("Cost component added.")
                        st.rerun()

    with st.expander("Add Monthly Budget"):
        with st.form("add_budget_form", clear_on_submit=True):
            b_category = st.selectbox("Budget Category", ["Material", "Labor", "Overhead", "Selling & Admin"])
            b_month = st.text_input("Month (YYYY-MM)", value="2026-12")
            b_amount = st.number_input("Planned Budget Amount", min_value=0.0, value=4000.0, step=100.0)
            if st.form_submit_button("Save Budget"):
                add_budget(b_category, b_month, b_amount)
                st.success(f"Saved {b_category} budget for {b_month}.")
                st.rerun()

    with st.expander("Record Actual Expense"):
        with st.form("add_expense_form", clear_on_submit=True):
            e_category = st.selectbox("Expense Category", ["Material", "Labor", "Overhead", "Selling & Admin"])
            e_date = st.date_input("Expense Date")
            e_amount = st.number_input("Actual Amount", min_value=0.0, value=4450.0, step=50.0)
            e_desc = st.text_input("Notes / Reference", placeholder="e.g., March timber batch invoice")
            if st.form_submit_button("Save Expense"):
                add_actual_expense(e_category, e_date.isoformat(), e_amount, e_desc)
                st.success("Actual expense recorded.")
                st.rerun()

tab1, tab2, tab3, tab4 = st.tabs([
    "Product Costing",
    "Budget & Variance Analysis",
    "Break-Even & What-If Simulator",
    "Import & Export Reports",
])

with tab1:
    if products_df.empty:
        st.info("No products found in the database yet. Add a product in the sidebar to begin.")
    else:
        col_select, col_units = st.columns([2, 1])
        with col_select:
            product_map = {
                f"{row['name']} — SKU: {row['sku'] or 'N/A'}": row
                for _, row in products_df.iterrows()
            }
            chosen_key = st.selectbox("Select Product to Analyze", list(product_map.keys()))
            selected_product = product_map[chosen_key]

        with col_units:
            units_produced = st.number_input("Units Produced", min_value=1, value=100, step=1)

        result = calculate_product_cost(int(selected_product["id"]), int(units_produced))

        if "error" in result:
            st.warning(result["error"])
        else:
            target_price = float(selected_product["target_selling_price"])
            unit_cost = float(result["cost_per_unit"])
            gross_margin_per_unit = target_price - unit_cost

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Production Cost", f"{result['total_production_cost']:,.2f}")
            m2.metric("Cost Per Unit", f"{unit_cost:,.2f}")
            m3.metric("Target Selling Price", f"{target_price:,.2f}")
            m4.metric("Est. Profit / Unit", f"{gross_margin_per_unit:,.2f}")

            st.divider()
            left_col, right_col = st.columns([1, 1])

            with left_col:
                st.subheader("Cost Breakdown by Type")
                summary_df = pd.DataFrame(
                    {
                        "Cost Type": ["Material", "Labor", "Overhead"],
                        "Total Cost": [
                            result["total_material"],
                            result["total_labor"],
                            result["total_overhead"],
                        ],
                    }
                )
                fig = px.bar(summary_df, x="Cost Type", y="Total Cost", color="Cost Type", text_auto=True)
                fig.update_traces(texttemplate="%{text:.2f}")
                fig.update_layout(showlegend=False)
                st.plotly_chart(fig, use_container_width=True)

            with right_col:
                st.subheader("Recorded Cost Components")
                st.dataframe(result["components_breakdown"], use_container_width=True, hide_index=True)

with tab2:
    selected_month = st.text_input("Analysis Month (YYYY-MM)", value="2026-12", key="variance_month")
    var_df = get_variance_report(selected_month)

    if var_df.empty:
        st.info(f"No budget or actual expense records found for {selected_month}. Add entries in the sidebar.")
    else:
        total_budget = var_df["budgeted_amount"].sum()
        total_actual = var_df["actual_amount"].sum()
        total_variance = total_actual - total_budget
        total_var_pct = (total_variance / total_budget * 100.0) if total_budget > 0 else 0.0

        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Total Planned Budget", f"{total_budget:,.2f}")
        v2.metric("Total Actual Spend", f"{total_actual:,.2f}")
        v3.metric("Net Cost Variance", f"{total_variance:+,.2f}")
        v4.metric("Variance %", f"{total_var_pct:+.2f}%")

        st.divider()
        chart_col, table_col = st.columns([1, 1.3])

        with chart_col:
            st.subheader("Budget vs. Actual by Category")
            melted = var_df.melt(
                id_vars="category",
                value_vars=["budgeted_amount", "actual_amount"],
                var_name="Type",
                value_name="Amount",
            )
            fig_var = px.bar(melted, x="category", y="Amount", color="Type", barmode="group", text_auto=True)
            st.plotly_chart(fig_var, use_container_width=True)

        with table_col:
            st.subheader("Variance Breakdown")
            st.dataframe(var_df, use_container_width=True, hide_index=True)

        unfavorable = var_df[var_df["variance"] > 0]
        if not unfavorable.empty:
            st.subheader("Areas to Investigate")
            for _, row in unfavorable.iterrows():
                st.write(
                    f"- **{row['category']}** exceeded budget by **{row['variance']:,.2f}** "
                    f"({row['variance_pct']:+.2f}%): check unit price changes, usage/wastage, or batch volume."
                )

    with tab4:
        st.subheader("Import CSV / Excel Data")
        imp_col1, imp_col2 = st.columns(2)

        with imp_col1:
            st.markdown("**Import Budgets** (`category`, `month_year`, `planned_amount`)")
            budget_file = st.file_uploader("Upload Budget CSV or XLSX", type=["csv", "xlsx"], key="budget_uploader")
            if budget_file is not None and st.button("Import Budget File"):
                res = import_budgets_from_file(budget_file)
                if res["inserted"] > 0:
                    st.success(f"Inserted {res['inserted']} budget row(s).")
                    st.rerun()
                for err in res["errors"]:
                    st.warning(err)

        with imp_col2:
            st.markdown("**Import Actual Expenses** (`category`, `expense_date`, `actual_amount`, `description`)")
            expense_file = st.file_uploader("Upload Expense CSV or XLSX", type=["csv", "xlsx"], key="expense_uploader")
            if expense_file is not None and st.button("Import Expense File"):
                res = import_expenses_from_file(expense_file)
                if res["inserted"] > 0:
                    st.success(f"Inserted {res['inserted']} expense row(s).")
                    st.rerun()
                for err in res["errors"]:
                    st.warning(err)

    st.divider()
    st.subheader("Export Reports (Excel & PDF)")

    if products_df.empty:
        st.info("Add at least one product and cost component to generate a full costing report.")
    else:
        rep_prod_map = {
            f"{row['name']} ({row['sku'] or 'No SKU'})": row
            for _, row in products_df.iterrows()
        }
        rep_col1, rep_col2, rep_col3 = st.columns([2, 1, 1])
        with rep_col1:
            rep_prod_key = st.selectbox("Select Product for Report", list(rep_prod_map.keys()), key="rep_prod")
        with rep_col2:
            rep_units = st.number_input("Batch Units", min_value=1, value=100, step=1, key="rep_units")
        with rep_col3:
            rep_month = st.text_input("Variance Month (YYYY-MM)", value="2026-12", key="rep_month")

        rep_prod = rep_prod_map[rep_prod_key]
        rep_costing = calculate_product_cost(int(rep_prod["id"]), int(rep_units))
        rep_variance = get_variance_report(rep_month)

        if "error" in rep_costing:
            st.warning(rep_costing["error"])
        else:
            excel_bytes = generate_excel_report(
                product_name=str(rep_prod["name"]),
                units_produced=int(rep_units),
                costing_result=rep_costing,
                variance_df=rep_variance,
                report_month=rep_month,
            )
            pdf_bytes = generate_pdf_report(
                product_name=str(rep_prod["name"]),
                units_produced=int(rep_units),
                costing_result=rep_costing,
                variance_df=rep_variance,
                report_month=rep_month,
            )

            dl1, dl2 = st.columns(2)
            with dl1:
                st.download_button(
                    label="Download Excel Report (.xlsx)",
                    data=excel_bytes,
                    file_name=f"finpilot_report_{rep_month}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            with dl2:
                st.download_button(
                    label="Download PDF Report (.pdf)",
                    data=pdf_bytes,
                    file_name=f"finpilot_report_{rep_month}.pdf",
                    mime="application/pdf",
                )
