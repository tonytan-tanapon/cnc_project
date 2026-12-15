from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from sqlalchemy import select, or_, func
from sqlalchemy.orm import Session

from database import get_db
from models import Document


router = APIRouter(
    prefix="/documents",
    tags=["documents"]
)


# ==================================================
# CONFIGURATION
# ==================================================

ALLOWED_ROOTS = [
    Path(r"Z:\Topnotch Group\Public"),
    Path(r"Z:\Public\Drawings"),
]


# ==================================================
# SERIALIZE DOCUMENT
# ==================================================

def serialize_document(document):

    return {
        "id": document.id,
        "document_type": document.document_type,
        "po_number": document.po_number,
        "lot_number": document.lot_number,
        "part_number": document.part_number,
        "revision": document.revision,
        "file_name": document.file_name,
        "file_size": document.file_size,
        "modified_at": document.modified_at,
        "indexed_at": document.indexed_at,
        "note": document.note,

        "preview_url": (
            f"/api/v1/documents/{document.id}/preview"
        ),

        "download_url": (
            f"/api/v1/documents/{document.id}/download"
        ),
    }


# ==================================================
# VALIDATE FILE PATH
# ==================================================

def get_safe_file_path(document):

    try:
        file_path = Path(
            document.file_path
        ).resolve(strict=True)

    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="PDF file not found"
        )

    except OSError:
        raise HTTPException(
            status_code=503,
            detail="File storage is unavailable"
        )

    # Check allowed directories

    allowed = False

    for root in ALLOWED_ROOTS:

        try:
            file_path.relative_to(root.resolve())

            allowed = True
            break

        except (ValueError, OSError):
            continue

    if not allowed:
        raise HTTPException(
            status_code=403,
            detail="File access denied"
        )

    # Only allow PDF files

    if file_path.suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=403,
            detail="Only PDF files are allowed"
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="PDF file not found"
        )

    return file_path


# ==================================================
# GET DOCUMENT TYPES
# ==================================================

@router.get("/types")
def get_document_types(
    db: Session = Depends(get_db)
):

    stmt = (
        select(Document.document_type)
        .where(Document.document_type.is_not(None))
        .distinct()
        .order_by(Document.document_type)
    )

    return db.execute(stmt).scalars().all()


# ==================================================
# SEARCH DOCUMENTS
# ==================================================

@router.get("")
def get_documents(

    q: Optional[str] = None,

    document_type: Optional[str] = None,

    po_number: Optional[str] = None,

    lot_number: Optional[str] = None,

    part_number: Optional[str] = None,

    revision: Optional[str] = None,

    page: int = Query(default=1, ge=1),

    size: int = Query(default=100, ge=1, le=500),

    db: Session = Depends(get_db)

):

    stmt = select(Document)

    # --------------------------------------------------
    # GENERAL SEARCH
    # --------------------------------------------------

    if q and q.strip():

        keyword = f"%{q.strip()}%"

        stmt = stmt.where(
            or_(
                Document.file_name.ilike(keyword),
                Document.po_number.ilike(keyword),
                Document.lot_number.ilike(keyword),
                Document.part_number.ilike(keyword),
                Document.revision.ilike(keyword),
            )
        )

    # --------------------------------------------------
    # FILTER DOCUMENT TYPE
    # --------------------------------------------------

    if document_type:

        stmt = stmt.where(
            Document.document_type
            == document_type.strip().lower()
        )

    # --------------------------------------------------
    # FILTER PO NUMBER
    # --------------------------------------------------

    if po_number:

        stmt = stmt.where(
            Document.po_number
            == po_number.strip().upper()
        )

    # --------------------------------------------------
    # FILTER LOT NUMBER
    # --------------------------------------------------

    if lot_number:

        stmt = stmt.where(
            Document.lot_number
            == lot_number.strip().upper()
        )

    # --------------------------------------------------
    # FILTER PART NUMBER
    # --------------------------------------------------

    if part_number:

        stmt = stmt.where(
            Document.part_number
            == part_number.strip().upper()
        )

    # --------------------------------------------------
    # FILTER REVISION
    # --------------------------------------------------

    if revision:

        stmt = stmt.where(
            Document.revision
            == revision.strip().upper()
        )

    # --------------------------------------------------
    # COUNT TOTAL RECORDS
    # --------------------------------------------------

    count_stmt = (
        select(func.count())
        .select_from(stmt.subquery())
    )

    total = db.execute(
        count_stmt
    ).scalar_one()

    # --------------------------------------------------
    # PAGINATION
    # --------------------------------------------------

    offset = (page - 1) * size

    stmt = (
        stmt
        .order_by(Document.id.desc())
        .offset(offset)
        .limit(size)
    )

    documents = db.execute(
        stmt
    ).scalars().all()

    last_page = max(
        1,
        (total + size - 1) // size
    )

    return {
        "total": total,
        "page": page,
        "size": size,
        "last_page": last_page,
        "last_row": total,

        "data": [
            serialize_document(document)
            for document in documents
        ],
    }


# ==================================================
# GET SINGLE DOCUMENT
# ==================================================

@router.get("/{document_id}")
def get_document(

    document_id: int,

    db: Session = Depends(get_db)

):

    document = db.get(
        Document,
        document_id
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    return serialize_document(document)


# ==================================================
# PREVIEW PDF
# ==================================================

@router.get("/{document_id}/preview")
def preview_document(

    document_id: int,

    db: Session = Depends(get_db)

):

    document = db.get(
        Document,
        document_id
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    file_path = get_safe_file_path(document)

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=document.file_name,
        content_disposition_type="inline",

        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        }
    )


# ==================================================
# DOWNLOAD PDF
# ==================================================

@router.get("/{document_id}/download")
def download_document(

    document_id: int,

    db: Session = Depends(get_db)

):

    document = db.get(
        Document,
        document_id
    )

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    file_path = get_safe_file_path(document)

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=document.file_name,
        content_disposition_type="attachment",

        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        }
    )