from datetime import datetime
from decimal import Decimal
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def generate_payment_receipt_pdf(
    *,
    receipt_number: str,
    payment_reference: str,
    paid_at: datetime,
    amount: Decimal,
    payment_method: str,
    status: str,
    owner_business_name: str,
    property_name: str,
    tenant_name: str,
    tenant_phone: str,
    allocations: list[tuple[str, Decimal]],
) -> bytes:
    """Render a clean PDF payment receipt using ReportLab and return raw PDF bytes."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 25 * mm

    pdf.setTitle(f"Rent Receipt {receipt_number}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(20 * mm, y, "PG CONNECT - RENT PAYMENT RECEIPT")
    y -= 10 * mm

    pdf.setFont("Helvetica", 11)
    lines = [
        f"Receipt Number: {receipt_number}",
        f"Payment Reference: {payment_reference}",
        f"Date (UTC): {paid_at.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status: {status}",
        "",
        f"PG Business: {owner_business_name}",
        f"Property: {property_name}",
        f"Tenant: {tenant_name} ({tenant_phone})",
        f"Payment Method: {payment_method}",
        f"Total Amount Paid: INR {amount:,.2f}",
        "",
        "Invoice Allocations:",
    ]
    for line in lines:
        pdf.drawString(20 * mm, y, line)
        y -= 6.5 * mm

    if not allocations:
        pdf.drawString(25 * mm, y, "- Unallocated credit")
        y -= 6.5 * mm
    else:
        for inv_no, alloc_amt in allocations:
            pdf.drawString(25 * mm, y, f"- Invoice {inv_no}: INR {alloc_amt:,.2f}")
            y -= 6.5 * mm

    y -= 8 * mm
    pdf.setFont("Helvetica-Oblique", 9)
    pdf.drawString(20 * mm, y, "This is a system-generated receipt from PG Connect.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
