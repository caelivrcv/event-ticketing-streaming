from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class OrganizationCreate(Input):
    name: str = Field(min_length=2, max_length=150)
    fee_bps: int = Field(default=500, ge=0, le=10000)


class UserCreate(Input):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    role: Literal["org_admin", "event_manager", "box_office", "entrance", "finance", "customer", "streaming"]
    organization_id: str


class VenueCreate(Input):
    organization_id: str
    name: str = Field(min_length=2, max_length=150)
    address: str = Field(default="", max_length=300)


class EventCreate(Input):
    organization_id: str
    venue_id: str | None = None
    title: str = Field(min_length=3, max_length=150)
    description: str = Field(default="", max_length=10000)
    kind: Literal["physical", "virtual", "hybrid"] = "physical"
    starts_at: AwareDatetime


class SessionCreate(Input):
    title: str = Field(min_length=2, max_length=150)
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class TypeCreate(Input):
    name: str = Field(min_length=2, max_length=100)
    price_cents: int = Field(ge=0, le=100000000)
    mode: Literal["reserved", "general"]
    section: str = Field(default="Main", min_length=1, max_length=30, pattern=r"^[\w -]+$")
    rows: int = Field(default=4, ge=1, le=26)
    seats_per_row: int = Field(default=8, ge=1, le=40)
    quantity: int = Field(default=100, ge=1, le=5000)
    accessible: bool = False


class Reserve(Input):
    unit_ids: list[str] = Field(default_factory=list, max_length=12)
    ticket_type_id: str | None = None
    quantity: int = Field(default=1, ge=1, le=12)


class Checkout(Input):
    reservation_id: str


class Confirm(Input):
    outcome: Literal["succeeded", "failed"] = "succeeded"


class ScanInput(Input):
    qr_token: str = Field(min_length=1, max_length=100)
    checkpoint: str = Field(default="Main entrance", min_length=1, max_length=80)
    scanned_at: AwareDatetime | None = None


class OfflineScan(ScanInput):
    scan_id: str = Field(min_length=8, max_length=128)
    scanned_at: AwareDatetime


class OfflineSync(Input):
    scans: list[OfflineScan] = Field(min_length=1, max_length=100)


class StreamState(Input):
    state: Literal["ready", "live", "ended"]


class CatalogSegment(Input):
    filename: str = Field(pattern=r"^[a-zA-Z0-9_-]+\.webm$", max_length=150)
    sequence: int = Field(ge=0)
    duration_ms: int = Field(gt=0, le=3600000)
