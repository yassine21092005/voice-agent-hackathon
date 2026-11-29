from typing import Literal
from pydantic import Field
from .base import Input, Schema


class ContactClaim(Input):
    key: str = Field(min_length=1, max_length=100)
    client_id: str
    product_id: str
    minute: int = Field(ge=0, le=1439)
    per_lot: int = Field(ge=1, le=60)
    per_day: int = Field(ge=1, le=120)


class ContactResult(Input):
    key: str
    outcome: Literal["sold", "declined", "callback", "no_answer", "opposition", "mauvais numéro", "error", "skipped"]


class Eligibility(Schema):
    allowed: bool
    reason: str


class Option(Schema):
    qty: float
    price: float
    total: float
    discount: float


class Prospect(Schema):
    client_id: str
    name: str
    orders: int
    options: list[Option]


class RehearsalPlan(Schema):
    product: str
    unit: str
    cost: float
    at_risk: float
    expires_at: str | None
    buyers: list[Prospect]
