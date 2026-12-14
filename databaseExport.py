
    # # ---------------- CONFIG ----------------
    # DATABASE_URL = "postgresql+psycopg2://postgres:1234@100.88.56.126:5432/mydb"
    # SCHEMA = "public"
    # BASE_DIR = Path(r"C:\Users\TPSERVER\backup")
    # BASE_DIR2 = Path(r"Z:\Topnotch Group\Public\Testing APP\database_backup")
    # ---------------------------------------
import os
import shutil
import subprocess
import pandas as pd

from sqlalchemy import create_engine, inspect
from datetime import datetime, timedelta
from pathlib import Path


def database_backup():
    print("Starting database backup...")

    # ---------------- CONFIG ----------------
    DATABASE_URL = "postgresql+psycopg2://postgres:1234@100.88.56.126:5432/mydb"
    SCHEMA = "public"

    BASE_DIR = Path(r"C:\Users\TPSERVER\backup\databaseBackup")
    BASE_DIR2 = Path(r"Z:\Topnotch Group\Public\backupDataServer\DatabaseBackup")

    PG_DUMP = r"C:\Program Files\PostgreSQL\17\bin\pg_dump.exe"
    PG_RESTORE = r"C:\Program Files\PostgreSQL\17\bin\pg_restore.exe"
    # ----------------------------------------

    FOLDER_NAME = datetime.now().strftime("%Y%m%d%H%M")

    OUTPUT_DIR = BASE_DIR / FOLDER_NAME
    OUTPUT_DIR2 = BASE_DIR2 / FOLDER_NAME

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR2.mkdir(parents=True, exist_ok=True)

    engine = create_engine(DATABASE_URL)

    try:
        # 1. CSV Backup
        inspector = inspect(engine)
        tables = inspector.get_table_names(schema=SCHEMA)

        with engine.connect() as conn:
            for table in tables:
                print(f"Backing up {table}")

                df = pd.read_sql(
                    f'SELECT * FROM "{SCHEMA}"."{table}"',
                    conn
                )

                df.to_csv(OUTPUT_DIR / f"{table}.csv", index=False)
                df.to_csv(OUTPUT_DIR2 / f"{table}.csv", index=False)

        # 2. Full PostgreSQL Backup
        print("Starting PostgreSQL full backup...")

        dump_file = OUTPUT_DIR / "mydb.backup"

        env = os.environ.copy()
        env["PGPASSWORD"] = engine.url.password or ""

        subprocess.run(
            [
                PG_DUMP,
                "-h", engine.url.host,
                "-p", str(engine.url.port or 5432),
                "-U", engine.url.username,
                "-d", engine.url.database,
                "-F", "c",
                "-f", str(dump_file),
                "--no-password"
            ],
            env=env,
            check=True
        )

        # 3. Verify archive can be read
        subprocess.run(
            [PG_RESTORE, "-l", str(dump_file)],
            stdout=subprocess.DEVNULL,
            check=True
        )

        # 4. Copy full backup to NAS
        shutil.copy2(
            dump_file,
            OUTPUT_DIR2 / "mydb.backup"
        )

        print(f"✅ Backup completed → {OUTPUT_DIR}")
        print(f"✅ Backup completed → {OUTPUT_DIR2}")

        # 5. Remove old backups
        cleanup_old_backups(BASE_DIR, 30)
        cleanup_old_backups(BASE_DIR2, 30)

    except Exception as e:
        print(f"❌ Database backup failed: {e}")
        raise

    finally:
        engine.dispose()


def cleanup_old_backups(base_dir, retention_days):
    cutoff = datetime.now() - timedelta(days=retention_days)

    for folder in base_dir.iterdir():

        if not folder.is_dir() or folder.is_symlink():
            continue

        if len(folder.name) != 12 or not folder.name.isdigit():
            continue

        try:
            backup_date = datetime.strptime(
                folder.name, "%Y%m%d%H%M"
            )
        except ValueError:
            continue

        if backup_date < cutoff:
            shutil.rmtree(folder)
            print(f"🗑️ Removed old backup: {folder}")


def code_backup():
    project_dir = r"C:\Users\TPSERVER\dev\cnc_project"

    try:
        subprocess.run(
            ["git", "push", "backup", "HEAD"],
            cwd=project_dir,
            check=True
        )

        print("✅ Source code backup completed.")

    except subprocess.CalledProcessError as e:
        print(f"❌ Source code backup failed: {e}")
        raise


def excel_backup():
    print("Starting Excel backup...")

    BASE_DIR = Path(r"C:\Users\TPSERVER\backup\excelBackup")
    FOLDER_NAME = datetime.now().strftime("%Y%m%d")

    backup_paths = [
        (
            Path(r"Z:\Topnotch Group\Public\Data Base & Inventory Stock"),
            BASE_DIR / FOLDER_NAME / "Data Base & Inventory Stock"
        ),
        (
            Path(r"Z:\Topnotch Group\Public\2027"),
            BASE_DIR / FOLDER_NAME / "2027"
        )
    ]

    errors = []

    for source, destination in backup_paths:

        try:
            if not source.is_dir():
                raise FileNotFoundError(f"Source not found: {source}")

            destination.mkdir(parents=True, exist_ok=True)

            print(f"Copying: {source}")

            result = subprocess.run(
                [
                    "robocopy",
                    str(source),
                    str(destination),
                    "/E",
                    "/Z",
                    "/R:3",
                    "/W:5",
                    "/COPY:DAT",
                    "/DCOPY:DAT",
                    "/XJ",
                    "/NP"
                ],
                check=False
            )

            if result.returncode >= 8:
                raise RuntimeError(
                    f"Robocopy failed: {result.returncode}"
                )

            print(f"✅ Backup completed: {destination}")

        except Exception as e:
            print(f"❌ Backup failed: {e}")
            errors.append(str(e))

    if errors:
        raise RuntimeError("; ".join(errors))

    # Keep only today and yesterday
    cutoff = datetime.now().date() - timedelta(days=1)

    for folder in BASE_DIR.iterdir():

        if not folder.is_dir() or folder.is_symlink():
            continue

        if len(folder.name) != 8 or not folder.name.isdigit():
            continue

        try:
            backup_date = datetime.strptime(
                folder.name, "%Y%m%d"
            ).date()
        except ValueError:
            continue

        if backup_date < cutoff:
            shutil.rmtree(folder)
            print(f"Removed old Excel backup: {folder}")

    print("✅ Excel backup completed.")
# if __name__ == "__main__":
#     database_backup()a