from datetime import datetime, time

from sqlalchemy.orm import Session
from sqlalchemy import func

from models import Document


def sync_supplier_po_completed(
    db: Session,
    supplier_po,
    work_date,
):
    if not supplier_po or not work_date:
        return 0

    po_number = str(supplier_po).strip().upper()

    if not po_number:
        return 0

    completed_at = datetime.combine(
        work_date,
        time.min
    )

    documents = (
        db.query(Document)
        .filter(
            Document.document_type == "supplier_po",
            func.upper(func.trim(Document.po_number)) == po_number,
            Document.is_active.is_(True),
        )
        .all()
    )

    for document in documents:
        document.completed_at = completed_at

    return len(documents)