import os
import time
import logging
import threading

from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from sqlalchemy import select, delete

from database import get_db
from models import Document

from services.pdf_indexer import (
    DOCUMENT_FOLDERS,
    normalize_path,
    get_document_metadata,
)

from services.pdf_parser import parse_filename


# ==================================================
# CONFIGURATION
# ==================================================

DEBOUNCE_SECONDS = 3
RETRY_SECONDS = 10
MAX_RETRIES = 5

# Set False to prevent automatic database deletion
ALLOW_DELETE = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("pdf_monitor")

pending_events = {}
pending_lock = threading.Lock()


# ==================================================
# GET DOCUMENT TYPE
# ==================================================

def get_document_type(file_path):

    file_path = normalize_path(file_path)

    matches = []

    for document_type, folders in DOCUMENT_FOLDERS.items():

        for folder in folders:

            root = normalize_path(folder)

            try:

                if os.path.commonpath(
                    [file_path, root]
                ) == root:

                    matches.append(
                        (len(root), document_type, root)
                    )

            except ValueError:

                continue

    if not matches:
        return None, None

    # Prefer the most specific folder
    _, document_type, root = max(matches)

    return document_type, root


# ==================================================
# CHECK PDF
# ==================================================

def is_pdf(file_path):

    return Path(file_path).suffix.lower() == ".pdf"


# ==================================================
# ADD EVENT TO QUEUE
# ==================================================

def queue_event(action, file_path, old_path=None):

    file_path = normalize_path(file_path)

    if old_path:
        old_path = normalize_path(old_path)

    with pending_lock:

        previous = pending_events.get(file_path)

        # Preserve rename information
        if previous and action == "upsert":

            old_path = old_path or previous.get("old_path")

        pending_events[file_path] = {
            "action": action,
            "file_path": file_path,
            "old_path": old_path,
            "run_at": time.monotonic() + DEBOUNCE_SECONDS,
            "retries": 0,
        }


# ==================================================
# INSERT OR UPDATE DOCUMENT
# ==================================================

def sync_document(file_path, old_path=None):

    document_type, root = get_document_type(file_path)

    if not document_type:
        return

    if not Path(root).is_dir():

        raise OSError(
            f"NAS folder unavailable: {root}"
        )

    file = Path(file_path)

    if not file.is_file():

        raise FileNotFoundError(file_path)

    # Check whether the file is still being copied

    stat_before = file.stat()

    time.sleep(1)

    stat_after = file.stat()

    if (
        stat_before.st_size != stat_after.st_size
        or stat_before.st_mtime_ns != stat_after.st_mtime_ns
    ):

        raise OSError(
            f"File is still being copied: {file_path}"
        )

    # Extract metadata

    metadata = get_document_metadata(
        file_path,
        document_type
    )

    if not metadata:

        raise OSError(
            f"Cannot read file metadata: {file_path}"
        )

    # Extract PO, Lot or Part number

    parsed = parse_filename(
        metadata["file_name"],
        document_type
    )

    # Protect database column lengths

    for field, value in parsed.items():

        max_length = 50 if field == "revision" else 100

        if value and len(value) > max_length:

            logger.warning(
                "Invalid reference | %s | %s",
                field,
                metadata["file_name"]
            )

            parsed[field] = None

    db_generator = get_db()
    db = next(db_generator)

    try:

        document = db.execute(
            select(Document).where(
                Document.file_path == file_path
            )
        ).scalar_one_or_none()

        old_document = None

        if old_path and old_path != file_path:

            old_document = db.execute(
                select(Document).where(
                    Document.file_path == old_path
                )
            ).scalar_one_or_none()

        # Preserve existing ID and note when renamed

        if document is None and old_document is not None:

            document = old_document

        # ------------------------------------------
        # INSERT NEW DOCUMENT
        # ------------------------------------------

        if document is None:

            document = Document(
                **metadata,
                **parsed
            )

            db.add(document)

            action = "INSERTED"

        # ------------------------------------------
        # UPDATE EXISTING DOCUMENT
        # ------------------------------------------

        else:

            reference_changed = (
                document.file_name != metadata["file_name"]
                or document.document_type != document_type
            )

            for key, value in metadata.items():

                setattr(document, key, value)

            # Reparse only when filename or type changes

            if reference_changed:

                for key, value in parsed.items():

                    setattr(document, key, value)

            action = "UPDATED"

        # ------------------------------------------
        # HANDLE OBSOLETE SOURCE RECORD
        # ------------------------------------------

        if (
            old_document is not None
            and old_document is not document
        ):

            _, old_root = get_document_type(old_path)

            if (
                old_root
                and Path(old_root).is_dir()
            ):

                try:

                    Path(old_path).stat()

                except FileNotFoundError:

                    if old_document.note and not document.note:

                        document.note = old_document.note

                    if ALLOW_DELETE:

                        db.delete(old_document)

                    else:

                        logger.warning(
                            "Obsolete source retained | %s",
                            old_path
                        )

        db.commit()

        logger.info(
            "%s | %s | %s",
            action,
            document_type,
            metadata["file_name"]
        )

    except Exception:

        db.rollback()
        raise

    finally:

        db_generator.close()


# ==================================================
# DELETE DOCUMENT RECORD
# ==================================================

def remove_document(file_path):

    document_type, root = get_document_type(file_path)

    if not root:
        return

    # Prevent deletion when NAS is disconnected

    if not Path(root).is_dir():

        raise OSError(
            f"NAS folder unavailable: {root}"
        )

    # Check whether the file has been recreated

    try:

        Path(file_path).stat()

    except FileNotFoundError:

        pass

    else:

        sync_document(file_path)

        return

    # Safety option

    if not ALLOW_DELETE:

        logger.warning(
            "MISSING FILE - DATABASE RECORD RETAINED | %s",
            file_path
        )

        return

    db_generator = get_db()
    db = next(db_generator)

    try:

        stmt = delete(Document).where(
            Document.file_path == file_path
        )

        result = db.execute(stmt)

        db.commit()

        if result.rowcount:

            logger.info(
                "DELETED | %s",
                file_path
            )

    except Exception:

        db.rollback()
        raise

    finally:

        db_generator.close()


# ==================================================
# WATCHDOG EVENT HANDLER
# ==================================================

class PDFEventHandler(FileSystemEventHandler):

    # ------------------------------------------
    # CREATED
    # ------------------------------------------

    def on_created(self, event):

        if event.is_directory:
            return

        if is_pdf(event.src_path):

            queue_event(
                "upsert",
                event.src_path
            )

    # ------------------------------------------
    # MODIFIED
    # ------------------------------------------

    def on_modified(self, event):

        if event.is_directory:
            return

        if is_pdf(event.src_path):

            queue_event(
                "upsert",
                event.src_path
            )

    # ------------------------------------------
    # DELETED
    # ------------------------------------------

    def on_deleted(self, event):

        if event.is_directory:
            return

        if is_pdf(event.src_path):

            queue_event(
                "delete",
                event.src_path
            )

    # ------------------------------------------
    # MOVED / RENAMED
    # ------------------------------------------

    def on_moved(self, event):

        if event.is_directory:
            return

        old_path = event.src_path
        new_path = event.dest_path

        old_is_pdf = is_pdf(old_path)
        new_is_pdf = is_pdf(new_path)

        new_type, _ = get_document_type(new_path)

        # PDF renamed or moved

        if old_is_pdf and new_is_pdf and new_type:

            queue_event(
                "upsert",
                new_path,
                old_path=old_path
            )

        # PDF moved outside monitored folders

        elif old_is_pdf:

            queue_event(
                "delete",
                old_path
            )

        # Non-PDF renamed to PDF

        elif new_is_pdf and new_type:

            queue_event(
                "upsert",
                new_path
            )


# ==================================================
# PROCESS PENDING EVENTS
# ==================================================

def process_pending_events():

    now = time.monotonic()

    ready_events = []

    with pending_lock:

        for file_path, event in list(
            pending_events.items()
        ):

            if event["run_at"] <= now:

                ready_events.append(event)

                del pending_events[file_path]

    for event in ready_events:

        file_path = event["file_path"]

        try:

            if event["action"] == "delete":

                remove_document(file_path)

            else:

                sync_document(
                    file_path,
                    event.get("old_path")
                )

        except Exception as error:

            event["retries"] += 1

            if event["retries"] <= MAX_RETRIES:

                logger.warning(
                    "RETRY %s/%s | %s | %s",
                    event["retries"],
                    MAX_RETRIES,
                    file_path,
                    error
                )

                event["run_at"] = (
                    time.monotonic() + RETRY_SECONDS
                )

                with pending_lock:

                    pending_events.setdefault(
                        file_path,
                        event
                    )

            else:

                logger.error(
                    "FAILED | %s | %s",
                    file_path,
                    error
                )


# ==================================================
# START MONITOR
# ==================================================

def start_monitor(stop_event=None):

    # Allow both standalone execution and
    # execution from a FastAPI background thread

    if stop_event is None:

        stop_event = threading.Event()

    observer = Observer()

    event_handler = PDFEventHandler()

    watched_folders = set()

    print("\n" + "=" * 60)
    print("PDF DOCUMENT MONITOR")
    print("=" * 60)

    try:

        for document_type, folders in DOCUMENT_FOLDERS.items():

            for folder in folders:

                if stop_event.is_set():
                    return

                folder = normalize_path(folder)

                if folder in watched_folders:
                    continue

                if not Path(folder).is_dir():

                    logger.warning(
                        "Folder not accessible: %s",
                        folder
                    )

                    continue

                try:

                    observer.schedule(
                        event_handler,
                        folder,
                        recursive=True
                    )

                    watched_folders.add(folder)

                    logger.info(
                        "WATCHING | %s | %s",
                        document_type,
                        folder
                    )

                except Exception as error:

                    logger.error(
                        "Cannot monitor %s: %s",
                        folder,
                        error
                    )

        if not watched_folders:

            logger.error(
                "No accessible folders to monitor."
            )

            return

        if stop_event.is_set():
            return

        observer.start()

        print("\n" + "=" * 60)
        print(f"Monitoring {len(watched_folders)} folders")
        print(f"Automatic deletion: {ALLOW_DELETE}")
        print("Waiting for PDF changes...")
        print("=" * 60 + "\n")

        # ------------------------------------------
        # MAIN MONITOR LOOP
        # ------------------------------------------

        while (
            observer.is_alive()
            and not stop_event.is_set()
        ):

            process_pending_events()

            stop_event.wait(0.5)

    except KeyboardInterrupt:

        logger.info(
            "Keyboard interrupt received."
        )

        stop_event.set()

    except Exception:

        logger.exception(
            "PDF monitor failed."
        )

    finally:

        logger.info(
            "Stopping PDF monitor..."
        )

        observer.stop()

        if observer.is_alive():

            observer.join(timeout=10)

        with pending_lock:

            remaining = len(pending_events)

        if remaining:

            logger.warning(
                "%s pending events remain. "
                "Reconciliation may be required.",
                remaining
            )

        logger.info(
            "PDF monitor stopped."
        )


# ==================================================
# STANDALONE EXECUTION
# ==================================================

if __name__ == "__main__":

    start_monitor()