import os
import time
from pathlib import Path
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.dialects.postgresql import insert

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
# FOLDER CONFIGURATION
# ==================================================
first_year = 2013
current_year = datetime.now().year + 1
DOCUMENT_FOLDERS = {

   "supplier_po": [
        rf"Z:\Topnotch Group\Public\{year}\Supplier PO {year}"
        for year in range(first_year, current_year+1)
    ],

    "supplier_cert": [       
        rf"Z:\Topnotch Group\Public\{year}\Supplier Cert {year}"
                for year in range(first_year, current_year+1)
    ],

    "material_cert": [    
        rf"Z:\Topnotch Group\Public\{year}\Material Cert {year}"
                        for year in range(first_year, current_year+1)
    ],

    "cofc": [
     
        rf"Z:\Topnotch Group\Public\{year}\C of C {year}"
                                for year in range(first_year, current_year+1)
    ],

    # "drawing": [
    #     r"Z:\Public\Drawings",
    # ],

    "lot_open": [
        r"Z:\Topnotch Group\Public\Scanned Drawing with Lot",
       
    ],

    "lot_closed": [
        r"Z:\Topnotch Group\Public\AS9100\Shop Traveler\Shop Traveler Scan",
    ],
    "blueprint": [
        r"Z:\Topnotch Group\Public\Blue Print"
    ],


}

BATCH_SIZE = 500


# ==================================================
# TEST DATABASE CONNECTION
# ==================================================

def test_database():

    with engine.connect() as conn:

        result = conn.execute(
            text("SELECT current_database()")
        )

        print("Connected to database:", result.scalar())


# ==================================================
# NORMALIZE FILE PATH
# ==================================================

def normalize_path(file_path):

    return os.path.normcase(
        os.path.abspath(file_path)
    )


# ==================================================
# GET FILE METADATA
# ==================================================

def get_document_metadata(file_path, document_type):

    file = Path(file_path)

    if file.suffix.lower() != ".pdf":
        return None

    try:

        if not file.is_file():
            return None

        # Recover the original filename from the directory
        with os.scandir(file.parent) as entries:
            for entry in entries:
                if os.path.normcase(entry.name) == os.path.normcase(file.name):
                    file = Path(entry.path)
                    break

        stat = file.stat()

        return {
            "document_type": document_type,
            "file_name": file.name,
            "file_path": normalize_path(file),
            "file_size": stat.st_size,
            "modified_at": datetime.fromtimestamp(
                stat.st_mtime
            ),
        }

    except FileNotFoundError:

        print("File disappeared:", file_path)

        return None

# ==================================================
# SCAN PDF FILES
# ==================================================

def scan_pdfs(folder, document_type):

    with os.scandir(folder) as entries:

        for entry in entries:

            if entry.is_dir(follow_symlinks=False):

                yield from scan_pdfs(
                    entry.path,
                    document_type
                )

            elif (
                entry.name.lower().endswith(".pdf")
                and entry.is_file(follow_symlinks=False)
            ):

                try:

                    stat = entry.stat()

                    yield {
                        "document_type": document_type,
                        "file_name": entry.name,
                        "file_path": normalize_path(
                            entry.path
                        ),
                        "file_size": stat.st_size,
                        "modified_at": datetime.fromtimestamp(
                            stat.st_mtime
                        ),
                    }

                except FileNotFoundError:

                    print("File disappeared:", entry.path)


# ==================================================
# INSERT OR UPDATE DOCUMENTS
# ==================================================

def upsert_document(db, documents):

    if not documents:
        return

    if isinstance(documents, dict):
        documents = [documents]

    # Prevent duplicate paths in the same batch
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


# ==================================================
# INITIAL INDEXING
# ==================================================

def index_documents():

    start_time = time.perf_counter()

    total_count = 0
    skipped_folders = 0
    batch = []

    db = SessionLocal()

    try:

        for document_type, folders in DOCUMENT_FOLDERS.items():

            for folder in folders:

                if not Path(folder).is_dir():

                    print(f"\nFolder not accessible: {folder}")

                    skipped_folders += 1

                    continue

                folder_start = time.perf_counter()
                folder_count = 0

                print("\n" + "=" * 60)
                print(f"Document type: {document_type}")
                print(f"Scanning: {folder}")
                print("=" * 60)

                for document in scan_pdfs(
                    folder,
                    document_type
                ):

                    batch.append(document)

                    total_count += 1
                    folder_count += 1

                    # Save every 500 documents
                    if len(batch) >= BATCH_SIZE:

                        upsert_document(db, batch)

                        db.commit()

                        batch.clear()

                        print(
                            f"Indexed: {total_count:,} PDFs"
                        )

                # Save remaining documents
                if batch:

                    upsert_document(db, batch)

                    db.commit()

                    batch.clear()

                folder_elapsed = (
                    time.perf_counter() - folder_start
                )

                print(f"Folder PDFs: {folder_count:,}")

                print(
                    f"Scan time: {folder_elapsed:.2f} seconds"
                )

        total_elapsed = (
            time.perf_counter() - start_time
        )

        print("\n" + "=" * 60)

        if skipped_folders:
            print("INDEXING COMPLETED WITH WARNINGS")
        else:
            print("INDEXING COMPLETED")

        print("=" * 60)

        print(f"Total indexed PDFs: {total_count:,}")
        print(f"Skipped folders: {skipped_folders}")
        print(f"Total seconds: {total_elapsed:.2f}")
        print(f"Total minutes: {total_elapsed / 60:.2f}")

    except Exception as e:

        db.rollback()

        print("\nIndexing failed:", e)

        raise

    finally:

        db.close()


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    test_database()

    index_documents()