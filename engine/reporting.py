"""Export a deal result to Excel (SPEC section 6).

Builds a workbook in memory and returns bytes, so the UI can offer a download
without the engine importing Streamlit. No financial logic here — it only lays
out an already-computed :class:`UnderwritingResult`.
"""

from __future__ import annotations

import io

from .models import UnderwritingResult


def export_deal_xlsx(result: UnderwritingResult, address: str = "") -> bytes:
    """Render an :class:`UnderwritingResult` to an .xlsx file (as bytes)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Deal"
    bold = Font(bold=True)

    def row(*cells):
        ws.append(list(cells))

    row("Deal Engine — Underwriting Result")
    ws["A1"].font = bold
    row("Address", address)
    row("Market", result.market_code)
    row("Archetype", result.archetype.value)
    row("Cycle (months)", result.cycle_months)
    row("Assumptions version", result.assumptions_version)
    row()

    row("COST STACK")
    ws[f"A{ws.max_row}"].font = bold
    row("Section", "Line", "Amount (EUR)", "Verified", "Source")
    for line in result.all_cost_lines():
        row(line.section, line.label, round(line.amount, 2),
            "yes" if line.verified else "TO VERIFY", line.source)
    row()

    row("SUBTOTALS")
    ws[f"A{ws.max_row}"].font = bold
    row("Acquisition total", round(result.acquisition_total, 2))
    row("Renovation total", round(result.renovation_total, 2))
    row("Holding total", round(result.holding_total, 2))
    row("Total investment", round(result.total_investment, 2))
    row()

    row("EXIT & RETURNS")
    ws[f"A{ws.max_row}"].font = bold
    row("Gross sale price", round(result.gross_sale_price, 2))
    row("Selling costs", round(result.selling_costs, 2))
    row("Corporate tax", round(result.corporate_tax, 2))
    row("Net sale proceeds", round(result.net_sale_proceeds, 2))
    row("Gross profit", round(result.gross_profit, 2))
    row("Profit on cost", f"{result.profit_on_cost:.2%}")
    row("Annualised return", f"{result.annualised_return:.2%}")
    row("Hurdle", f"{result.hurdle_annualised:.2%}")
    row("Passes hurdle", "yes" if result.passes_hurdle else "NO")
    row("Deal score", result.deal_score)
    row()

    row("AFTER-TAX TO GENEVA SÀRL (reported separately)")
    ws[f"A{ws.max_row}"].font = bold
    row("Dividend withholding", round(result.dividend_withholding, 2))
    row("Net to Geneva", round(result.net_to_geneva, 2))
    row()

    row("PERMIT")
    ws[f"A{ws.max_row}"].font = bold
    row("Status", result.permit.status.value)
    row("Reason", result.permit.reason)
    row()

    row("SENSITIVITY")
    ws[f"A{ws.max_row}"].font = bold
    row("Scenario", "Annualised", "Profit on cost", "Gross profit", "Passes")
    for s in result.sensitivity:
        row(s.label, f"{s.annualised_return:.2%}", f"{s.profit_on_cost:.2%}",
            round(s.gross_profit, 2), "yes" if s.passes_hurdle else "NO")
    cd = result.combined_downside
    row(cd.label, f"{cd.annualised_return:.2%}", f"{cd.profit_on_cost:.2%}",
        round(cd.gross_profit, 2), "yes" if cd.passes_hurdle else "NO")
    row("Breakeven exit €/m²", round(result.breakeven_exit_price_per_m2, 2))
    row("Exit erosion headroom before < hurdle", f"{result.exit_erosion_headroom:.2%}")
    row()

    if result.warnings:
        row("WARNINGS")
        ws[f"A{ws.max_row}"].font = bold
        for w in result.warnings:
            row(w)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
