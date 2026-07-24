import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from app import (
    DuplicateIngestionError,
    FilenameRepeatCheckStrategy,
    InMemoryIngestionStore,
    ingest_csv,
)


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.store = InMemoryIngestionStore(FilenameRepeatCheckStrategy())

    def tearDown(self):
        self.temporary_directory.cleanup()

    def write_csv(self, filename, rows):
        path = self.root / filename
        with path.open("w", newline="", encoding="utf-8") as destination:
            writer = csv.writer(destination)
            writer.writerow(
                [
                    "event_id",
                    "customer_id",
                    "event_type",
                    "plan",
                    "amount",
                    "currency",
                    "timestamp",
                ]
            )
            writer.writerows(rows)
        return path

    def test_missing_file_raises_file_not_found(self):
        missing_path = self.root / "missing.csv"

        with self.assertRaises(FileNotFoundError):
            ingest_csv(missing_path, self.store)

        self.assertEqual(self.store.events, [])
        self.assertEqual(self.store.ingestions, [])

    def test_empty_file_is_rejected_for_missing_schema(self):
        source = self.root / "empty.csv"
        source.write_text("", encoding="utf-8")

        with self.assertRaisesRegex(
            ValueError,
            "CSV headers do not match the required schema",
        ):
            ingest_csv(source, self.store)

        self.assertEqual(self.store.events, [])
        self.assertEqual(self.store.ingestions, [])

    def test_all_required_columns_allow_a_header_only_file(self):
        source = self.write_csv("header-only.csv", [])

        report = ingest_csv(source, self.store)

        self.assertEqual(report.accepted, 0)
        self.assertEqual(report.rejected, 0)
        self.assertEqual(report.rejection_reasons, {})
        self.assertEqual(len(self.store.ingestions), 1)

    def test_missing_required_column_is_rejected(self):
        source = self.root / "wrong-schema.csv"
        source.write_text(
            "event_id,customer_id,event_type,plan,amount,currency\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            ValueError,
            "CSV headers do not match the required schema",
        ):
            ingest_csv(source, self.store)

    def test_basic_data_sanity_and_duplicate_reasons(self):
        source = self.write_csv(
            "events.csv",
            [
                ["e1", "c1", "payment", "pro", "10", "USD", "2026-01-01T00:00:00Z"],
                ["e1", "c1", "payment", "pro", "10", "USD", "2026-01-01T00:00:00Z"],
                ["e1", "c1", "payment", "pro", "11", "USD", "2026-01-01T00:00:00Z"],
                ["e2", "", "payment", "pro", "10", "USD", "2026-01-01T00:00:00Z"],
                ["e3", "c3", "payment", "pro", "bad", "USD", "2026-01-01T00:00:00Z"],
                ["e4", "c4", "payment", "pro", "10", "CAD", "2026-01-01T00:00:00Z"],
                ["e5", "c5", "payment", "pro", "10", "USD", "not-a-timestamp"],
            ],
        )

        report = ingest_csv(source, self.store)

        self.assertEqual(report.accepted, 1)
        self.assertEqual(report.rejected, 6)
        self.assertEqual(
            report.rejection_reasons,
            {
                "exact_duplicate": 1,
                "duplicate_unique_key": 1,
                "missing_mandatory_field": 1,
                "invalid_amount": 1,
                "unsupported_currency": 1,
                "invalid_timestamp": 1,
            },
        )
        self.assertEqual(len(self.store.events), 1)
        self.assertEqual(len(self.store.rejected_rows), 6)

    def test_same_filename_is_rejected_without_double_counting(self):
        source = self.write_csv(
            "events.csv",
            [["e1", "c1", "payment", "pro", "10", "GBP", "2026-01-01T00:00:00Z"]],
        )
        ingest_csv(source, self.store)

        with self.assertRaisesRegex(DuplicateIngestionError, "Ingestion failed"):
            ingest_csv(source, self.store)

        self.assertEqual(len(self.store.events), 1)
        self.assertEqual(self.store.events[0]["amount_usd"], "12.70")
        self.assertEqual(len(self.store.ingestions), 1)

    def test_different_file_reports_an_existing_event_as_duplicate(self):
        row = ["e1", "c1", "payment", "pro", "10", "USD", "2026-01-01T00:00:00Z"]
        first = self.write_csv("first.csv", [row])
        second = self.write_csv("second.csv", [row])
        ingest_csv(first, self.store)

        report = ingest_csv(second, self.store)

        self.assertEqual(report.accepted, 0)
        self.assertEqual(report.rejection_reasons, {"exact_duplicate": 1})
        self.assertEqual(len(self.store.events), 1)

    def test_repeat_check_strategy_is_replaceable(self):
        class FullPathStrategy:
            def identity_for(self, source):
                return str(source.resolve())

        source = self.write_csv(
            "events.csv",
            [["e1", "c1", "payment", "pro", "10", "USD", "2026-01-01T00:00:00Z"]],
        )
        other_directory = self.root / "other"
        other_directory.mkdir()
        other_source = other_directory / source.name
        other_source.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        custom_store = InMemoryIngestionStore(FullPathStrategy())

        ingest_csv(source, custom_store)
        second_report = ingest_csv(other_source, custom_store)

        self.assertEqual(second_report.rejection_reasons, {"exact_duplicate": 1})
        self.assertEqual(len(custom_store.ingestions), 2)

    def test_metrics_summary_uses_accepted_events_for_requested_month(self):
        source = self.write_csv(
            "events.csv",
            [
                ["e1", "c2", "signup", "pro", "0", "USD", "2026-06-01T00:00:00Z"],
                ["e2", "c1", "payment", "pro", "10", "USD", "2026-06-02T00:00:00Z"],
                ["e3", "c1", "refund", "pro", "-2", "USD", "2026-06-03T00:00:00Z"],
                ["e4", "c3", "payment", "pro", "5", "USD", "2026-07-01T00:00:00Z"],
                ["e5", "c4", "payment", "pro", "bad", "USD", "2026-06-04T00:00:00Z"],
            ],
        )
        ingest_csv(source, self.store)

        summary = self.store.metrics_summary("2026-06")

        self.assertEqual(summary["active_customers"], ["c1", "c2"])
        self.assertEqual(summary["revenue"], Decimal("8.00"))
        self.assertEqual(summary["events_processed"], 3)


if __name__ == "__main__":
    unittest.main()
