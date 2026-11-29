from typing import Literal
from pydantic import Field, model_validator
from .base import WireModel

Profile = Literal["libre", "enthousiaste", "négociateur", "pressé", "méfiant", "fidèle", "malentendant"]


class Ticket(WireModel):
    ticket: str


class AudioState(WireModel):
    key: str
    status: Literal["absent", "queued", "working", "ready", "failed"]
    progress: int
    offsets: list[float] | None = None
    duration: float | None = None
    message: str | None = None


class Setup(WireModel):
    product_id: str = Field(min_length=1, max_length=80)
    ceiling: float = Field(default=15, ge=0, le=40)
    opening: float = Field(default=0, ge=0, le=40)
    markup: float = Field(default=3, ge=3, le=50)
    limit: int = Field(default=12, ge=1, le=60)
    seed: int = Field(default=17, ge=0, le=1000000)
    persona: Literal["chaleureuse", "posée"] = "chaleureuse"
    profile: Profile = "libre"
    difficulty: Literal["standard", "difficile"] = "standard"
    api_cost: float = Field(default=0.04, ge=0, le=10)
    phone_cost: float = Field(default=0.02, ge=0, le=10)

    @model_validator(mode="after")
    def check_range(self):
        if self.opening > self.ceiling:
            raise ValueError("La remise de départ dépasse le plafond.")
        return self


class Offer(WireModel):
    qty: float
    price: float
    total: float
    discount: float


class Moment(WireModel):
    who: Literal["agent", "client"]
    text: str
    tag: str = ""


class Sample(WireModel):
    id: str
    product: str
    unit: str
    profile: str
    outcome: str = "en cours"
    offer: Offer
    lines: list[Moment] = Field(default_factory=list)
    duration_s: int = 0
    seed: int = 0
    tips: list[str] = Field(default_factory=list)
    score: int | None = None
    evidence: list[str] = Field(default_factory=list)
    guardrails_ok: bool = True


class Forecast(WireModel):
    calls: list[Sample]
    revenue: float
    margin: float
    recovered_qty: float
    avoided_cost: float
    api_cost: float
    phone_cost: float
    net: float
    roi: float
    interval: list[float]
    unit: str
