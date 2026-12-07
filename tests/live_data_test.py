"""Regression test for the shared, durable LIVE latest-value snapshot."""

import os
import sys
import tempfile
from pathlib import Path

# Running this file directly sets sys.path[0] to tests/, not the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import database
from services import live_data


def main():
    original_db_path = database.DB_CONFIG["path"]
    with tempfile.TemporaryDirectory() as temp_dir:
        database.DB_CONFIG["path"] = os.path.join(temp_dir, "scada_flow.db")
        live_data.clear()
        database.init_database()

        company_id = 940001
        plc_id = 940001

        accepted = live_data.record_live_items(
            company_id,
            [
                {
                    "PLC_ID": plc_id,
                    "TagName": "MotorSpeed",
                    "Value": 1200.0,
                    "Timestamp": "2026-12-07 10:00:00",
                    "StorageType": "LIVE",
                },
                {
                    "PLC_ID": plc_id,
                    "TagName": "MotorSpeed",
                    "Value": 1180.0,
                    "Timestamp": "2026-12-07 10:00:01",
                    "StorageType": "TIME",
                },
            ],
        )
        assert accepted == 2, accepted

        # A second request updates the one latest row rather than adding history.
        accepted = live_data.record_live_items(
            company_id,
            [
                {
                    "PLC_ID": plc_id,
                    "TagName": "motorspeed",
                    "Value": 1250.0,
                    "Timestamp": "2026-12-07 10:00:02",
                    "StorageType": "LIVE",
                }
            ],
        )
        assert accepted == 1, accepted

        # A second worker (or restarted worker) has no local cache but must
        # still read the latest value from the shared SQLite snapshot.
        live_data.clear()

        latest_live = live_data.get_live_value(
            company_id, plc_id, "MOTORSPEED", storage_type="LIVE"
        )
        assert latest_live is not None, "LIVE snapshot was not shared"
        assert latest_live["Value"] == 1250.0, latest_live
        assert latest_live["TagName"] == "motorspeed", latest_live

        latest_time = live_data.get_live_value(
            company_id, plc_id, "MotorSpeed", storage_type="TIME"
        )
        assert latest_time is not None, "TIME snapshot was not kept separate"
        assert latest_time["Value"] == 1180.0, latest_time

        conn = database.get_connection()
        try:
            count = conn.execute(
                "SELECT COUNT(*) FROM EdgeLiveLatest WHERE CompanyID=? AND PLC_ID=?",
                (company_id, plc_id),
            ).fetchone()[0]
            assert count == 2, count
        finally:
            conn.close()

        live_data.clear()
        database.DB_CONFIG["path"] = original_db_path

    print("SHARED LIVE LATEST-VALUE TEST OK")


if __name__ == "__main__":
    main()
