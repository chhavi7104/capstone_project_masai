"""SeatDesk API application."""
import logging
import time
from datetime import datetime, timedelta

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from algo import merge_sorted
from advisory_search import search_advisories
from config import CORS_ORIGIN, DESK_NOW
from db import get_db
from llm_client import LLMError, extract_trip_query
from models import Booking, Ledger, Route, Trip, User
from schemas import (
    AdvisoryHit, AISearchOut, AISearchRequest, BookingCreate, BookingOut, BookingPage,
    CancelOut, HealthOut, LoginRequest, OperatorSummary, RegisterRequest, ReleaseStaleOut,
    StatusUpdate, TimetableItem, TokenResponse, TripOut, TripPage, UserOut,
)
from security import (
    create_access_token, get_current_user, hash_password, require_roles, verify_password,
)

app = FastAPI(title="SeatDesk API")

logger = logging.getLogger("seatdesk.requests")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

SEAT_HOLDING_STATUSES = ("held", "confirmed", "boarded", "completed")
NOTIFICATIONS_FILE = "notifications.log"
FMT = "%Y-%m-%d %H:%M:%S"
ALLOWED_MOVES = {"boarded": "confirmed", "completed": "boarded"}
HOLD_MINUTES = 15


def hours_until(departure_at, now):
    return (datetime.strptime(departure_at, FMT) - datetime.strptime(now, FMT)).total_seconds() / 3600


@app.get("/health", response_model=HealthOut)
def health():
    return {"status": "ok"}


# ---------- Trips ----------

def _trip_select():
    booked_seats = (
        select(func.coalesce(func.sum(Booking.seats), 0))
        .where(Booking.trip_id == Trip.id, Booking.status.in_(SEAT_HOLDING_STATUSES))
        .scalar_subquery()
    )
    return (
        select(
            Trip.id, Route.origin, Route.destination, Trip.operator, Trip.departure_at,
            Trip.bus_type, Trip.fare_inr, (Trip.total_seats - booked_seats).label("seats_left"),
        )
        .join(Route, Route.id == Trip.route_id)
    )


def _to_trip_out(row) -> TripOut:
    return TripOut(
        id=row.id, origin=row.origin, destination=row.destination, operator=row.operator,
        departure_at=row.departure_at, bus_type=row.bus_type, fare_inr=row.fare_inr,
        seats_left=row.seats_left,
    )


def _trip_conditions(origin, destination, bus_type, max_fare):
    conditions = [Trip.departure_at >= DESK_NOW]
    if origin is not None:
        conditions.append(func.lower(Route.origin) == origin.lower())
    if destination is not None:
        conditions.append(func.lower(Route.destination) == destination.lower())
    if bus_type is not None:
        conditions.append(func.lower(Trip.bus_type) == bus_type.lower())
    if max_fare is not None:
        conditions.append(Trip.fare_inr <= max_fare)
    return conditions


@app.get("/trips", response_model=TripPage)
def list_trips(
    origin: str | None = None,
    destination: str | None = None,
    bus_type: str | None = None,
    max_fare: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    conditions = _trip_conditions(origin, destination, bus_type, max_fare)
    total = db.scalar(
        select(func.count()).select_from(Trip).join(Route, Route.id == Trip.route_id).where(*conditions)
    )
    rows = db.execute(
        _trip_select().where(*conditions).order_by(Trip.id).offset((page - 1) * limit).limit(limit)
    ).all()
    return TripPage(items=[_to_trip_out(r) for r in rows], total=total, page=page, limit=limit)


@app.get("/trips/{trip_id}", response_model=TripOut)
def get_trip(trip_id: int, db: Session = Depends(get_db)):
    row = db.execute(_trip_select().where(Trip.id == trip_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return _to_trip_out(row)


# ---------- Bookings ----------

def write_notification(booking_id: int, passenger_id: int, trip_id: int, seats: int) -> None:
    with open(NOTIFICATIONS_FILE, "a", encoding="utf-8") as f:
        f.write(f"booking {booking_id}: passenger {passenger_id} held {seats} seat(s) on trip {trip_id}\n")


@app.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(
    body: BookingCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_roles("passenger")),
    db: Session = Depends(get_db),
):
    trip = db.execute(_trip_select().where(Trip.id == body.trip_id)).first()
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    if trip.departure_at < DESK_NOW:
        raise HTTPException(status_code=400, detail="Trip has already departed")
    if body.seats > trip.seats_left:
        raise HTTPException(status_code=400, detail=f"Only {trip.seats_left} seats left on this trip")

    booking = Booking(
        trip_id=trip.id, passenger_id=user.id, seats=body.seats,
        amount_inr=body.seats * trip.fare_inr, status="held", created_at=DESK_NOW,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    background_tasks.add_task(
        write_notification, booking.id, booking.passenger_id, booking.trip_id, booking.seats
    )
    return booking


@app.get("/bookings", response_model=BookingPage)
def list_bookings(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    user: User = Depends(require_roles("passenger", "operator")),
    db: Session = Depends(get_db),
):
    conditions = []
    if user.role == "passenger":
        conditions.append(Booking.passenger_id == user.id)
    if status_filter is not None:
        conditions.append(Booking.status == status_filter)
    total = db.scalar(select(func.count()).select_from(Booking).where(*conditions))
    items = db.scalars(
        select(Booking).where(*conditions).order_by(Booking.id).offset((page - 1) * limit).limit(limit)
    ).all()
    return BookingPage(items=items, total=total, page=page, limit=limit)


def _get_owned_booking(db: Session, booking_id: int, user: User) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.passenger_id != user.id:
        raise HTTPException(status_code=403, detail="This is not your booking")
    return booking


@app.post("/bookings/{booking_id}/pay", response_model=BookingOut)
def pay_booking(booking_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    booking = _get_owned_booking(db, booking_id, user)
    if booking.status != "held":
        raise HTTPException(status_code=400, detail="Only a held booking can be paid")
    booking.status = "confirmed"
    db.add(Ledger(booking_id=booking.id, entry_type="charge", amount_inr=booking.amount_inr))
    db.commit()
    db.refresh(booking)
    return booking


@app.post("/bookings/{booking_id}/cancel", response_model=CancelOut)
def cancel_booking(booking_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    booking = _get_owned_booking(db, booking_id, user)
    if booking.status not in ("held", "confirmed"):
        raise HTTPException(status_code=400, detail="Only a held or confirmed booking can be cancelled")
    refund = 0
    if booking.status == "confirmed":
        h = hours_until(booking.trip.departure_at, DESK_NOW)
        pct = 90 if h >= 24 else (50 if h >= 12 else 0)
        refund = booking.amount_inr * pct // 100
        if refund > 0:
            db.add(Ledger(booking_id=booking.id, entry_type="refund", amount_inr=refund))
    booking.status = "cancelled"
    db.commit()
    return CancelOut(id=booking.id, status="cancelled", refund_inr=refund)


@app.patch("/bookings/{booking_id}/status", response_model=BookingOut)
def update_booking_status(
    booking_id: int,
    body: StatusUpdate,
    user: User = Depends(require_roles("operator", "conductor")),
    db: Session = Depends(get_db),
):
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status != ALLOWED_MOVES[body.status]:
        raise HTTPException(status_code=400, detail=f"Cannot move a {booking.status} booking to {body.status}")
    booking.status = body.status
    db.commit()
    db.refresh(booking)
    return booking


# ---------- Operator desk ----------

@app.get("/operator/summary", response_model=OperatorSummary)
def operator_summary(user: User = Depends(require_roles("operator")), db: Session = Depends(get_db)):
    charges = db.scalar(select(func.coalesce(func.sum(Ledger.amount_inr), 0)).where(Ledger.entry_type == "charge"))
    refunds = db.scalar(select(func.coalesce(func.sum(Ledger.amount_inr), 0)).where(Ledger.entry_type == "refund"))
    status_rows = db.execute(select(Booking.status, func.count(Booking.id)).group_by(Booking.status)).all()
    seats_total = func.sum(Booking.seats)
    busiest = db.execute(
        select(Route.id, Route.origin, Route.destination, seats_total.label("seats"))
        .select_from(Booking)
        .join(Trip, Trip.id == Booking.trip_id)
        .join(Route, Route.id == Trip.route_id)
        .where(Booking.status != "cancelled")
        .group_by(Route.id, Route.origin, Route.destination)
        .order_by(seats_total.desc(), Route.id.asc())
        .limit(1)
    ).first()
    return OperatorSummary(
        revenue_inr=charges - refunds,
        bookings_by_status={s: n for s, n in status_rows},
        busiest_route=f"{busiest.origin} to {busiest.destination}" if busiest else None,
        busiest_route_seats=busiest.seats if busiest else 0,
    )


@app.post("/operator/release-stale-holds", response_model=ReleaseStaleOut)
def release_stale_holds(user: User = Depends(require_roles("operator")), db: Session = Depends(get_db)):
    cutoff = (datetime.strptime(DESK_NOW, FMT) - timedelta(minutes=HOLD_MINUTES)).strftime(FMT)
    stale = db.scalars(
        select(Booking).where(Booking.status == "held", Booking.created_at < cutoff).order_by(Booking.id)
    ).all()
    for booking in stale:
        booking.status = "cancelled"
    db.commit()
    return ReleaseStaleOut(released=len(stale), booking_ids=[b.id for b in stale])


# ---------- Part C ----------

@app.get("/routes/{route_id}/timetable", response_model=list[TimetableItem])
def route_timetable(
    route_id: int,
    operator_a: str = Query(...),
    operator_b: str = Query(...),
    db: Session = Depends(get_db),
):
    if db.get(Route, route_id) is None:
        raise HTTPException(status_code=404, detail="Route not found")

    def operator_trips(operator: str) -> list[dict]:
        rows = db.execute(
            select(Trip.id, Trip.operator, Trip.departure_at)
            .where(Trip.route_id == route_id, Trip.operator == operator, Trip.departure_at >= DESK_NOW)
            .order_by(Trip.departure_at, Trip.id)
        ).all()
        return [{"trip_id": r.id, "operator": r.operator, "departure_at": r.departure_at} for r in rows]

    return merge_sorted(operator_trips(operator_a), operator_trips(operator_b),
                        key=lambda item: item["departure_at"])


@app.post("/ai/search", response_model=AISearchOut)
def ai_search(body: AISearchRequest, db: Session = Depends(get_db)):
    try:
        parsed = extract_trip_query(body.query)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    conditions = _trip_conditions(parsed.origin, parsed.destination, parsed.bus_type, parsed.max_fare_inr)
    total = db.scalar(
        select(func.count()).select_from(Trip).join(Route, Route.id == Trip.route_id).where(*conditions)
    )
    rows = db.execute(_trip_select().where(*conditions).order_by(Trip.id).limit(5)).all()
    return AISearchOut(parsed=parsed, total=total, trips=[_to_trip_out(r) for r in rows])


@app.get("/advisories/search", response_model=list[AdvisoryHit])
def advisories_search(q: str = Query(..., min_length=3), top_k: int = Query(default=3, ge=1, le=8)):
    return search_advisories(q, top_k)


# ---------- Authentication ----------

@app.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)) is not None:
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(email=body.email, password_hash=hash_password(body.password),
                full_name=body.full_name, role="passenger")
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Email already registered")
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id, user.role))


@app.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return TokenResponse(access_token=create_access_token(user.id, user.role))


@app.get("/auth/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


# ---------- Middleware ----------

@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Process-Time"] = f"{elapsed_ms:.2f}ms"
    logger.info("%s %s -> %s in %.2fms", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


app.add_middleware(CORSMiddleware, allow_origins=[CORS_ORIGIN], allow_methods=["*"], allow_headers=["*"])
