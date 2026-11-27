"""Permission catalogue and default role matrix.

Permissions are stored in the database (seeded from this catalogue) so roles can
be edited by a super administrator without code changes. This module is the
source of truth for *which permission codes exist*; the database is the source
of truth for *which role has which permission*.
"""
from __future__ import annotations

PERMISSIONS: dict[str, str] = {
    # Dashboards
    "dashboard.management": "View the management dashboard",
    "dashboard.operations": "View the operations dashboard",
    "dashboard.sales": "View the sales dashboard",
    "dashboard.finance": "View the finance dashboard",
    # Customers
    "customers.view": "View customer accounts",
    "customers.manage": "Create and edit customer accounts",
    "customers.view_sensitive": "View credit limits, tax IDs and internal notes",
    "customers.export": "Export customer data",
    "portal_users.manage": "Invite and manage customer portal users",
    # Sales
    "leads.view": "View enquiries",
    "leads.manage": "Create, assign and update enquiries",
    "quotations.view": "View quotations",
    "quotations.manage": "Create and edit quotations",
    "quotations.approve_discount": "Approve exceptional quotation discounts",
    "quotations.view_margin": "View internal cost and margin on quotations",
    "ratecards.view": "View rate cards and surcharges",
    "ratecards.manage": "Edit rate cards and surcharges",
    # Operations
    "bookings.view": "View bookings",
    "bookings.manage": "Create, confirm, amend and cancel bookings",
    "shipments.view": "View shipments",
    "shipments.manage": "Edit shipment records",
    "shipments.update_status": "Record shipment tracking events",
    "pickups.view": "View all pickup tasks",
    "pickups.manage": "Schedule and assign pickups",
    "tasks.field": "Field agent: view and update only assigned pickups/deliveries",
    "exceptions.view": "View the exception queue",
    "exceptions.manage": "Assign and resolve exceptions",
    "customs.view": "View customs records",
    "customs.manage": "Update customs workflow and duty records",
    "documents.view": "View and download non-sensitive shipment documents",
    "documents.view_sensitive": "View sensitive documents (ID, signatures, POD photos)",
    "documents.upload": "Upload shipment documents",
    "documents.review": "Approve or reject documents and request documents",
    "delivery.manage": "Record delivery attempts and proof of delivery",
    "carriers.view": "View carriers and partners",
    "carriers.manage": "Manage carriers, mappings and integrations",
    # Finance
    "invoices.view": "View invoices",
    "invoices.manage": "Create, issue and void invoices",
    "payments.view": "View payments",
    "payments.manage": "Record and allocate payments",
    "payments.reconcile": "Reconcile payments",
    "credit.manage": "Manage credit limits, terms and holds; issue credit notes",
    "costs.view": "View shipment costs and contribution margin",
    "costs.manage": "Record shipment costs",
    # Support
    "tickets.view": "View support tickets",
    "tickets.manage": "Create and update support tickets",
    "claims.view": "View claims",
    "claims.manage": "Investigate claims and propose decisions",
    "claims.approve": "Approve claim compensation",
    # Reports
    "reports.operations": "Operational reports",
    "reports.sales": "Sales reports",
    "reports.finance": "Financial reports",
    "reports.export": "Export reports",
    # Notifications
    "notifications.view": "View notification log",
    "notifications.send": "Send manual customer notifications",
    "notifications.approve": "Approve notifications held for review",
    "notifications.manage_templates": "Edit notification templates",
    # Administration
    "users.view": "View internal users",
    "users.manage": "Create, suspend and edit internal users",
    "roles.manage": "Edit roles and permissions",
    "settings.view": "View system configuration",
    "settings.manage": "Change system configuration",
    "audit.view": "View audit logs",
    "assistant.use": "Use the AI operations assistant (read-only tools)",
}

_ALL = set(PERMISSIONS)

DEFAULT_ROLES: dict[str, tuple[str, str, set[str]]] = {
    "super_admin": ("Super Administrator", "Full system access", _ALL),
    "management": (
        "Management",
        "Executive dashboards, reports and approvals",
        {p for p in _ALL if p.endswith(".view") or p.startswith("dashboard.") or p.startswith("reports.")}
        | {"customers.view_sensitive", "quotations.approve_discount", "quotations.view_margin", "claims.approve",
           "notifications.approve", "documents.view_sensitive", "audit.view", "assistant.use", "customers.export"},
    ),
    "sales": (
        "Sales",
        "Enquiries, customers, quotations and bookings",
        {"dashboard.sales", "customers.view", "customers.manage", "leads.view", "leads.manage", "quotations.view",
         "quotations.manage", "ratecards.view", "bookings.view", "bookings.manage", "shipments.view", "documents.view",
         "documents.upload", "tickets.view", "reports.sales", "carriers.view", "portal_users.manage", "assistant.use"},
    ),
    "operations": (
        "Operations",
        "Bookings, pickups, tracking, customs and delivery",
        {"dashboard.operations", "customers.view", "bookings.view", "bookings.manage", "shipments.view",
         "shipments.manage", "shipments.update_status", "pickups.view", "pickups.manage", "exceptions.view",
         "exceptions.manage", "customs.view", "customs.manage", "documents.view", "documents.upload",
         "documents.review", "documents.view_sensitive", "delivery.manage", "carriers.view", "tickets.view",
         "claims.view", "reports.operations", "notifications.view", "quotations.view", "assistant.use"},
    ),
    "finance": (
        "Finance",
        "Invoices, payments, credit and costs",
        {"dashboard.finance", "customers.view", "customers.view_sensitive", "invoices.view", "invoices.manage",
         "payments.view", "payments.manage", "payments.reconcile", "credit.manage", "costs.view", "costs.manage",
         "shipments.view", "bookings.view", "quotations.view", "quotations.view_margin", "reports.finance",
         "reports.export", "claims.view", "carriers.view", "documents.view", "assistant.use"},
    ),
    "support": (
        "Customer Support",
        "Tickets, claims intake and customer communication",
        {"customers.view", "shipments.view", "bookings.view", "tickets.view", "tickets.manage", "claims.view",
         "claims.manage", "documents.view", "documents.upload", "exceptions.view", "notifications.view",
         "notifications.send", "customs.view", "invoices.view", "assistant.use"},
    ),
    "field_agent": (
        "Pickup / Delivery Agent",
        "Assigned pickup and delivery tasks only",
        {"tasks.field"},
    ),
}


def validate_catalogue() -> None:
    for code, (_, _, perms) in DEFAULT_ROLES.items():
        unknown = perms - _ALL
        if unknown:
            raise RuntimeError(f"Role {code} references unknown permissions: {unknown}")
