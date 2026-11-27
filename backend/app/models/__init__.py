from app.core.db import Base  # noqa: F401
from app.models.config import (Carrier, CarrierStatusMapping, ClaimPolicy, Country, Currency,  # noqa: F401
                               CustomsDocumentRequirement, DocumentType, IntegrationConfig, ReferenceCounter, Service,
                               ShipmentStatusDef, ShippingTerm, SystemSetting, TaxRate)
from app.models.crm import (Activity, ApprovalRequest, Customer, CustomerAddress, CustomerContact, Lead,  # noqa: F401
                            Quotation, QuotationItem, QuotationPackage, QuotationRevision, RateCard, RateCardRule,
                            Surcharge)
from app.models.finance import CreditNote, Invoice, InvoiceItem, Payment, PaymentAllocation, ShipmentCost  # noqa: F401
from app.models.identity import (AuthSession, PasswordResetToken, Permission, PortalInvitation,  # noqa: F401
                                 PortalMembership, PortalUser, Role, User)
from app.models.logistics import (Booking, BookingPackage, CustomsRecord, DeliveryRecord, Document,  # noqa: F401
                                  DocumentAccessLog, DocumentRequest, PickupTask, Shipment, ShipmentEvent,
                                  ShipmentException, ShipmentPackage)
from app.models.support import Claim, ClaimDecision, SupportTicket, TicketMessage  # noqa: F401
from app.models.system import AuditLog, JobRun, Notification, NotificationDeliveryLog, NotificationTemplate  # noqa: F401
