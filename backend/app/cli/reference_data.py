"""Reference/configuration data required for the system to operate.

This is *configuration*, not business data: safe to apply in production and
idempotent (existing rows are left as the business has configured them, except
the permission catalogue and system roles, which are synchronised).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from app.models import Country, Currency, DocumentType, NotificationTemplate, Permission, Role, ShipmentStatusDef, ShippingTerm

COUNTRIES = [
    ("IN", "India", True, True), ("LK", "Sri Lanka", False, True), ("AE", "United Arab Emirates", False, True),
    ("SG", "Singapore", False, True), ("MY", "Malaysia", False, True), ("GB", "United Kingdom", False, True),
    ("US", "United States", False, True), ("CA", "Canada", False, True), ("AU", "Australia", False, True),
    ("NZ", "New Zealand", False, True), ("DE", "Germany", False, True), ("FR", "France", False, True),
    ("NL", "Netherlands", False, True), ("IT", "Italy", False, True), ("SA", "Saudi Arabia", False, True),
    ("QA", "Qatar", False, True), ("OM", "Oman", False, True), ("KW", "Kuwait", False, True), ("BH", "Bahrain", False, True),
    ("MV", "Maldives", False, True), ("NP", "Nepal", False, True), ("BD", "Bangladesh", False, True),
    ("HK", "Hong Kong", False, True), ("JP", "Japan", False, True), ("CN", "China", False, True),
]
CURRENCIES = [("INR", "Indian Rupee"), ("LKR", "Sri Lankan Rupee"), ("USD", "US Dollar"), ("EUR", "Euro"), ("GBP", "Pound Sterling"),
              ("AED", "UAE Dirham"), ("SGD", "Singapore Dollar"), ("AUD", "Australian Dollar"), ("CAD", "Canadian Dollar"),
              ("MYR", "Malaysian Ringgit")]

# code, label, customer label, category, order, terminal, exception, customer_visible, notify_event
STATUSES = [
    ("booking_confirmed", "Booking Confirmed", "Booking confirmed", "pre_transit", 10, False, False, True, None),
    ("pickup_scheduled", "Pickup Scheduled", "Pickup scheduled", "pre_transit", 20, False, False, True, "pickup_scheduled"),
    ("picked_up", "Picked Up", "Collected", "in_transit", 30, False, False, True, "shipment_collected"),
    ("received_origin_facility", "Received at Origin Facility", "At origin facility", "in_transit", 40, False, False, True, None),
    ("processing_origin", "Processing at Origin", "Processing at origin", "in_transit", 50, False, False, True, None),
    ("dispatched", "Dispatched", "Dispatched", "in_transit", 60, False, False, True, "shipment_dispatched"),
    ("in_transit", "In Transit", "In transit", "in_transit", 70, False, False, True, None),
    ("arrived_destination_facility", "Arrived at Destination Facility", "Arrived in destination country", "in_transit", 80, False, False, True, None),
    ("customs_clearance_required", "Customs Clearance Required", "Customs clearance in progress", "customs", 90, False, False, True, "customs_clearance_required"),
    ("customs_hold", "Customs Hold", "Held by customs", "customs", 100, False, True, True, None),
    ("customs_cleared", "Customs Cleared", "Cleared customs", "customs", 110, False, False, True, None),
    ("out_for_delivery", "Out for Delivery", "Out for delivery", "delivery", 120, False, False, True, "out_for_delivery"),
    ("delivery_attempted", "Delivery Attempted", "Delivery attempted", "delivery", 130, False, True, True, None),
    ("delivered", "Delivered", "Delivered", "terminal", 140, True, False, True, "delivered"),
    ("delivery_exception", "Delivery Exception", "Delivery issue — we are working on it", "exception", 150, False, True, True, None),
    ("return_in_progress", "Return in Progress", "Being returned to sender", "exception", 160, False, True, True, None),
    ("returned", "Returned", "Returned to sender", "terminal", 170, True, False, True, None),
    ("cancelled", "Cancelled", "Cancelled", "terminal", 180, True, False, True, None),
]

# code, name, sensitive, customer_uploadable, customer_visible, retention_days
DOCUMENT_TYPES = [
    ("commercial_invoice", "Commercial invoice", False, True, True, 2555),
    ("packing_list", "Packing list", False, True, True, 2555),
    ("customs_declaration", "Customs declaration", False, True, True, 2555),
    ("shipping_label", "Shipping label", False, False, True, 365),
    ("id_document", "Identity document (where legally required)", True, True, False, 365),
    ("authorization_letter", "Authorisation letter", True, True, False, 1095),
    ("import_export_permit", "Import / export permit", False, True, True, 2555),
    ("proof_of_pickup", "Proof of pickup", False, False, True, 1095),
    ("proof_of_delivery", "Proof of delivery photo", True, False, True, 1095),
    ("delivery_signature", "Delivery signature", True, False, True, 1095),
    ("damage_evidence", "Damage evidence", False, True, True, 1095),
    ("claim_attachment", "Claim attachment", False, True, True, 1095),
    ("other", "Other", False, True, False, 1095),
]

SHIPPING_TERMS = [
    ("DAP", "Delivered at Place", "consignee", "consignee",
     "Import duties and taxes are payable by the consignee at destination. [Wording subject to company approval]"),
    ("DDU", "Delivered Duty Unpaid", "consignee", "consignee",
     "Duties and taxes are not included and are payable by the consignee at destination. [Wording subject to company approval]"),
    ("DDP", "Delivered Duty Paid", "shipper", "shipper",
     "Duties and taxes will be billed to the shipper. [Wording subject to company approval]"),
]

TEMPLATES = {
    "booking_confirmed": ("Booking ${booking_ref} confirmed",
                          "Dear ${customer_name},\n\nYour booking ${booking_ref} is confirmed. Shipment ${shipment_ref} to ${destination}.\n"
                          "Track it with number ${tracking_number}.\n\nFlyer Worldwide Express"),
    "pickup_scheduled": ("Pickup scheduled for ${shipment_ref}", "Dear ${customer_name},\n\nA pickup has been scheduled for shipment ${shipment_ref} (tracking ${tracking_number}).\n\nFlyer Worldwide Express"),
    "shipment_collected": ("Shipment ${shipment_ref} collected", "Dear ${customer_name},\n\nWe have collected shipment ${shipment_ref}. Tracking number: ${tracking_number}.\n\nFlyer Worldwide Express"),
    "shipment_dispatched": ("Shipment ${shipment_ref} dispatched", "Dear ${customer_name},\n\nShipment ${shipment_ref} has been dispatched to ${destination}.\n\nFlyer Worldwide Express"),
    "customs_documents_missing": ("Documents needed for ${shipment_ref}",
                                  "Dear ${customer_name},\n\nTo clear customs for shipment ${shipment_ref} we need: ${document}.\n${message}\n"
                                  "Please upload it in the customer portal by ${due_date}.\n\nFlyer Worldwide Express"),
    "customs_clearance_required": ("Customs clearance for ${shipment_ref}", "Dear ${customer_name},\n\nShipment ${shipment_ref} is going through customs clearance at destination.\n\nFlyer Worldwide Express"),
    "delivery_estimate_exceeded": ("Update on shipment ${shipment_ref}",
                                   "Dear ${customer_name},\n\nShipment ${shipment_ref} is taking longer than estimated. We are following up and will update you.\n\nFlyer Worldwide Express"),
    "out_for_delivery": ("${shipment_ref} is out for delivery", "Dear ${customer_name},\n\nShipment ${shipment_ref} is out for delivery.\n\nFlyer Worldwide Express"),
    "delivered": ("${shipment_ref} delivered", "Dear ${customer_name},\n\nShipment ${shipment_ref} has been delivered.\n\nFlyer Worldwide Express"),
    "invoice_issued": ("Invoice ${invoice_number}", "Dear ${customer_name},\n\nInvoice ${invoice_number} for ${total} has been issued, due ${due_date}.\n\nFlyer Worldwide Express"),
    "payment_overdue": ("Payment reminder: ${invoice_number}", "Dear ${customer_name},\n\nOur records show a balance of ${balance} on invoice ${invoice_number}, due ${due_date}. "
                        "If you have already paid, please ignore this message.\n\nFlyer Worldwide Express"),
    "claim_updated": ("Claim ${claim_ref} update", "Dear ${customer_name},\n\nYour claim ${claim_ref} is now: ${status}. Details are in the customer portal.\n\nFlyer Worldwide Express"),
    "ticket_response": ("Re: ${subject} [${ticket_ref}]", "Dear ${customer_name},\n\nWe have replied to your request ${ticket_ref}. Please see the customer portal.\n\nFlyer Worldwide Express"),
    "quotation_sent": ("Quotation ${quote_ref}", "Dear ${customer_name},\n\nYour quotation ${quote_ref} for ${total} is ready in the customer portal (valid until ${valid_until}).\n\nFlyer Worldwide Express"),
}


def sync_reference_data(db: Session) -> dict:
    counts = {}
    existing = {p.code: p for p in db.execute(select(Permission)).scalars()}
    for code, desc in PERMISSIONS.items():
        if code in existing:
            existing[code].description = desc
        else:
            db.add(Permission(code=code, description=desc))
    db.flush()
    perms = {p.code: p for p in db.execute(select(Permission)).scalars()}
    for code, (name, desc, plist) in DEFAULT_ROLES.items():
        role = db.execute(select(Role).where(Role.code == code)).scalar_one_or_none()
        if role is None:
            db.add(Role(code=code, name=name, description=desc, is_system=True, permissions=[perms[p] for p in sorted(plist)]))
        elif code == "super_admin":
            role.permissions = list(perms.values())  # super admin always has everything
    counts["roles"] = len(DEFAULT_ROLES)

    def upsert_missing(model, key, rows, build):
        n = 0
        have = {getattr(o, key) for o in db.execute(select(model)).scalars()}
        for r in rows:
            if r[0] not in have:
                db.add(build(r))
                n += 1
        return n

    counts["countries"] = upsert_missing(Country, "code", COUNTRIES, lambda r: Country(code=r[0], name=r[1], is_origin=r[2], is_destination=r[3]))
    counts["currencies"] = upsert_missing(Currency, "code", CURRENCIES, lambda r: Currency(code=r[0], name=r[1]))
    counts["statuses"] = upsert_missing(ShipmentStatusDef, "code", STATUSES, lambda r: ShipmentStatusDef(
        code=r[0], label=r[1], customer_label=r[2], category=r[3], sort_order=r[4], is_terminal=r[5], is_exception=r[6],
        customer_visible=r[7], notify_event=r[8]))
    counts["document_types"] = upsert_missing(DocumentType, "code", DOCUMENT_TYPES, lambda r: DocumentType(
        code=r[0], name=r[1], is_sensitive=r[2], customer_uploadable=r[3], customer_visible=r[4], retention_days=r[5]))
    counts["shipping_terms"] = upsert_missing(ShippingTerm, "code", SHIPPING_TERMS, lambda r: ShippingTerm(
        code=r[0], name=r[1], duties_payer=r[2], taxes_payer=r[3], customer_wording=r[4]))
    have_t = {t.event for t in db.execute(select(NotificationTemplate)).scalars()}
    n = 0
    for ev, (subj, body) in TEMPLATES.items():
        if ev not in have_t:
            db.add(NotificationTemplate(event=ev, channel="email", subject=subj, body=body))
            n += 1
    counts["templates"] = n
    db.commit()
    return counts
