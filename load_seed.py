"""Load the deterministic SeatDesk seed data into the database.

Usage: python load_seed.py
"""
import bcrypt

import models
import seed_data
from db import Base, SessionLocal, engine


def load():
    """Drop and recreate all tables, then insert the seed data."""
    data = seed_data.build()

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    password_hash = bcrypt.hashpw(
        data["demo_password"].encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")

    with SessionLocal() as session:
        session.add_all(
            models.User(id=u["id"], email=u["email"], password_hash=password_hash,
                        full_name=u["full_name"], role=u["role"])
            for u in data["users"]
        )
        session.flush()
        session.add_all(
            models.Route(id=r["id"], origin=r["origin"], destination=r["destination"],
                         distance_km=r["distance_km"])
            for r in data["routes"]
        )
        session.flush()
        session.add_all(
            models.Trip(id=t["id"], route_id=t["route_id"], operator=t["operator"],
                        departure_at=t["departure_at"], bus_type=t["bus_type"],
                        fare_inr=t["fare_inr"], total_seats=t["total_seats"])
            for t in data["trips"]
        )
        session.flush()
        session.add_all(
            models.Booking(id=b["id"], trip_id=b["trip_id"], passenger_id=b["passenger_id"],
                           seats=b["seats"], amount_inr=b["amount_inr"], status=b["status"],
                           created_at=b["created_at"])
            for b in data["bookings"]
        )
        session.flush()
        # Ledger rows carry no id in the seed data; the database assigns 1..102.
        session.add_all(
            models.Ledger(booking_id=l["booking_id"], entry_type=l["entry_type"],
                          amount_inr=l["amount_inr"])
            for l in data["ledger"]
        )
        session.commit()

    return {k: len(data[k]) for k in ("users", "routes", "trips", "bookings", "ledger")}


if __name__ == "__main__":
    counts = load()
    print(
        f"loaded: users={counts['users']} routes={counts['routes']} "
        f"trips={counts['trips']} bookings={counts['bookings']} "
        f"ledger={counts['ledger']}"
    )
