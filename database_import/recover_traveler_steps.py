# python database_import/recover_traveler_steps.py

import pandas as pd

from pathlib import Path
from sqlalchemy import (
    create_engine,
    MetaData,
    Table,
    select,
    text,
    Integer,
    Numeric,
    Boolean,
    Date,
    DateTime
)
from decimal import Decimal

# ---------------- CONFIG ----------------

DATABASE_URL = (
    "postgresql+psycopg2://postgres:1234"
    "@127.0.0.1:5432/mydb"
)

BACKUP_DIR = Path(
    r"C:\Users\TPSERVER\backup\databaseBackup\202612170100"
)

engine = create_engine(DATABASE_URL)

# ----------------------------------------


def load_csv(table_name):
    path = BACKUP_DIR / f"{table_name}.csv"

    if not path.is_file():
        raise FileNotFoundError(path)

    return pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False
    )


def convert_value(value, column):

    if value == "":
        if column.nullable:
            return None

        if isinstance(column.type, (Integer, Numeric, Boolean, Date)):
            raise ValueError(
                f"Missing required value: {column.name}"
            )

        return ""

    if isinstance(column.type, Boolean):
        value = value.lower()

        if value in ("true", "1", "t"):
            return True

        if value in ("false", "0", "f"):
            return False

        raise ValueError(f"Invalid boolean: {value}")

    if isinstance(column.type, Integer):
        number = Decimal(value)

        if number != number.to_integral_value():
            raise ValueError(f"Invalid integer: {value}")

        return int(number)

    if isinstance(column.type, Numeric):
        return Decimal(value)

    if isinstance(column.type, DateTime):
        return pd.Timestamp(value).to_pydatetime()

    if isinstance(column.type, Date):
        return pd.Timestamp(value).date()

    return value


def convert_records(df, table):

    if set(df.columns) != set(table.c.keys()):
        raise RuntimeError(
            f"CSV schema does not match {table.name}"
        )

    records = []

    for row in df.to_dict("records"):

        record = {
            column.name: convert_value(
                row[column.name],
                column
            )
            for column in table.columns
        }

        records.append(record)

    return records


def recover_traveler_steps(lot_no):

    # 1. Load backup CSV files

    lots_df = load_csv("production_lots")
    travelers_df = load_csv("shop_travelers")
    steps_df = load_csv("shop_traveler_steps")
    logs_df = load_csv("shop_traveler_step_logs")

    # 2. Find lot in backup

    lot_rows = lots_df[
        lots_df["lot_no"] == lot_no
    ]

    if len(lot_rows) != 1:
        raise RuntimeError(
            f"Expected one backup lot: {lot_no}"
        )

    lot_id = int(lot_rows.iloc[0]["id"])

    # 3. Find travelers in backup

    traveler_rows = travelers_df[
        travelers_df["lot_id"] == str(lot_id)
    ]

    traveler_ids = traveler_rows["id"].tolist()

    if not traveler_ids:
        raise RuntimeError("No travelers found in backup.")

    # 4. Find steps in backup

    backup_steps_df = steps_df[
        steps_df["traveler_id"].isin(traveler_ids)
    ]

    # 5. Reflect database tables

    metadata = MetaData()

    lots = Table(
        "production_lots",
        metadata,
        schema="public",
        autoload_with=engine
    )

    travelers = Table(
        "shop_travelers",
        metadata,
        schema="public",
        autoload_with=engine
    )

    steps = Table(
        "shop_traveler_steps",
        metadata,
        schema="public",
        autoload_with=engine
    )

    logs = Table(
        "shop_traveler_step_logs",
        metadata,
        schema="public",
        autoload_with=engine
    )

    backup_steps = convert_records(
        backup_steps_df, steps
    )

    with engine.begin() as conn:

        conn.execute(text(
            "SET LOCAL lock_timeout = '5s'"
        ))

        conn.execute(text("""
            LOCK TABLE
                public.production_lots,
                public.shop_travelers,
                public.shop_traveler_steps,
                public.shop_traveler_step_logs
            IN SHARE ROW EXCLUSIVE MODE
        """))

        # 6. Verify production lot

        current_lot_id = conn.execute(
            select(lots.c.id)
            .where(lots.c.lot_no == lot_no)
        ).scalar_one_or_none()

        if current_lot_id != lot_id:
            raise RuntimeError(
                "Production lot ID does not match backup."
            )

        # 7. Verify production travelers

        current_travelers = conn.execute(
            select(
                travelers.c.id,
                travelers.c.traveler_no
            ).where(
                travelers.c.lot_id == lot_id
            )
        ).all()

        current_map = dict(current_travelers)

        for row in traveler_rows.to_dict("records"):

            traveler_id = int(row["id"])
            traveler_no = row["traveler_no"] or None

            if (
                traveler_id not in current_map
                or current_map[traveler_id] != traveler_no
            ):
                raise RuntimeError(
                    f"Traveler mismatch: {traveler_id}"
                )

        # 8. Get existing steps

        existing_steps = conn.execute(
            select(steps).where(
                steps.c.traveler_id.in_(
                    [int(i) for i in traveler_ids]
                )
            )
        ).mappings().all()

        existing_by_id = {
            row["id"]: row
            for row in existing_steps
        }

        existing_by_seq = {
            (row["traveler_id"], row["seq"]): row
            for row in existing_steps
        }

        missing_steps = []

        for row in backup_steps:

            step_id = row["id"]

            key = (
                row["traveler_id"],
                row["seq"]
            )

            if step_id in existing_by_id:

                current = existing_by_id[step_id]

                if (
                    current["traveler_id"] != row["traveler_id"]
                    or current["seq"] != row["seq"]
                ):
                    raise RuntimeError(
                        f"Step identity changed: {step_id}"
                    )

                continue

            if key in existing_by_seq:
                raise RuntimeError(
                    f"Sequence conflict: {key}"
                )

            missing_steps.append(row)

        if not missing_steps:
            print("No missing steps found.")
            return

        missing_step_ids = [
            row["id"]
            for row in missing_steps
        ]

        # 9. Find logs belonging to deleted steps

        backup_logs_df = logs_df[
            logs_df["step_id"].isin(
                [str(i) for i in missing_step_ids]
            )
        ]

        missing_logs = convert_records(
            backup_logs_df, logs
        )

        # 10. Check primary key conflicts

        for table, records in [
            (steps, missing_steps),
            (logs, missing_logs)
        ]:

            ids = [row["id"] for row in records]

            if not ids:
                continue

            conflicts = conn.execute(
                select(table.c.id).where(
                    table.c.id.in_(ids)
                )
            ).scalars().all()

            if conflicts:
                raise RuntimeError(
                    f"ID conflicts in {table.name}: "
                    f"{conflicts}"
                )

        # 11. Preview recovery

        print("\n========== RECOVERY PREVIEW ==========")

        print(f"Lot No:         {lot_no}")
        print(f"Lot ID:         {lot_id}")
        print(f"Traveler IDs:   {traveler_ids}")
        print(f"Backup steps:   {len(backup_steps)}")
        print(f"Existing steps: {len(existing_steps)}")
        print(f"Missing steps:  {len(missing_steps)}")
        print(f"Missing logs:   {len(missing_logs)}")

        print("\nSteps to recover:")

        for row in missing_steps:

            print(
                f"ID: {row['id']} | "
                f"SEQ: {row['seq']} | "
                f"Name: {row['step_name']} | "
                f"Status: {row['status']}"
            )

        print("\nLogs to recover:")

        for row in missing_logs:

            print(
                f"Step ID: {row['step_id']} | "
                f"Date: {row['work_date']} | "
                f"Receive: {row['qty_receive']} | "
                f"Accept: {row['qty_accept']} | "
                f"Reject: {row['qty_reject']}"
            )

        # 12. Confirm

        confirm = input(
            "\nType YES to recover: "
        ).strip()

        if confirm != "YES":
            print("Recovery cancelled.")
            return

        # 13. Restore steps first

        conn.execute(
            steps.insert(),
            missing_steps
        )

        # 14. Restore associated logs

        if missing_logs:
            conn.execute(
                logs.insert(),
                missing_logs
            )

        # Transaction commits automatically

    print("\n========== RECOVERY SUCCESS ==========")

    print(f"Lot No:          {lot_no}")
    print(f"Recovered steps: {len(missing_steps)}")
    print(f"Recovered logs:  {len(missing_logs)}")


if __name__ == "__main__":

    try:

        lot_no = input(
            "Enter Lot No: "
        ).strip().upper()

        if not lot_no:
            raise ValueError("Lot No is required.")

        recover_traveler_steps(lot_no)

    except Exception as e:

        print(f"\nRecovery failed: {e}")
        print("No recovery changes committed.")

    finally:

        engine.dispose()