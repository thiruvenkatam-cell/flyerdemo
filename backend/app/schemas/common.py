from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


def _upper(v: str) -> str:
    return v.upper()


CountryCode = Annotated[str, StringConstraints(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"), AfterValidator(_upper)]
CurrencyCode = Annotated[str, StringConstraints(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$"), AfterValidator(_upper)]
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
SignedMoney = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]
Weight = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)]
Dimension = Annotated[Decimal, Field(gt=0, le=1000, max_digits=8, decimal_places=2)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OptText = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=200)]
LongText = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=5000)]

_PHONE = re.compile(r"^\+?[0-9 ()\-]{6,25}$")


def _phone(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    if not _PHONE.match(v):
        raise ValueError("Enter a valid phone number (digits, spaces, +, -, parentheses)")
    return v.strip()


Phone = Annotated[str | None, AfterValidator(_phone)]


class Address(BaseModel):
    line1: ShortText
    line2: OptText = None
    city: ShortText
    state: OptText = None
    postal_code: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=20)] = None
    country_code: CountryCode


class Party(BaseModel):
    """Sender / consignee details stored with bookings and shipments."""

    name: ShortText
    company: OptText = None
    email: EmailStr | None = None
    phone: Phone = None
    tax_id: Annotated[str | None, StringConstraints(max_length=50)] = None
    address: Address


class PackageIn(BaseModel):
    quantity: int = Field(default=1, ge=1, le=999)
    length_cm: Dimension
    width_cm: Dimension
    height_cm: Dimension
    weight_kg: Weight
    description: OptText = None


class PackageOut(ORM):
    quantity: int = 1
    length_cm: Decimal
    width_cm: Decimal
    height_cm: Decimal
    weight_kg: Decimal
    description: str | None = None


class Message(BaseModel):
    message: str
