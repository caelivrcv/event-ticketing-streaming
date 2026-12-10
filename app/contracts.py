"""Stable mobile-facing contracts for critical transactional workflows."""

from typing import Literal
from pydantic import BaseModel, AwareDatetime


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HeldReservation(BaseModel):
    id: str
    status: Literal["held"]
    total_cents: int
    currency: Literal["USD"]
    expires_at: AwareDatetime
    unit_ids: list[str]


class IssuedTicket(BaseModel):
    id: str
    unit_id: str
    qr_token: str
    status: Literal["valid", "used", "cancelled"]


class PaymentSummary(BaseModel):
    id: str
    status: Literal["pending", "succeeded", "failed", "refunded"]


class OrderDetail(BaseModel):
    id: str
    event_id: str
    status: Literal["pending", "paid", "failed", "cancelled", "refunded"]
    total_cents: int
    fee_cents: int
    currency: Literal["USD"]
    expires_at: AwareDatetime
    payment: PaymentSummary
    tickets: list[IssuedTicket]


class ScanResult(BaseModel):
    id: str
    outcome: Literal["accepted", "duplicate", "cancelled", "invalid"]
    ticket_id: str | None
    received_at: AwareDatetime
    offline: bool


class PlaybackSession(BaseModel):
    id: str
    token: str
    expires_at: AwareDatetime
    manifest_url: str
