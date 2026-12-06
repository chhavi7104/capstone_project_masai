"""Pydantic v2 request and response schemas for the SeatDesk API."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("password must be at most 72 bytes")
        return value


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str


class TripOut(BaseModel):
    id: int
    origin: str
    destination: str
    operator: str
    departure_at: str
    bus_type: str
    fare_inr: int
    seats_left: int


class TripPage(BaseModel):
    items: list[TripOut]
    total: int
    page: int
    limit: int


class BookingCreate(BaseModel):
    trip_id: int
    seats: int = Field(ge=1, le=6)


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trip_id: int
    passenger_id: int
    seats: int
    amount_inr: int
    status: str
    created_at: str


class BookingPage(BaseModel):
    items: list[BookingOut]
    total: int
    page: int
    limit: int


class StatusUpdate(BaseModel):
    status: Literal["boarded", "completed"]


class CancelOut(BaseModel):
    id: int
    status: str
    refund_inr: int


class OperatorSummary(BaseModel):
    revenue_inr: int
    bookings_by_status: dict[str, int]
    busiest_route: str | None
    busiest_route_seats: int


class ReleaseStaleOut(BaseModel):
    released: int
    booking_ids: list[int]


class HealthOut(BaseModel):
    status: str


class TripQuery(BaseModel):
    origin: str | None = None
    destination: str | None = None
    max_fare_inr: int | None = None
    bus_type: str | None = None


class AISearchRequest(BaseModel):
    query: str = Field(min_length=1)


class AISearchOut(BaseModel):
    parsed: TripQuery
    total: int
    trips: list[TripOut]


class TimetableItem(BaseModel):
    trip_id: int
    operator: str
    departure_at: str


class AdvisoryHit(BaseModel):
    id: int
    title: str
    score: float
