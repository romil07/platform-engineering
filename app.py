"""Usage Metrics Service."""

from __future__ import annotations

import csv
import json
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from threading import RLock
from typing import Protocol

from fastapi import FastAPI, HTTPException, Query

DATA_PATH = Path("data/events.csv")
REQUIRED_FIELDS = (
    "event_id",
    "customer_id",
    "event_type",
    "plan",
    "amount",
    "currency",
    "timestamp",
)

# Exercise-only fixed rates. Production code should use versioned rates from a
# trusted source and retain the original monetary value too.
USD_RATES = {
    "USD": Decimal("1"),
    "GBP": Decimal("1.27"),
    "EUR": Decimal("1.09"),
}

Event = dict[str, str]
RawRow = dict[str | None, str | list[str] | None]


class DuplicateIngestionError(Exception):
    """Raised when the configured strategy identifies a repeat ingestion."""


class RepeatIngestionCheckStrategy(Protocol):
    """Contract for interchangeable repeat-ingestion algorithms."""

    def identity_for(self, source: Path) -> str: ...


class FilenameRepeatCheckStrategy:
    """Calculate an ingestion identity from the source basename."""

    def identity_for(self, source: Path) -> str:
        return source.name


@dataclass(frozen=True)
class IngestionReport:
    filename: str
    ingested_at: str
    accepted: int
    rejected: int
    rejection_reasons: dict[str, int]


@dataclass(frozen=True)
class RejectedRow:
    filename: str
    row_number: int
    reason: str
    row_data: RawRow


class InMemoryIngestionStore:
    """Own accepted data and ingestion history without external persistence."""

    def __init__(
        self,
        repeat_check_strategy: RepeatIngestionCheckStrategy | None = None,
    ) -> None:
        self.repeat_check_strategy = (
            repeat_check_strategy or FilenameRepeatCheckStrategy()
        )
        self.events: list[Event] = []
        self.rejected_rows: list[RejectedRow] = []
        self.ingestions: list[IngestionReport] = []
        self._successful_ingestion_keys: set[str] = set()
        self._lock = RLock()

    def ingest(self, csv_path: Path | str) -> IngestionReport:
        path = Path(csv_path)

        with path.open(newline="", encoding="utf-8") as source:
            reader = csv.DictReader(source)
            if tuple(reader.fieldnames or ()) != REQUIRED_FIELDS:
                raise ValueError("CSV headers do not match the required schema")
            source_rows: list[RawRow] = list(reader)  # type: ignore[assignment]

        with self._lock:
            # The check and successful recording occur under one lock, preventing
            # concurrent requests from ingesting the same source twice.
            ingestion_key = self.repeat_check_strategy.identity_for(path)
            if ingestion_key in self._successful_ingestion_keys:
                raise DuplicateIngestionError("Ingestion failed")

            accepted_rows: list[Event] = []
            rejected_rows: list[RejectedRow] = []
            seen_rows = {event_values(event) for event in self.events}
            seen_keys = {event_key(event) for event in self.events}

            for row_number, row in enumerate(source_rows, start=2):
                validated, reason = validate_row(row)
                if reason:
                    rejected_rows.append(
                        RejectedRow(path.name, row_number, reason, row)
                    )
                    continue

                assert validated is not None
                complete_row = event_values(validated)
                unique_key = event_key(validated)
                if complete_row in seen_rows:
                    reason = "exact_duplicate"
                elif unique_key in seen_keys:
                    reason = "duplicate_unique_key"
                else:
                    seen_rows.add(complete_row)
                    seen_keys.add(unique_key)
                    accepted_rows.append(validated)
                    continue
                rejected_rows.append(RejectedRow(path.name, row_number, reason, row))

            reasons: dict[str, int] = {}
            for rejected in rejected_rows:
                reasons[rejected.reason] = reasons.get(rejected.reason, 0) + 1

            report = IngestionReport(
                filename=path.name,
                ingested_at=datetime.now().astimezone().isoformat(),
                accepted=len(accepted_rows),
                rejected=len(rejected_rows),
                rejection_reasons=reasons,
            )

            # Mutate shared state only after the full file has been processed.
            self.events.extend(accepted_rows)
            self.rejected_rows.extend(rejected_rows)
            self.ingestions.append(report)
            self._successful_ingestion_keys.add(ingestion_key)
            return report

    def latest_ingestion(self) -> IngestionReport | None:
        with self._lock:
            return self.ingestions[-1] if self.ingestions else None

    def rejected_events(self, filename: str) -> list[RejectedRow]:
        with self._lock:
            return [
                rejected
                for rejected in self.rejected_rows
                if rejected.filename == filename
            ]

    def metrics_summary(self, month: str) -> dict[str, object]:
        with self._lock:
            events = [
                event for event in self.events if event["occurred_at"][:7] == month
            ]

        return {
            "active_customers": sorted(
                {event["customer_id"] for event in events}
            ),
            "revenue": sum(
                (Decimal(event["amount_usd"]) for event in events),
                start=Decimal("0.00"),
            ),
            "events_processed": len(events),
        }

    def customer_timeline(self, customer_id: str) -> list[Event]:
        with self._lock:
            events = [
                event.copy()
                for event in self.events
                if event["customer_id"] == customer_id
            ]
        return sorted(
            events,
            key=lambda event: datetime.fromisoformat(event["occurred_at"]),
        )


def event_values(event: Event) -> tuple[str, ...]:
    return tuple(
        event[field]
        for field in (
            "event_id",
            "customer_id",
            "event_type",
            "plan",
            "amount_usd",
            "currency",
            "occurred_at",
        )
    )


def event_key(event: Event) -> tuple[str, ...]:
    return tuple(
        event[field]
        for field in (
            "event_id",
            "customer_id",
            "event_type",
            "plan",
            "occurred_at",
        )
    )


def parse_timestamp(value: str) -> str:
    """Accept ISO-8601 only and return a normalized ISO representation."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()


def validate_row(row: RawRow) -> tuple[Event | None, str | None]:
    if None in row:
        return None, "invalid_column_count"
    if any(
        not isinstance(row.get(field), str) or not str(row[field]).strip()
        for field in REQUIRED_FIELDS
    ):
        return None, "missing_mandatory_field"

    values = {field: str(row[field]).strip() for field in REQUIRED_FIELDS}
    try:
        amount = Decimal(values["amount"])
    except InvalidOperation:
        return None, "invalid_amount"

    # TODO: Refund validation needs a schema field such as related_payment_id.
    # Once refunds can be linked to their payment, require matching amounts
    # (in absolute value) and prevent cumulative refunds exceeding the payment.
    currency = values["currency"].upper()
    if currency not in USD_RATES:
        return None, "unsupported_currency"

    try:
        occurred_at = parse_timestamp(values["timestamp"])
    except ValueError:
        return None, "invalid_timestamp"

    return {
        "event_id": values["event_id"],
        "customer_id": values["customer_id"],
        "event_type": values["event_type"],
        "plan": values["plan"],
        "amount_usd": str((amount * USD_RATES[currency]).quantize(Decimal("0.01"))),
        "currency": "USD",
        "occurred_at": occurred_at,
    }, None


store = InMemoryIngestionStore(FilenameRepeatCheckStrategy())


def ingest_csv(
    csv_path: Path | str,
    ingestion_store: InMemoryIngestionStore = store,
) -> IngestionReport:
    """Convenience entry point used by the API, CLI, and tests."""
    return ingestion_store.ingest(csv_path)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        report = ingest_csv(DATA_PATH)
        print(json.dumps(asdict(report), sort_keys=True))
        for rejected in store.rejected_events(report.filename):
            print(
                json.dumps(
                    {"rejected_event": asdict(rejected)},
                    sort_keys=True,
                )
            )
    except DuplicateIngestionError:
        print("Ingestion failed")
    yield


app = FastAPI(title="Usage Metrics Service", lifespan=lifespan)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/ingestions/latest")
def get_latest_ingestion():
    report = store.latest_ingestion()
    if report is None:
        raise HTTPException(status_code=404, detail="No ingestion has completed")
    return asdict(report)


@app.get("/metrics/summary")
def get_metrics_summary(
    month: str = Query(
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Calendar month in YYYY-MM format",
    ),
):
    return store.metrics_summary(month)


@app.get("/customers/{customer_id}/timeline")
def get_customer_timeline(customer_id: str):
    return store.customer_timeline(customer_id)


if __name__ == "__main__":
    source_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA_PATH
    try:
        print(json.dumps(asdict(ingest_csv(source_path)), indent=2, sort_keys=True))
    except DuplicateIngestionError:
        print("Ingestion failed", file=sys.stderr)
        raise SystemExit(1)
