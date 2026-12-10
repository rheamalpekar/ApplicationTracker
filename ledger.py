"""Storage and authorization boundary; UI never accesses unscoped records."""
import csv
import hashlib
import hmac
import io
import json
import logging
import re
import secrets
import time
import uuid
from datetime import date, datetime, timezone
from difflib import SequenceMatcher

from sqlalchemy import (create_engine, MetaData, Table, Column, String, Text,
                        Integer, Float, select, insert, update, delete)
from sqlalchemy.exc import IntegrityError

LOG = logging.getLogger("ledger")
STATUSES = ["Saved", "Applied", "Interviewing", "Offer", "Rejected", "Withdrawn"]
FIELDS = ["company", "role", "location", "deadline", "pay", "url", "notes", "requirements", "status"]
metadata = MetaData()
users = Table("users", metadata, Column("id", String, primary_key=True),
              Column("email", String, unique=True), Column("password", Text),
              Column("failures", Integer, default=0), Column("locked_until", Float, default=0))
sessions = Table("sessions", metadata, Column("token", String, primary_key=True),
                 Column("user_id", String, index=True), Column("expires", Float))
applications = Table("applications", metadata, Column("id", String, primary_key=True),
                     Column("user_id", String, index=True), Column("payload", Text),
                     Column("revision", Integer, default=1), Column("created", String))


class DuplicateError(ValueError):
    pass


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ":" + digest


def clean_record(data):
    result = {}
    for key in FIELDS:
        value = data.get(key, "Saved" if key == "status" else "")
        if key == "requirements" and isinstance(value, list):
            value = "\n".join(value)
        if not isinstance(value, str):
            raise ValueError(f"{key} must be text.")
        result[key] = value.strip()
    for key in ("company", "role"):
        if not result[key] or len(result[key]) > 200:
            raise ValueError("Company and role are required (maximum 200 characters each).")
    if any(len(v) > 10000 for v in result.values()):
        raise ValueError("One of the fields is too long.")
    if result["status"] not in STATUSES:
        raise ValueError("Invalid application status.")
    if result["deadline"]:
        try:
            result["deadline"] = date.fromisoformat(result["deadline"]).isoformat()
        except ValueError:
            raise ValueError("Deadline must be YYYY-MM-DD, or blank if unknown.") from None
    if result["url"] and not re.match(r"^https?://[^\s]+$", result["url"]):
        raise ValueError("Job link must start with https:// or http://.")
    for key in ("visa_sponsorship", "tech_stack"):
        if key in data:
            v = data[key]
            if v is not None and not isinstance(v, (str, list)):
                raise ValueError("Invalid " + key)
            if len(json.dumps(v)) > 10000:
                raise ValueError("Field too long")
            result[key] = v
    return result


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def duplicates(records, item, exclude=None):
    return [a for a in records if a["id"] != exclude and (
        (item.get("url") and item["url"] == a.get("url")) or (
            SequenceMatcher(None, normalized(item["company"]), normalized(a["company"])).ratio() >= .82
            and SequenceMatcher(None, normalized(item["role"]), normalized(a["role"])).ratio() >= .70))]


class Store:
    def __init__(self, url):
        self.engine = create_engine(url, pool_pre_ping=True,
            connect_args={"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {})
        metadata.create_all(self.engine)

    def register(self, email, password):
        email = email.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
            raise ValueError("Enter a valid email address.")
        if not 12 <= len(password) <= 128:
            raise ValueError("Use a password between 12 and 128 characters.")
        try:
            with self.engine.begin() as c:
                c.execute(insert(users).values(id=uuid.uuid4().hex, email=email,
                    password=password_hash(password), failures=0, locked_until=0))
        except IntegrityError:
            raise ValueError("Unable to create this account. Try signing in instead.") from None

    def login(self, email, password):
        if len(password) > 128:
            raise ValueError("Invalid credentials or temporarily locked account.")
        with self.engine.begin() as c:
            user = c.execute(select(users).where(users.c.email == email.strip().lower())).mappings().first()
            # Equal-cost password hashing even for nonexistent accounts.
            expected = user["password"] if user else password_hash("dummy-password")
            ok = hmac.compare_digest(password_hash(password, expected.split(":")[0]), expected)
            if not user or not ok or user["locked_until"] > time.time():
                if user and user["locked_until"] <= time.time():
                    failures = user["failures"] + 1
                    c.execute(update(users).where(users.c.id == user["id"]).values(
                        failures=failures, locked_until=time.time() + 900 if failures >= 5 else 0))
                token = None
            else:
                c.execute(update(users).where(users.c.id == user["id"]).values(failures=0, locked_until=0))
                token = secrets.token_urlsafe(32)
                c.execute(insert(sessions).values(token=hashlib.sha256(token.encode()).hexdigest(),
                    user_id=user["id"], expires=time.time() + 8 * 3600))
        if token is None:
            raise ValueError("Invalid credentials or temporarily locked account.")
        return token

    def owner(self, c, token):
        uid = c.execute(select(sessions.c.user_id).where(
            sessions.c.token == hashlib.sha256(token.encode()).hexdigest(),
            sessions.c.expires > time.time())).scalar()
        if not uid:
            raise PermissionError("Your session expired. Sign in again.")
        return uid

    def logout(self, token):
        with self.engine.begin() as c:
            c.execute(delete(sessions).where(sessions.c.token == hashlib.sha256(token.encode()).hexdigest()))

    def list(self, token):
        with self.engine.connect() as c:
            uid = self.owner(c, token)
            return [dict(json.loads(r.payload), id=r.id, revision=r.revision, created=r.created)
                    for r in c.execute(select(applications).where(applications.c.user_id == uid)
                        .order_by(applications.c.created.desc()))]

    def save(self, token, data, record_id=None, revision=None, allow_duplicate=False):
        item = clean_record(data)
        if not allow_duplicate and duplicates(self.list(token), item, record_id):
            raise DuplicateError("Possible duplicate. Review your existing records or explicitly allow it.")
        with self.engine.begin() as c:
            uid = self.owner(c, token)
            if record_id:
                changed = c.execute(update(applications).where(applications.c.id == record_id,
                    applications.c.user_id == uid, applications.c.revision == revision).values(
                    payload=json.dumps(item), revision=applications.c.revision + 1)).rowcount
                if not changed:
                    raise ValueError("Record unavailable or changed in another tab. Refresh before editing.")
            else:
                record_id = uuid.uuid4().hex
                c.execute(insert(applications).values(id=record_id, user_id=uid, payload=json.dumps(item),
                    revision=1, created=datetime.now(timezone.utc).isoformat()))
        LOG.info("application_saved")
        return record_id

    def remove(self, token, record_id):
        with self.engine.begin() as c:
            uid = self.owner(c, token)
            if not c.execute(delete(applications).where(applications.c.id == record_id,
                    applications.c.user_id == uid)).rowcount:
                raise ValueError("Record unavailable.")


def export_csv(records):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=FIELDS + ["created"])
    writer.writeheader()
    for record in records:
        row = {k: str(record.get(k, "")) for k in writer.fieldnames}
        # Prevent spreadsheet formula interpretation of imported/untrusted text.
        writer.writerow({k: "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v for k, v in row.items()})
    return out.getvalue()
