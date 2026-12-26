"""All database reads and writes (CRUD) for ORVEXA."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from database.db import DatabaseError, get_connection, init_db
from database.models import EDITABLE_TRIP_FIELDS
from utils.helpers import now_iso, parse_date, split_list
from utils.validators import TRIP_STATUSES


def _row(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row else None


class TripRepository:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path
        init_db(db_path)

    # ------------------------------------------------------------------ trips
    def create_trip(self, trip: dict, title: str | None = None, status: str = "Draft") -> int:
        for key in ("start_location", "destination", "departure_date", "return_date"):
            if not str(trip.get(key, "")).strip():
                raise ValueError(f"Cannot save trip: '{key}' is required.")
        dep, ret = parse_date(trip["departure_date"]), parse_date(trip["return_date"])
        if not dep or not ret or ret < dep:
            raise ValueError("Cannot save trip: invalid travel dates.")
        if status not in TRIP_STATUSES:
            raise ValueError(f"Invalid status '{status}'.")
        adults, children = int(trip.get("adults", 1)), int(trip.get("children", 0))
        if adults < 1 or children < 0:
            raise ValueError("Cannot save trip: invalid traveller counts.")
        budget = float(trip.get("budget") or 0)
        if budget < 0:
            raise ValueError("Cannot save trip: budget cannot be negative.")
        now = now_iso()
        title = title or trip.get("title") or f"{trip['destination']} trip ({dep:%d %b %Y})"
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """INSERT INTO trips (title,start_location,destination,departure_date,return_date,num_travellers,
                   adults,children,budget,travel_style,transport,accommodation_pref,food_prefs,interests,
                   special_requirements,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (title, trip["start_location"], trip["destination"], dep.isoformat(), ret.isoformat(), adults + children,
                 adults, children, budget, trip.get("travel_style", "Budget"), trip.get("transport", "Mixed"),
                 trip.get("accommodation_pref", "No preference"), ", ".join(split_list(trip.get("food_prefs"))),
                 ", ".join(split_list(trip.get("interests"))), trip.get("special_requirements", ""), status, now, now))
            trip_id = cur.lastrowid
            self._write_travellers(conn, trip_id, adults, children)
        return trip_id

    @staticmethod
    def _write_travellers(conn, trip_id: int, adults: int, children: int) -> None:
        conn.execute("DELETE FROM travellers WHERE trip_id=?", (trip_id,))
        rows = [(trip_id, f"Adult {i + 1}", "Adult") for i in range(adults)]
        rows += [(trip_id, f"Child {i + 1}", "Child") for i in range(children)]
        conn.executemany("INSERT INTO travellers (trip_id,name,age_group) VALUES (?,?,?)", rows)

    def get_trip(self, trip_id: int) -> dict | None:
        with get_connection(self.db_path) as conn:
            trip = _row(conn.execute("SELECT * FROM trips WHERE id=?", (trip_id,)).fetchone())
            if not trip:
                return None
            trip["travellers"] = [dict(r) for r in conn.execute("SELECT * FROM travellers WHERE trip_id=? ORDER BY id", (trip_id,))]
            trip["has_plan"] = bool(conn.execute("SELECT 1 FROM saved_plans WHERE trip_id=? LIMIT 1", (trip_id,)).fetchone())
        trip["food_prefs"] = split_list(trip["food_prefs"])
        trip["interests"] = split_list(trip["interests"])
        return trip

    def list_trips(self, status: str | None = None, search: str | None = None) -> list[dict]:
        sql = "SELECT t.*, EXISTS(SELECT 1 FROM saved_plans p WHERE p.trip_id=t.id) AS has_plan FROM trips t WHERE 1=1"
        args: list[Any] = []
        if status and status != "All":
            sql += " AND t.status=?"
            args.append(status)
        if search:
            sql += " AND (t.title LIKE ? OR t.destination LIKE ? OR t.start_location LIKE ?)"
            args += [f"%{search}%"] * 3
        sql += " ORDER BY t.updated_at DESC, t.id DESC"
        with get_connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(sql, args)]

    def update_trip(self, trip_id: int, fields: dict) -> bool:
        unknown = set(fields) - EDITABLE_TRIP_FIELDS
        if unknown:
            raise ValueError(f"Cannot update unknown field(s): {', '.join(sorted(unknown))}")
        current = self.get_trip(trip_id)
        if not current:
            return False
        merged = {**current, **fields}
        dep, ret = parse_date(merged["departure_date"]), parse_date(merged["return_date"])
        if not dep or not ret or ret < dep:
            raise ValueError("Invalid travel dates.")
        if merged.get("status") not in TRIP_STATUSES:
            raise ValueError(f"Invalid status '{merged.get('status')}'.")
        if int(merged["adults"]) < 1 or int(merged["children"]) < 0 or float(merged["budget"]) < 0:
            raise ValueError("Invalid traveller counts or budget.")
        clean = dict(fields)
        for k in ("food_prefs", "interests"):
            if k in clean:
                clean[k] = ", ".join(split_list(clean[k]))
        if "departure_date" in clean:
            clean["departure_date"] = dep.isoformat()
        if "return_date" in clean:
            clean["return_date"] = ret.isoformat()
        if "adults" in clean or "children" in clean:
            clean["num_travellers"] = int(merged["adults"]) + int(merged["children"])
        if not clean:
            return True
        sets = ", ".join(f"{k}=?" for k in clean) + ", updated_at=?"
        with get_connection(self.db_path) as conn:
            conn.execute(f"UPDATE trips SET {sets} WHERE id=?", [*clean.values(), now_iso(), trip_id])
            if "adults" in clean or "children" in clean:
                self._write_travellers(conn, trip_id, int(merged["adults"]), int(merged["children"]))
        return True

    def update_status(self, trip_id: int, status: str) -> bool:
        return self.update_trip(trip_id, {"status": status})

    def delete_trip(self, trip_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            return conn.execute("DELETE FROM trips WHERE id=?", (trip_id,)).rowcount > 0

    # ------------------------------------------------------------------ plans
    def save_plan(self, trip_id: int, plan: dict) -> int:
        """Store the full plan JSON and the normalised itinerary / budget / accommodation rows."""
        if not self.get_trip(trip_id):
            raise ValueError(f"Trip {trip_id} does not exist.")
        now = now_iso()
        dest = plan.get("destination") or {}
        with get_connection(self.db_path) as conn:
            conn.execute("INSERT INTO saved_plans (trip_id, plan_json, created_at) VALUES (?,?,?)",
                         (trip_id, json.dumps(plan, default=str), now))
            conn.execute("DELETE FROM saved_plans WHERE trip_id=? AND id NOT IN "
                         "(SELECT id FROM saved_plans WHERE trip_id=? ORDER BY id DESC LIMIT 10)", (trip_id, trip_id))
            version = (conn.execute("SELECT COALESCE(MAX(version),0)+1 FROM itineraries WHERE trip_id=?", (trip_id,)).fetchone()[0])
            itin_id = conn.execute("INSERT INTO itineraries (trip_id,version,summary,created_at) VALUES (?,?,?,?)",
                                   (trip_id, version, (plan.get("overview") or "")[:500], now)).lastrowid
            for day in plan.get("itinerary", []):
                for pos, act in enumerate(day.get("activities", [])):
                    conn.execute(
                        """INSERT INTO itinerary_activities (itinerary_id,day_number,day_date,position,slot,start_time,name,
                           category,description,lat,lon,duration_min,travel_min,est_cost,source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (itin_id, day.get("day", 0), day.get("date", ""), pos, act.get("slot", ""), act.get("start_time", ""),
                         act.get("name", "Unnamed"), act.get("category", ""), act.get("description", ""), act.get("lat"),
                         act.get("lon"), int(act.get("duration_min") or 0), int(act.get("travel_min") or 0),
                         float(act.get("est_cost_pp") or 0), act.get("source", "")))
            conn.execute("DELETE FROM budget_breakdowns WHERE trip_id=?", (trip_id,))
            for cat, amount in ((plan.get("budget") or {}).get("categories") or {}).items():
                conn.execute("INSERT INTO budget_breakdowns (trip_id,category,amount,is_estimate) VALUES (?,?,?,1)", (trip_id, cat, amount))
            conn.execute("DELETE FROM accommodation_recommendations WHERE trip_id=?", (trip_id,))
            acc = plan.get("accommodation") or {}
            for item in [*acc.get("verified_listings", []), *acc.get("ai_suggestions", [])]:
                lo, hi = (item.get("est_price_range") or [None, None])[:2]
                conn.execute(
                    """INSERT INTO accommodation_recommendations (trip_id,name,acc_type,location,est_price_low,est_price_high,
                       reason,booking_link,verified,source) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (trip_id, item.get("name", ""), item.get("type", ""), item.get("address") or item.get("area", ""), lo, hi,
                     item.get("reason", ""), item.get("booking_search_url", ""), int(bool(item.get("verified"))), item.get("source", "")))
            if dest.get("name") and dest.get("lat") is not None:
                conn.execute(
                    """INSERT INTO destinations (name,country,lat,lon,description,image_url,source,saved,created_at)
                       VALUES (?,?,?,?,?,?,?,0,?) ON CONFLICT(name) DO UPDATE SET lat=excluded.lat, lon=excluded.lon,
                       description=excluded.description, image_url=excluded.image_url""",
                    (dest["name"], dest.get("country", ""), dest.get("lat"), dest.get("lon"), dest.get("description", ""),
                     dest.get("image_url", ""), dest.get("source", ""), now))
            conn.execute("UPDATE trips SET updated_at=?, status=CASE WHEN status='Draft' THEN 'Planned' ELSE status END WHERE id=?", (now, trip_id))
        return itin_id

    def load_plan(self, trip_id: int) -> dict | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT plan_json FROM saved_plans WHERE trip_id=? ORDER BY id DESC LIMIT 1", (trip_id,)).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["plan_json"])
        except json.JSONDecodeError as exc:
            raise DatabaseError(f"Saved plan for trip {trip_id} is corrupted: {exc}") from exc

    def get_itinerary_rows(self, trip_id: int) -> list[dict]:
        with get_connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute(
                """SELECT a.* FROM itinerary_activities a JOIN itineraries i ON i.id=a.itinerary_id
                   WHERE i.trip_id=? AND i.version=(SELECT MAX(version) FROM itineraries WHERE trip_id=?)
                   ORDER BY a.day_number, a.position""", (trip_id, trip_id))]

    def get_budget_rows(self, trip_id: int) -> list[dict]:
        with get_connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute("SELECT category, amount, is_estimate FROM budget_breakdowns WHERE trip_id=? ORDER BY id", (trip_id,))]

    def get_accommodation_rows(self, trip_id: int) -> list[dict]:
        with get_connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM accommodation_recommendations WHERE trip_id=? ORDER BY id", (trip_id,))]

    # ----------------------------------------------------- saved recommendations
    def save_destination(self, dest: dict) -> None:
        if not str(dest.get("name", "")).strip():
            raise ValueError("Destination name is required.")
        with get_connection(self.db_path) as conn:
            conn.execute(
                """INSERT INTO destinations (name,country,lat,lon,description,image_url,source,saved,created_at)
                   VALUES (?,?,?,?,?,?,?,1,?) ON CONFLICT(name) DO UPDATE SET saved=1, description=excluded.description,
                   image_url=excluded.image_url, source=excluded.source""",
                (dest["name"].strip(), dest.get("country", ""), dest.get("lat"), dest.get("lon"), dest.get("description", ""),
                 dest.get("image_url", ""), dest.get("source", ""), now_iso()))

    def list_saved_destinations(self) -> list[dict]:
        with get_connection(self.db_path) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM destinations WHERE saved=1 ORDER BY created_at DESC")]

    def delete_destination(self, dest_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            return conn.execute("DELETE FROM destinations WHERE id=?", (dest_id,)).rowcount > 0

    # ------------------------------------------------------------ preferences
    def set_preference(self, key: str, value: Any) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute("INSERT INTO user_preferences (key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, json.dumps(value)))

    def get_preference(self, key: str, default: Any = None) -> Any:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT value FROM user_preferences WHERE key=?", (key,)).fetchone()
        try:
            return json.loads(row["value"]) if row else default
        except json.JSONDecodeError:
            return default

    def all_preferences(self) -> dict:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT key,value FROM user_preferences").fetchall()
        out = {}
        for r in rows:
            try:
                out[r["key"]] = json.loads(r["value"])
            except json.JSONDecodeError:
                out[r["key"]] = r["value"]
        return out

    # ------------------------------------------------------------------ stats
    def stats(self, today: str | None = None) -> dict:
        from datetime import date
        today = today or date.today().isoformat()
        with get_connection(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
            upcoming = conn.execute("SELECT COUNT(*) FROM trips WHERE departure_date>=? AND status NOT IN ('Completed','Cancelled')", (today,)).fetchone()[0]
            completed = conn.execute("SELECT COUNT(*) FROM trips WHERE status='Completed'").fetchone()[0]
            budget = conn.execute("SELECT COALESCE(SUM(budget),0) FROM trips WHERE status!='Cancelled'").fetchone()[0]
            places = conn.execute("SELECT COUNT(DISTINCT destination) FROM trips").fetchone()[0]
            saved = conn.execute("SELECT COUNT(*) FROM saved_plans").fetchone()[0]
            by_status = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM trips GROUP BY status")}
        return {"total_trips": total, "upcoming": upcoming, "completed": completed, "total_budget": budget,
                "destinations": places, "saved_plans": saved, "by_status": by_status}
