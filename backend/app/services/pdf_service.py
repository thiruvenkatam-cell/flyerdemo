"""PDF rendering for quotations, bookings and invoices (reportlab, server-side)."""
from __future__ import annotations

import io
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

BRAND = colors.HexColor("#2B3B87")


def _p(text, style):
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)


def _doc(title: str, company: dict, blocks: list) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=title, author=company.get("name", ""))
    ss = getSampleStyleSheet()
    h = ss["Title"].clone("h", textColor=BRAND, fontSize=18, alignment=0, spaceAfter=2)
    small = ss["Normal"].clone("s", fontSize=8.5, textColor=colors.HexColor("#555555"))
    story = [_p(company.get("name", "Flyer Worldwide Express"), h), _p(company.get("address", ""), small)]
    if company.get("tax_id"):
        story.append(_p(f"Tax ID: {company['tax_id']}", small))
    story += [Spacer(1, 6 * mm), _p(title, ss["Heading2"])]
    story += blocks
    doc.build(story)
    return buf.getvalue()


def _kv_table(rows: list[tuple[str, str]]):
    ss = getSampleStyleSheet()
    t = Table([[_p(k, ss["Normal"]), _p(v, ss["Normal"])] for k, v in rows], colWidths=[45 * mm, 125 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#555555")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return t


def _lines_table(header: list[str], rows: list[list[str]], widths):
    t = Table([header] + rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5FB")]),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#999999")),
    ]))
    return t


def fmt(v: Decimal | None, cur: str = "") -> str:
    if v is None:
        return "—"
    return f"{cur} {Decimal(v):,.2f}".strip()


def quotation_pdf(q, customer, service_name: str, term, company: dict) -> bytes:
    ss = getSampleStyleSheet()
    rows = [
        ("Quotation", f"{q.reference} (revision {q.revision})"), ("Customer", f"{customer.display_name} ({customer.code})"),
        ("Route", f"{q.origin_city or ''} {q.origin_country} → {q.destination_city or ''} {q.destination_country}"),
        ("Service", service_name), ("Shipping term", f"{term.code} — {term.name}" if term else "—"),
        ("Pieces / weight", f"{q.package_count} pcs, actual {q.actual_weight_kg} kg, volumetric {q.volumetric_weight_kg} kg "
                            f"(divisor {q.volumetric_divisor}), chargeable {q.chargeable_weight_kg} kg"),
        ("Estimated transit", f"{q.transit_days_min}–{q.transit_days_max} business days (estimate, not guaranteed)"
         if q.transit_days_min else "To be confirmed"),
        ("Valid until", q.valid_until.isoformat()),
    ]
    lines = [[i.description, fmt(i.amount, q.currency)] for i in q.items]
    lines += [["Subtotal", fmt(q.subtotal, q.currency)], [f"Tax ({q.tax_rate_percent}%)", fmt(q.tax_total, q.currency)],
              ["Total", fmt(q.total, q.currency)]]
    blocks = [_kv_table(rows), Spacer(1, 5 * mm), _lines_table(["Charge", "Amount"], lines, [130 * mm, 40 * mm]), Spacer(1, 5 * mm)]
    if term and term.customer_wording:
        blocks.append(_p(f"Duties & taxes: {term.customer_wording}", ss["Normal"]))
    blocks.append(_p("Customs duties and import taxes are not included unless explicitly listed above. Any estimates are "
                     "indicative only; final amounts are assessed by the destination authorities.", ss["Normal"]))
    if q.exclusions:
        blocks += [Spacer(1, 3 * mm), _p(f"Exclusions: {q.exclusions}", ss["Normal"])]
    if q.conditions:
        blocks += [Spacer(1, 3 * mm), _p(f"Conditions: {q.conditions}", ss["Normal"])]
    return _doc(f"Quotation {q.reference}", company, blocks)


def booking_pdf(b, customer, service_name: str, term, company: dict) -> bytes:
    s, c = b.sender, b.consignee

    def party(p):
        a = p["address"]
        return f"{p['name']}{' / ' + p['company'] if p.get('company') else ''}\n{a['line1']} {a.get('line2') or ''}\n" \
               f"{a['city']} {a.get('postal_code') or ''} {a['country_code']}\n{p.get('phone') or ''}"

    rows = [("Booking", b.reference), ("Status", b.status), ("Customer", f"{customer.display_name} ({customer.code})"),
            ("Sender", party(s)), ("Consignee", party(c)), ("Service", service_name),
            ("Shipping term", f"{term.code} — {term.name}" if term else "—"),
            ("Duties / taxes payer", f"{b.duties_payer or '—'} / {b.taxes_payer or '—'}"),
            ("Contents", b.contents_description), ("Declared value", fmt(b.declared_value, b.declared_currency)),
            ("Pieces / weight", f"{b.package_count} pcs, {b.actual_weight_kg} kg"),
            ("Pickup instructions", b.pickup_instructions or "—"), ("Delivery instructions", b.delivery_instructions or "—"),
            ("Terms acknowledged", f"{b.terms_acknowledged_by} at {b.terms_acknowledged_at:%Y-%m-%d %H:%M} UTC"
             if b.terms_acknowledged_at else "Not yet")]
    pk = [[str(i + 1), str(p.quantity), f"{p.length_cm}×{p.width_cm}×{p.height_cm} cm", f"{p.weight_kg} kg"]
          for i, p in enumerate(b.packages)]
    blocks = [_kv_table(rows), Spacer(1, 5 * mm),
              _lines_table(["#", "Qty", "Dimensions", "Weight"], pk, [15 * mm, 20 * mm, 85 * mm, 50 * mm])]
    return _doc(f"Booking {b.reference}", company, blocks)


def invoice_pdf(inv, customer, balance: Decimal, company: dict) -> bytes:
    rows = [("Invoice", inv.number or "DRAFT"), ("Status", inv.status), ("Customer", f"{customer.display_name} ({customer.code})"),
            ("Customer tax ID", customer.tax_id or "—"), ("Invoice date", str(inv.invoice_date or "—")),
            ("Due date", str(inv.due_date or "—")), ("Currency", inv.currency)]
    lines = [[i.description, f"{i.quantity}", fmt(i.unit_price), f"{i.tax_rate_percent}%", fmt(i.line_total)] for i in inv.items]
    lines += [["", "", "", "Subtotal", fmt(inv.subtotal)], ["", "", "", "Tax", fmt(inv.tax_total)],
              ["", "", "", "Total", fmt(inv.total, inv.currency)], ["", "", "", "Balance due", fmt(balance, inv.currency)]]
    blocks = [_kv_table(rows), Spacer(1, 5 * mm),
              _lines_table(["Description", "Qty", "Unit price", "Tax", "Amount"], lines,
                           [80 * mm, 15 * mm, 27 * mm, 20 * mm, 28 * mm])]
    if inv.notes:
        ss = getSampleStyleSheet()
        blocks += [Spacer(1, 4 * mm), _p(inv.notes, ss["Normal"])]
    return _doc(f"Invoice {inv.number or '(draft)'}", company, blocks)
