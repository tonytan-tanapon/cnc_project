import re
import time
from pathlib import Path

from sqlalchemy import create_engine, text, select, update
from sqlalchemy.orm import sessionmaker

from models import Document


# ==================================================
# DATABASE CONFIGURATION
# ==================================================

DATABASE_URL = "postgresql://postgres:1234@localhost:5432/mydb"

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# ==================================================
# CONFIGURATION
# ==================================================

BATCH_SIZE = 500


# ==================================================
# PARSE FILE NAME
# ==================================================
def parse_filename(file_name, document_type=None):

    name = Path(file_name).stem.strip().upper()
    document_type = (document_type or "").strip().lower()

    parts = name.split()

    result = {
        "po_number": None,
        "lot_number": None,
        "part_number": None,
        "revision": None,
    }

    field_mapping = {
        "supplier_po": "po_number",
        "supplier_cert": "po_number",
        "material_cert": "po_number",
        "cofc": "lot_number",
        "drawing": "part_number",
        "lot_open": "lot_number",
        "lot_closed": "lot_number",
    }

    field = field_mapping.get(document_type)

    if not field or not parts:
        return result

    value = parts[0]

    # Skip values exceeding the database column size
    if len(value) > 100:

        print(f"Skipped invalid filename: {file_name}")

        return result

    result[field] = value

    return result
# ==================================================
# UPDATE DOCUMENT REFERENCES
# ==================================================

def parse_documents(dry_run=True):

    start_time = time.perf_counter()

    total_count = 0
    updated_count = 0
    unchanged_count = 0
    unmatched_count = 0

    last_id = 0

    db = SessionLocal()

    try:

        # ==================================================
        # CHECK DATABASE CONNECTION
        # ==================================================

        connection_info = db.execute(
            text("""
                SELECT
                    current_database(),
                    current_schema(),
                    inet_server_addr(),
                    inet_server_port()
            """)
        ).fetchone()

        print("=" * 60)
        print("DOCUMENT PARSER")
        print("=" * 60)

        print("Database:", connection_info[0])
        print("Schema:", connection_info[1])
        print("Server:", connection_info[2])
        print("Port:", connection_info[3])
        print("Dry run:", dry_run)

        print("=" * 60)

        # ==================================================
        # PROCESS DOCUMENTS
        # ==================================================

        while True:

            documents = db.execute(

                select(Document)

                .where(Document.id > last_id)

                .order_by(Document.id)

                .limit(BATCH_SIZE)

            ).scalars().all()

            if not documents:
                break

            batch_updated = 0

            for document in documents:

                total_count += 1
                last_id = document.id

                # Parse filename using document type

                result = parse_filename(
                    document.file_name,
                    document.document_type
                )

                # ------------------------------------------
                # NO MATCH
                # ------------------------------------------

                if not any(result.values()):

                    unmatched_count += 1

                    continue

                # ------------------------------------------
                # COLLECT CHANGED FIELDS
                # ------------------------------------------

                update_values = {}

                for field, value in result.items():

                    # Do not overwrite with NULL

                    if value is None:
                        continue

                    old_value = getattr(document, field)

                    # Skip unchanged values

                    if old_value == value:
                        continue

                    update_values[field] = value

                    print(
                        f"ID: {document.id} | "
                        f"Type: {document.document_type} | "
                        f"{document.file_name} | "
                        f"{field}: {old_value} -> {value}"
                    )

                # ------------------------------------------
                # NO CHANGES REQUIRED
                # ------------------------------------------

                if not update_values:

                    unchanged_count += 1

                    continue

                # ------------------------------------------
                # UPDATE DATABASE
                # ------------------------------------------

                if not dry_run:

                    stmt = (

                        update(Document)

                        .where(
                            Document.id == document.id
                        )

                        .values(**update_values)

                    )

                    response = db.execute(stmt)

                    if response.rowcount != 1:

                        raise RuntimeError(
                            f"Update failed for "
                            f"ID {document.id}: "
                            f"rowcount={response.rowcount}"
                        )

                batch_updated += 1

            # ==================================================
            # COMMIT BATCH
            # ==================================================

            if not dry_run:

                db.commit()

                print(
                    f"Database committed: "
                    f"{batch_updated:,} documents"
                )

            updated_count += batch_updated

            print(
                f"Processed: {total_count:,} documents"
            )

        # ==================================================
        # SUMMARY
        # ==================================================

        elapsed = time.perf_counter() - start_time

        print("\n" + "=" * 60)

        if dry_run:

            print("PARSING TEST COMPLETED")

        else:

            print("PARSING COMPLETED")

        print("=" * 60)

        print(f"Total documents: {total_count:,}")

        if dry_run:

            print(f"Would update: {updated_count:,}")

        else:

            print(f"Updated documents: {updated_count:,}")

        print(f"Unchanged documents: {unchanged_count:,}")
        print(f"Unmatched documents: {unmatched_count:,}")
        print(f"Total seconds: {elapsed:.2f}")
        print(f"Total minutes: {elapsed / 60:.2f}")

        if dry_run:

            print("TEST MODE: Database was not modified.")

    except Exception as e:

        db.rollback()

        print("\nParsing failed:", e)

        raise

    finally:

        db.close()


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    parse_documents(dry_run=False)