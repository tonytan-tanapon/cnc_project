import os
from pathlib import Path
from typing import Optional
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from sqlalchemy import select, or_, and_, func, union
from sqlalchemy.orm import Session
from datetime import datetime
from database import get_db

import fitz
import shutil
import os

from tempfile import NamedTemporaryFile
from models import (
    Document,
    ShopTravelerStep,
    ShopTravelerStepLog,
    ShopTraveler,
    ProductionLot,
    Part,
    PartRevision,
    PO,
    Customer,
)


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
class DocumentNoteUpdate(BaseModel):
    note: Optional[str] = None
class DocumentCompletedUpdate(BaseModel):
    completed_at: Optional[datetime] = None
# ==================================================
# SERIALIZE DOCUMENT
# ==================================================
# ==================================================
# DOCUMENT RELATIONSHIPS
# ==================================================

def normalize(column):
    return func.upper(func.trim(column))


def build_document_relations():

    # Supplier PO from traveler steps
    step_po = (
        select(
            normalize(
                ShopTravelerStep.supplier_po
            ).label("supplier_po"),

            ShopTraveler.lot_id.label("lot_id"),
        )
        .join(
            ShopTraveler,
            ShopTraveler.id == ShopTravelerStep.traveler_id
        )
        .where(
            func.nullif(
                func.trim(ShopTravelerStep.supplier_po), ""
            ).is_not(None)
        )
    )

    # Supplier PO from traveler step logs
    log_po = (
        select(
            normalize(
                ShopTravelerStepLog.supplier_po
            ).label("supplier_po"),

            ShopTraveler.lot_id.label("lot_id"),
        )
        .join(
            ShopTravelerStep,
            ShopTravelerStep.id == ShopTravelerStepLog.step_id
        )
        .join(
            ShopTraveler,
            ShopTraveler.id == ShopTravelerStep.traveler_id
        )
        .where(
            func.nullif(
                func.trim(ShopTravelerStepLog.supplier_po), ""
            ).is_not(None)
        )
    )

    # UNION removes duplicate PO/Lot combinations
    supplier_po_lots = union(
        step_po,
        log_po
    ).cte("supplier_po_lots")

    # Match documents using supplier PO
    supplier_documents = (
        select(
            Document.id.label("document_id"),
            supplier_po_lots.c.lot_id.label("lot_id"),
        )
        .join(
            supplier_po_lots,
            normalize(Document.po_number)
            == supplier_po_lots.c.supplier_po
        )
        .where(
            Document.document_type.in_([
                "supplier_po",
                "supplier_cert",
                "material_cert"
            ])
        )
    )

    # Match documents using lot number
    lot_documents = (
        select(
            Document.id.label("document_id"),
            ProductionLot.id.label("lot_id"),
        )
        .join(
            ProductionLot,
            normalize(Document.lot_number)
            == normalize(ProductionLot.lot_no)
        )
        .where(
            Document.document_type.in_([
                "cofc",
                "lot_open",
                "lot_closed",
            ])
        )
    )

    document_lots = union(
        supplier_documents,
        lot_documents
    ).cte("document_lots")

    # Retrieve production information
    relations = (
        select(
            document_lots.c.document_id,
            ProductionLot.id.label("lot_id"),
            ProductionLot.lot_no.label("lot_number"),

            Part.part_no.label("part_number"),

            PartRevision.rev.label("revision"),

            PO.po_number.label("customer_po"),

            Customer.code.label("customer_code"),

            Customer.name.label("customer_name"),
        )
        .select_from(document_lots)
        .join(
            ProductionLot,
            ProductionLot.id == document_lots.c.lot_id
        )
        .outerjoin(
            Part,
            Part.id == ProductionLot.part_id
        )
        .outerjoin(
            PartRevision,
            and_(
                PartRevision.id
                == ProductionLot.part_revision_id,

                PartRevision.part_id
                == ProductionLot.part_id,
            )
        )
        .outerjoin(
            PO,
            PO.id == ProductionLot.po_id
        )
        .outerjoin(
            Customer,
            Customer.id == PO.customer_id
        )
        .distinct()
    )

    return relations.subquery("document_relations")


# ==================================================
# LOAD DOCUMENT RELATIONSHIPS
# ==================================================

def load_document_relations(db, document_ids):

    if not document_ids:
        return {}

    relations = build_document_relations()

    stmt = (
        select(relations)
        .where(
            relations.c.document_id.in_(document_ids)
        )
        .order_by(
            relations.c.document_id,
            relations.c.lot_number,
        )
    )

    rows = db.execute(stmt).mappings().all()

    result = {}

    for row in rows:

        document_id = row["document_id"]

        result.setdefault(document_id, []).append({
            "lot_id": row["lot_id"],
            "lot_number": row["lot_number"],
            "part_number": row["part_number"],
            "revision": row["revision"],
            "customer_po": row["customer_po"],
            "customer_code": row["customer_code"],
            "customer_name": row["customer_name"],
        })

    return result

# ==================================================
# RECOVER ORIGINAL WINDOWS PATH
# ==================================================

def get_original_path(file_path):

    if not file_path:
        return file_path

    try:

        path = Path(os.path.abspath(file_path))

        current = Path(path.anchor.upper())

        for part in path.parts[1:]:

            with os.scandir(current) as entries:

                actual_name = next(
                    (
                        entry.name
                        for entry in entries
                        if os.path.normcase(entry.name)
                        == os.path.normcase(part)
                    ),
                    None
                )

            if actual_name is None:
                return file_path

            current = current / actual_name

        return str(current)

    except OSError:

        return file_path
# ==================================================
# SERIALIZE DOCUMENT
# ==================================================

def serialize_document(document, relations=None):

    relations = relations or []

    def get_values(field, fallback=None):

        if not relations:
            return fallback or ""

        values = [
            str(row.get(field) or "")
            for row in relations
        ]

        if not any(values):
            return fallback or ""

        # Keep the values aligned with each lot
        return "\n".join(values)

    return {
        "id": document.id,

        "document_type": document.document_type,

        "po_number": document.po_number,

        "lot_number": get_values(
            "lot_number",
            document.lot_number
        ),

        "part_number": get_values(
            "part_number",
            document.part_number
        ),

        "revision": get_values(
            "revision",
            document.revision
        ),

        "customer_po": get_values("customer_po"),

        "customer_code": get_values("customer_code"),

        "customer_name": get_values("customer_name"),

        "relations": relations,

        "file_name": document.file_name,
        "file_path": get_original_path(document.file_path),


        "file_size": document.file_size,

        "modified_at": document.modified_at,

        "indexed_at": document.indexed_at,

        "note": document.note,
        "completed_at": (
        document.completed_at.isoformat()
        if document.completed_at
        else None
    ),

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

    customer: Optional[str] = None,

    customer_po: Optional[str] = None,

    sorters: Optional[str] = None,

    page: int = Query(default=1, ge=1),

    size: int = Query(default=100, ge=1, le=500),

    db: Session = Depends(get_db)

):

    relations = build_document_relations()

    stmt = select(Document)

    # Check whether a document has matching relations
    def related_exists(*conditions):

        return (
            select(1)
            .select_from(relations)
            .where(
                relations.c.document_id == Document.id,
                *conditions
            )
            .correlate(Document)
            .exists()
        )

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

                related_exists(
                    or_(
                        relations.c.lot_number.ilike(keyword),

                        relations.c.part_number.ilike(keyword),

                        relations.c.revision.ilike(keyword),

                        relations.c.customer_po.ilike(keyword),

                        relations.c.customer_code.ilike(keyword),

                        relations.c.customer_name.ilike(keyword),
                    )
                )
            )
        )

    # --------------------------------------------------
    # FILTER DOCUMENT TYPE
    # --------------------------------------------------

    if document_type:

        selected_types = [
            value.strip()
            for value in document_type.split(",")
            if value.strip()
        ]

        stmt = stmt.where(
            Document.document_type.in_(selected_types)
        )

    # --------------------------------------------------
    # FILTER SUPPLIER PO NUMBER
    # --------------------------------------------------

    if po_number:

        stmt = stmt.where(
            normalize(Document.po_number)
            == po_number.strip().upper()
        )

    # --------------------------------------------------
    # FILTER PRODUCTION REFERENCES
    # --------------------------------------------------

    relation_filters = []
    document_filters = []

    if lot_number:

        value = lot_number.strip().upper()

        relation_filters.append(
            normalize(relations.c.lot_number) == value
        )

        document_filters.append(
            normalize(Document.lot_number) == value
        )

    if part_number:

        value = part_number.strip().upper()

        relation_filters.append(
            normalize(relations.c.part_number) == value
        )

        document_filters.append(
            normalize(Document.part_number) == value
        )

    if revision:

        value = revision.strip().upper()

        relation_filters.append(
            normalize(relations.c.revision) == value
        )

        document_filters.append(
            normalize(Document.revision) == value
        )

    if customer:

        value = customer.strip().upper()

        relation_filters.append(
            or_(
                normalize(relations.c.customer_code) == value,
                normalize(relations.c.customer_name) == value,
            )
        )

    if customer_po:

        value = customer_po.strip().upper()

        relation_filters.append(
            normalize(relations.c.customer_po) == value
        )

    if relation_filters:

        if document_filters and not customer and not customer_po:

            stmt = stmt.where(
                or_(
                    related_exists(*relation_filters),

                    and_(
                        ~related_exists(),
                        *document_filters
                    )
                )
            )

        else:

            stmt = stmt.where(
                related_exists(*relation_filters)
            )

    # --------------------------------------------------
    # COUNT TOTAL DOCUMENTS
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

    # --------------------------------------------------
    # SERVER-SIDE SORTING
    # --------------------------------------------------

    allowed_sort_columns = {
        "id": Document.id,
        "document_type": Document.document_type,
        "po_number": Document.po_number,
        "lot_number": Document.lot_number,
        "part_number": Document.part_number,
        "revision": Document.revision,
        "file_name": Document.file_name,
        "file_path": Document.file_path,
        "file_size": Document.file_size,
        "created_at": Document.created_at,
        "modified_at": Document.modified_at,
        "indexed_at": Document.indexed_at,
        "completed_at": Document.completed_at,
        "note": Document.note,
        "updated_at": Document.updated_at,
    }

    order_clauses = []

    if sorters:
        try:
            sort_list = json.loads(sorters)

            if not isinstance(sort_list, list):
                raise ValueError("Invalid sorters")

            for sorter in sort_list:

                if not isinstance(sorter, dict):
                    continue

                field = sorter.get("field")
                direction = sorter.get("dir", "asc")

                column = allowed_sort_columns.get(field)

                if column is None:
                    continue

                if direction == "desc":
                    order_clauses.append(
                        column.desc().nulls_last()
                    )

                elif direction == "asc":
                    order_clauses.append(
                        column.asc().nulls_last()
                    )

        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Invalid sorting parameters"
            )

    # Default sorting and stable pagination
    order_clauses.append(Document.id.desc())

    stmt = stmt.order_by(*order_clauses)

    # --------------------------------------------------
    # PAGINATION
    # --------------------------------------------------

    offset = (page - 1) * size

    stmt = (
        stmt
        .offset(offset)
        .limit(size)
    )

    documents = db.execute(
        stmt
    ).scalars().all()

    # --------------------------------------------------
    # LOAD RELATED PRODUCTION DATA
    # --------------------------------------------------

    document_ids = [
        document.id
        for document in documents
    ]

    relation_map = load_document_relations(
        db,
        document_ids
    )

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
            serialize_document(
                document,
                relation_map.get(document.id, [])
            )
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

    relation_map = load_document_relations(
        db,
        [document.id]
    )

    return serialize_document(
        document,
        relation_map.get(document.id, [])
    )

# ==================================================
# UPDATE DOCUMENT NOTE
# ==================================================

@router.patch("/{document_id}/note")
def update_document_note(
    document_id: int,
    payload: DocumentNoteUpdate,
    db: Session = Depends(get_db)
):

    document = db.get(Document, document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    document.note = payload.note

    db.commit()
    db.refresh(document)

    return {
        "id": document.id,
        "note": document.note
    }


# ==================================================
# UPDATE DOCUMENT COMPLETED DATE
# ==================================================

@router.patch("/{document_id}/completed")
def update_document_completed(
    document_id: int,
    payload: DocumentCompletedUpdate,
    db: Session = Depends(get_db)
):

    document = db.get(Document, document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    document.completed_at = payload.completed_at

    db.commit()
    db.refresh(document)

    return {
        "id": document.id,
        "completed_at": document.completed_at
    }


# ==================================================
# STAMP COMPLETED DATE ON PDF
# ==================================================

@router.post("/{document_id}/stamp-completed")
def stamp_document_completed(
    document_id: int,
    db: Session = Depends(get_db),
):

    document = db.get(Document, document_id)

    if not document:
        raise HTTPException(404, "Document not found")

    if not document.completed_at:
        raise HTTPException(
            400,
            "Please select Completed Date first"
        )

    file_path = get_safe_file_path(document)

    stamp_text = (
        f"Completed "
        f"{document.completed_at.strftime('%b %d, %Y')}"
    )

    temp_path = None

    try:

        with fitz.open(str(file_path)) as doc:

            if doc.needs_pass:
                raise HTTPException(
                    400, "PDF is password protected"
                )

            if doc.get_sigflags() > 0:
                raise HTTPException(
                    400, "PDF may contain digital signatures"
                )

            if len(doc) == 0:
                raise HTTPException(400, "PDF has no pages")

            page = doc[0]

            # ======================================
            # REMOVE PREVIOUS COMPLETED STAMP
            # ======================================

            for annot in list(page.annots() or []):

                if annot.info.get("subject") == "TQW_COMPLETED":
                    page.delete_annot(annot)

            # ======================================
            # STAMP POSITION
            # ======================================

            width = page.cropbox.width
            stamp_width = 200

            rect = fitz.Rect(
                (width - stamp_width) / 2,
                80,
                (width + stamp_width) / 2,
                110
)

            # ======================================
            # ADD COMPLETED STAMP
            # ======================================

            annot = page.add_freetext_annot(
                rect,
                stamp_text,
                fontsize=14,
                fontname="Helv",
                text_color=(0, 0, 1),
            )

            annot.set_info(
                title="TQW",
                subject="TQW_COMPLETED"
            )

            annot.set_flags(fitz.PDF_ANNOT_IS_PRINT)
            annot.update()

            # ======================================
            # SAVE TEMPORARY PDF
            # ======================================

            with NamedTemporaryFile(
                suffix=".tmp",
                dir=file_path.parent,
                delete=False
            ) as tmp:
                temp_path = Path(tmp.name)

            doc.save(
                str(temp_path),
                garbage=4,
                deflate=True
            )

        # ======================================
        # BACKUP ORIGINAL PDF
        # ======================================

        backup_path = file_path.with_suffix(".pdf.bak")

        if not backup_path.exists():
            shutil.copy2(file_path, backup_path)

        # ======================================
        # REPLACE ORIGINAL PDF
        # ======================================

        os.replace(temp_path, file_path)

        return {
            "success": True,
            "id": document.id,
            "completed_at": document.completed_at,
            "stamp_text": stamp_text,
        }

    except HTTPException:
        raise

    except PermissionError:
        raise HTTPException(
            409,
            "PDF is locked or permission denied"
        )

    except Exception as error:
        print("Stamp error:", error)

        raise HTTPException(
            500,
            "Unable to stamp PDF"
        )

    finally:

        if temp_path and temp_path.exists():
            temp_path.unlink()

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