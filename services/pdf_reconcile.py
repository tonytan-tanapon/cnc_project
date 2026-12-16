import logging
import time

from pathlib import Path
from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert

from database import get_db
from models import Document

from services.pdf_indexer import (
    DOCUMENT_FOLDERS,
    normalize_path,
    scan_pdfs,
)

from services.pdf_parser import parse_filename


logger = logging.getLogger("pdf_reconcile")

BATCH_SIZE = 500
ALLOW_DELETE = True


# --------------------------------------------------
# Insert or update documents
# --------------------------------------------------

def save_documents(db, documents):

    if not documents:
        return

    documents = list({
        doc["file_path"]: doc
        for doc in documents
    }.values())

    stmt = insert(Document).values(documents)

    stmt = stmt.on_conflict_do_update(
        index_elements=["file_path"],
        set_={
            "file_name": stmt.excluded.file_name,
            "document_type": stmt.excluded.document_type,
            "file_size": stmt.excluded.file_size,
            "modified_at": stmt.excluded.modified_at,
        }
    )

    db.execute(stmt)
    db.commit()


# --------------------------------------------------
# Parse document filename
# --------------------------------------------------

def prepare_document(metadata):

    parsed = parse_filename(
        metadata["file_name"],
        metadata["document_type"]
    )

    for field, value in parsed.items():

        max_length = 50 if field == "revision" else 100

        if value and len(value) > max_length:
            parsed[field] = None

    return {
        **metadata,
        **parsed
    }


# --------------------------------------------------
# Main reconciliation
# --------------------------------------------------

def reconcile_documents():

    start_time = time.perf_counter()

    print("\n" + "=" * 60)
    print("PDF DOCUMENT RECONCILIATION")
    print("=" * 60)

    stats = {
        "scanned": 0,
        "inserted": 0,
        "updated": 0,
        "unchanged": 0,
        "missing": 0,
        "deleted": 0,
        "skipped_folders": 0,
        "failed_folders": 0,
    }

    db_generator = get_db()
    db = next(db_generator)

    try:

        # ------------------------------------------
        # Load existing document metadata
        # ------------------------------------------

        rows = db.execute(
            select(
                Document.file_path,
                Document.file_name,
                Document.file_size,
                Document.modified_at,
                Document.document_type,
            )
        ).all()

        existing_documents = {
            normalize_path(row.file_path): row
            for row in rows
        }

        db.commit()

        print(
            f"Database records: "
            f"{len(existing_documents):,}"
        )

        # ------------------------------------------
        # Scan configured folders
        # ------------------------------------------

        for document_type, folders in DOCUMENT_FOLDERS.items():

            for folder in folders:

                folder = normalize_path(folder)

                if not Path(folder).is_dir():

                    stats["skipped_folders"] += 1

                    print(f"SKIPPED | {folder}")

                    continue

                print("\n" + "-" * 60)
                print(f"Scanning: {folder}")
                print(f"Document type: {document_type}")

                folder_start = time.perf_counter()

                found_paths = set()
                batch = []

                pending_inserted = 0
                pending_updated = 0

                try:

                    for metadata in scan_pdfs(
                        folder,
                        document_type
                    ):

                        file_path = metadata["file_path"]

                        found_paths.add(file_path)

                        stats["scanned"] += 1

                        existing = existing_documents.get(
                            file_path
                        )

                        # --------------------------
                        # New PDF
                        # --------------------------

                        if existing is None:

                            batch.append(
                                prepare_document(metadata)
                            )

                            pending_inserted += 1

                            print(
                                f"NEW | "
                                f"{metadata['file_name']}"
                            )

                        # --------------------------
                        # Changed PDF
                        # --------------------------

                        elif (
                            existing.file_size
                            != metadata["file_size"]

                            or existing.modified_at
                            != metadata["modified_at"]

                            or existing.file_name
                            != metadata["file_name"]

                            or existing.document_type
                            != metadata["document_type"]
                        ):

                            batch.append(
                                prepare_document(metadata)
                            )

                            pending_updated += 1

                            print(
                                f"CHANGED | "
                                f"{metadata['file_name']}"
                            )

                        # --------------------------
                        # Unchanged PDF
                        # --------------------------

                        else:

                            stats["unchanged"] += 1

                        # --------------------------
                        # Save batch
                        # --------------------------

                        if len(batch) >= BATCH_SIZE:

                            save_documents(db, batch)

                            stats["inserted"] += pending_inserted
                            stats["updated"] += pending_updated

                            batch.clear()

                            pending_inserted = 0
                            pending_updated = 0

                    # Save remaining documents

                    if batch:

                        save_documents(db, batch)

                        stats["inserted"] += pending_inserted
                        stats["updated"] += pending_updated

                        batch.clear()

                    # ------------------------------
                    # Check missing PDFs
                    # ------------------------------

                    if not Path(folder).is_dir():
                        raise OSError(
                            f"Folder disconnected: {folder}"
                        )

                    folder_prefix = folder.rstrip("\\/") + "\\"

                    for file_path in existing_documents:

                        if not file_path.startswith(
                            folder_prefix
                        ):
                            continue

                        if file_path in found_paths:
                            continue

                        # Verify before reporting missing

                        try:

                            Path(file_path).stat()

                        except FileNotFoundError:

                            stats["missing"] += 1

                            print(f"MISSING | {file_path}")

                            if ALLOW_DELETE:

                                # Verify NAS folder is still accessible
                                if not Path(folder).is_dir():
                                    raise OSError(
                                        f"Folder disconnected: {folder}"
                                    )

                                # Verify file is still missing
                                try:
                                    Path(file_path).stat()

                                except FileNotFoundError:

                                    stmt = delete(Document).where(
                                        Document.file_path ==
                                        existing_documents[file_path].file_path
                                    )

                                    result = db.execute(stmt)
                                    db.commit()

                                    stats["deleted"] += result.rowcount

                                    print(f"DELETED DB RECORD | {file_path}")

                        except OSError as error:

                            print(
                                f"UNAVAILABLE | "
                                f"{file_path} | {error}"
                            )

                    elapsed = (
                        time.perf_counter()
                        - folder_start
                    )

                    print(
                        f"Folder completed: "
                        f"{len(found_paths):,} PDFs"
                    )

                    print(
                        f"Scan time: {elapsed:.2f} seconds"
                    )

                except Exception as error:

                    db.rollback()

                    stats["failed_folders"] += 1

                    logger.exception(
                        "Folder reconciliation failed: %s",
                        folder
                    )

        # ------------------------------------------
        # Summary
        # ------------------------------------------

        elapsed = time.perf_counter() - start_time

        print("\n" + "=" * 60)

        if (
            stats["failed_folders"]
            or stats["skipped_folders"]
        ):
            print("RECONCILIATION COMPLETED WITH WARNINGS")
        else:
            print("RECONCILIATION COMPLETED")

        print("=" * 60)

        print(f"Scanned PDFs:     {stats['scanned']:,}")
        print(f"New PDFs:         {stats['inserted']:,}")
        print(f"Updated PDFs:     {stats['updated']:,}")
        print(f"Unchanged PDFs:   {stats['unchanged']:,}")
        print(f"Missing PDFs:     {stats['missing']:,}")
        print(f"Deleted records:  {stats['deleted']:,}")
        print(f"Skipped folders:  {stats['skipped_folders']:,}")
        print(f"Failed folders:   {stats['failed_folders']:,}")

        print(f"Total seconds:    {elapsed:.2f}")
        print(f"Total minutes:    {elapsed / 60:.2f}")

        print("=" * 60)

        return stats

    except Exception:

        db.rollback()

        logger.exception("PDF reconciliation failed")

        raise

    finally:

        db_generator.close()


# --------------------------------------------------
# Manual execution
# --------------------------------------------------

if __name__ == "__main__":

    reconcile_documents()