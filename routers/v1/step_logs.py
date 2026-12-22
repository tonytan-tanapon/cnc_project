from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import log
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
from sqlalchemy.exc import SQLAlchemyError

from database import get_db
from models import ShopTravelerStepLog
from pydantic import BaseModel
from datetime import date
from utils.step_utils import calculate_step_status
from decimal import Decimal
from services.lot_service import update_completed_qty
from services.inventory_service import rebuild_inventory
from services.document_service import sync_supplier_po_completed

router = APIRouter(prefix="/step-logs", tags=["step-logs"])


# =======================
# GET
# =======================
from typing import List


def recalc_step_status(db: Session, step_id: int):
    from models import ShopTravelerStep

    step = db.get(ShopTravelerStep, step_id)
    if not step:
        return

    # 🔥 total from logs
    total_accept = sum(l.qty_accept or 0 for l in step.logs)
    total_reject = sum(l.qty_reject or 0 for l in step.logs)

    # 🔥 RECEIVE FIX
    if step.seq == 1:
        receive = sum(
            (l.qty_accept or 0) + (l.qty_reject or 0)
            for l in (step.logs or [])
        )

    else:
        prev_step = (
            db.query(ShopTravelerStep)
            .filter(
                ShopTravelerStep.traveler_id == step.traveler_id,
                ShopTravelerStep.seq < step.seq
            )
            .order_by(ShopTravelerStep.seq.desc())
            .first()
        )

        if prev_step:
            receive = sum((l.qty_accept or 0)  for l in prev_step.logs)
        else:
            receive = 0

    # 🔥 STEP 1 SPECIAL LOGIC
    is_first = (step.seq == 1)

    latest_po = None

    if step.logs:

        latest_log = sorted(
            step.logs,
            key=lambda l: (
                l.work_date or datetime.min.date(),
                l.id or 0
            )
        )[-1]

        latest_po = latest_log.supplier_po

    # 🔥 previous step
    prev_step = (
        db.query(ShopTravelerStep)
        .filter(
            ShopTravelerStep.traveler_id == step.traveler_id,
            ShopTravelerStep.seq < step.seq
        )
        .order_by(ShopTravelerStep.seq.desc())
        .first()
    )

    step.status = calculate_step_status(
        receive,
        total_accept,
        total_reject,
        is_first,
        step.input_mode,
        latest_po,
        prev_step.step_code if prev_step else None,
    )
    print(
        "STATUS CHECK:",
        step.input_mode,
        latest_po
    )
    print(f"Recalculated step {step.id} status: {step.status} (receive={receive}, accept={total_accept}, reject={total_reject})")

    db.commit()
    db.refresh(step)

class StepLogOut(BaseModel):
    id: int
    step_id: int
    qty_accept: Decimal
    qty_reject: Decimal
    work_date: date

    operator_id: Optional[int] = None
    machine_id: Optional[int] = None

    operator_name: Optional[str] = None
    operator_nickname: Optional[str] = None
    machine_name: Optional[str] = None
    note: Optional[str] = None

    supplier_po: Optional[str] = None
    supplier_name: Optional[str] = None
    supplier_lot: Optional[str] = None

    supplier_send_date: Optional[date] = None
    supplier_receive_date: Optional[date] = None
     
    material_size: Optional[str] = None
    material_length: Optional[str] = None
    material_qty: Optional[Decimal] = None
    material_uom: Optional[str] = None
    material_type: Optional[str] = None


    class Config:
        from_attributes = True

@router.get("", response_model=List[StepLogOut])
def get_step_logs(
    step_id: Optional[int] = Query(None),
    db: Session = Depends(get_db)
):
    q = db.query(ShopTravelerStepLog)

    if step_id:
        q = q.filter(ShopTravelerStepLog.step_id == step_id)

    logs = q.order_by(ShopTravelerStepLog.work_date.desc()).all()

    # 🔥 ADD THIS BLOCK (CRITICAL)
    for log in logs:
        log.operator_name = log.operator.name if log.operator else None
        log.operator_nickname = log.operator.nickname if log.operator else None
        log.machine_name = log.machine.code if log.machine else None

    return logs

# =======================
# CREATE (NO UPSERT)
# =======================
# @router.post("",
#     response_model=StepLogOut)
# def create_step_log(payload: dict, db: Session = Depends(get_db)):
#     try:
#         print("CREATE PAYLOAD:", payload)

#         # =========================
#         # STEP
#         # =========================
#         step_id = payload.get("step_id")
#         if not step_id:
#             raise HTTPException(400, "step_id is required")

#         from models import ShopTravelerStep

#         step = db.get(ShopTravelerStep, step_id)
#         if not step:
#             raise HTTPException(404, "Step not found")

#         # =========================
#         # DATE
#         # =========================
#         import pytz

#         work_date_str = payload.get("work_date")

#         if work_date_str:
#             try:
#                 work_date = datetime.fromisoformat(work_date_str).date()
#             except ValueError:
#                 raise HTTPException(400, "Invalid work_date format")
#         else:
#             la = pytz.timezone("America/Los_Angeles")
#             work_date = datetime.now(la).date()

#         # =========================
#         # 🔥 INCOMING FIRST (IMPORTANT)
#         # =========================
#         incoming_accept = Decimal(str(payload.get("qty_accept") or 0))
#         incoming_reject = Decimal(str(payload.get("qty_reject") or 0))

#         if incoming_accept < 0 or incoming_reject < 0:
#             raise HTTPException(400, "qty_accept / qty_reject must be >= 0")

#         # =========================
#         # 🔥 CALCULATE RECEIVE
#         # =========================
#         if step.seq == 1:
#             receive = None   # Step 1 → no limit
#         else:
#             prev_step = db.query(ShopTravelerStep)\
#                 .filter(
#                     ShopTravelerStep.traveler_id == step.traveler_id,
#                     ShopTravelerStep.seq < step.seq
#                 )\
#                 .order_by(ShopTravelerStep.seq.desc())\
#                 .first()

#             receive = sum(
#                 (Decimal(l.qty_accept or 0) + Decimal(l.qty_reject or 0))
#                 for l in (prev_step.logs or [])
#             ) if prev_step else Decimal("0")

#         # =========================
#         # FLEXIBLE MODE
#         # =========================
#         # Allow operators to input freely
#         # even if qty exceeds previous OP receive.
#         # Real production environments often
#         # require late logging / rework / merge lots.

#         existing_logs = step.logs or []

#         total_accept = sum(
#             Decimal(l.qty_accept or 0)
#             for l in existing_logs
#         )

#         total_reject = sum(
#             Decimal(l.qty_reject or 0)
#             for l in existing_logs
#         )

#         total_accept += incoming_accept
#         total_reject += incoming_reject

#         if receive is not None and (total_accept + total_reject > receive):

#             print(
#                 f"WARNING FLEXIBLE MODE: "
#                 f"Step {step.id} exceeds receive. "
#                 f"Receive={receive}, "
#                 f"Total={total_accept + total_reject}"
#             )

#         # =========================
#         # UPSERT (BY DATE)
#         # =========================
#         existing = db.query(ShopTravelerStepLog).filter(
#             ShopTravelerStepLog.step_id == step_id,
#             ShopTravelerStepLog.work_date == work_date
#         ).first()

#         if existing:
#             print("Updating existing log")

#             existing.qty_accept = incoming_accept
#             existing.qty_reject = incoming_reject
#             existing.operator_id = payload.get("operator_id")
#             existing.machine_id = payload.get("machine_id")
#             existing.note = payload.get("note")
#             existing.supplier_po = payload.get("supplier_po")
#             existing.supplier_name = payload.get("supplier_name")
#             existing.supplier_lot = payload.get("supplier_lot")

#             existing.supplier_send_date = payload.get("supplier_send_date")
#             existing.supplier_receive_date = payload.get("supplier_receive_date")

#             existing.material_size = payload.get("material_size")
#             existing.material_length = payload.get("material_length")
#             existing.material_uom = payload.get("material_uom")
#             existing.material_type = payload.get("material_type")

#             db.commit()
#             db.refresh(existing)

#             # recalc_step_status(db, step_id)
#             db.commit()

#             return existing

#         # =========================
#         # CREATE NEW
#         # =========================
#         log = ShopTravelerStepLog(

#         step_id=step_id,

#         qty_accept=incoming_accept,
#         qty_reject=incoming_reject,

#         work_date=work_date,

#         operator_id=payload.get("operator_id"),
#         machine_id=payload.get("machine_id"),

#         note=payload.get("note"),

#         supplier_po=payload.get("supplier_po"),
#         supplier_name=payload.get("supplier_name"),
#         supplier_lot=payload.get("supplier_lot"),

#         supplier_send_date=payload.get("supplier_send_date"),
#         supplier_receive_date=payload.get("supplier_receive_date"),

#         material_size=payload.get("material_size"),
#         material_length=payload.get("material_length"),
#         material_uom=payload.get("material_uom"),
#         material_type=payload.get("material_type"),
#         material_qty=payload.get("material_qty"),
#     )
#         db.add(log)
#         db.commit()
#         db.refresh(log)

#         recalc_step_status(db, step_id)
#         db.commit()

#         return log

#     except HTTPException:
#         raise

#     except Exception as e:
#         db.rollback()
#         print("ERROR:", str(e))
#         raise HTTPException(500, str(e))


@router.post(
    "",
    response_model=StepLogOut
)
def create_step_log(
    payload: dict,
    db: Session = Depends(get_db)
):
    try:

        # Normalize Supplier PO
        if isinstance(payload.get("supplier_po"), str):
            payload["supplier_po"] = (
                payload["supplier_po"].strip() or None
            )

        print("CREATE PAYLOAD:", payload)

        # =========================
        # STEP
        # =========================
        step_id = payload.get("step_id")

        if not step_id:
            raise HTTPException(
                400,
                "step_id is required"
            )

        from models import ShopTravelerStep

        step = db.get(
            ShopTravelerStep,
            step_id
        )

        if not step:
            raise HTTPException(
                404,
                "Step not found"
            )

        # =========================
        # DATE
        # =========================
        import pytz

        work_date_str = payload.get(
            "work_date"
        )

        if work_date_str:

            try:

                work_date = (
                    datetime
                    .fromisoformat(work_date_str)
                    .date()
                )

            except ValueError:

                raise HTTPException(
                    400,
                    "Invalid work_date format"
                )

        else:

            la = pytz.timezone(
                "America/Los_Angeles"
            )

            work_date = (
                datetime.now(la).date()
            )

        # =========================
        # QTY
        # =========================
        incoming_accept = Decimal(
            str(
                payload.get("qty_accept") or 0
            )
        )

        incoming_reject = Decimal(
            str(
                payload.get("qty_reject") or 0
            )
        )

        if (
            incoming_accept < 0 or
            incoming_reject < 0
        ):
            raise HTTPException(
                400,
                "qty_accept / qty_reject must be >= 0"
            )

        # =========================
        # RECEIVE
        # =========================
        if step.seq == 1:

            receive = None

        else:

            prev_step = (
                db.query(ShopTravelerStep)
                .filter(
                    ShopTravelerStep.traveler_id == step.traveler_id,
                    ShopTravelerStep.seq < step.seq
                )
                .order_by(
                    ShopTravelerStep.seq.desc()
                )
                .first()
            )

            receive = sum(
                (
                    Decimal(l.qty_accept or 0) +
                    Decimal(l.qty_reject or 0)
                )
                for l in (
                    prev_step.logs or []
                )
            ) if prev_step else Decimal("0")

        # =========================
        # FLEXIBLE MODE
        # =========================
        existing_logs = (
            step.logs or []
        )

        total_accept = sum(
            Decimal(l.qty_accept or 0)
            for l in existing_logs
        )

        total_reject = sum(
            Decimal(l.qty_reject or 0)
            for l in existing_logs
        )

        total_accept += incoming_accept
        total_reject += incoming_reject

        if (
            receive is not None and
            (
                total_accept +
                total_reject
            ) > receive
        ):

            print(
                f"WARNING FLEXIBLE MODE: "
                f"Step {step.id} exceeds receive. "
                f"Receive={receive}, "
                f"Total={total_accept + total_reject}"
            )

        # =========================
        # UPSERT BY DATE
        # =========================
        existing = (
            db.query(ShopTravelerStepLog)
            .filter(
                ShopTravelerStepLog.step_id == step_id,
                ShopTravelerStepLog.work_date == work_date
            )
            .first()
        )

        # =====================================
        # UPDATE EXISTING
        # =====================================
        if existing:

            print("Updating existing log")

            existing.qty_accept = incoming_accept
            existing.qty_reject = incoming_reject

            existing.operator_id = payload.get(
                "operator_id"
            )

            existing.machine_id = payload.get(
                "machine_id"
            )

            existing.note = payload.get(
                "note"
            )

            existing.supplier_po = payload.get(
                "supplier_po"
            )

            existing.supplier_name = payload.get(
                "supplier_name"
            )

            existing.supplier_lot = payload.get(
                "supplier_lot"
            )

            existing.supplier_send_date = payload.get(
                "supplier_send_date"
            )

            existing.supplier_receive_date = payload.get(
                "supplier_receive_date"
            )

            existing.material_size = payload.get(
                "material_size"
            )

            existing.material_length = payload.get(
                "material_length"
            )

            existing.material_uom = payload.get(
                "material_uom"
            )

            existing.material_type = payload.get(
                "material_type"
            )

            existing.material_qty = payload.get(
                "material_qty"
            )

            # Sync Supplier PO completed date
            sync_supplier_po_completed(
                db,
                existing.supplier_po,
                existing.work_date,
            )

            db.commit()

            db.refresh(existing)

            recalc_step_status(
                db,
                step_id
            )
            lot_id = step.traveler.lot_id

            update_completed_qty(db, lot_id)
            rebuild_inventory(db, lot_id)

            # 🔥 IMPORTANT
            existing.operator_name = (
                existing.operator.name
                if existing.operator
                else None
            )

            existing.operator_nickname = (
                existing.operator.nickname
                if existing.operator
                else None
            )

            existing.machine_name = (
                existing.machine.code
                if existing.machine
                else None
            )

            return existing

        # =====================================
        # CREATE NEW
        # =====================================
        log = ShopTravelerStepLog(

            step_id=step_id,

            qty_accept=incoming_accept,
            qty_reject=incoming_reject,

            work_date=work_date,

            operator_id=payload.get(
                "operator_id"
            ),

            machine_id=payload.get(
                "machine_id"
            ),

            note=payload.get(
                "note"
            ),

            supplier_po=payload.get(
                "supplier_po"
            ),

            supplier_name=payload.get(
                "supplier_name"
            ),

            supplier_lot=payload.get(
                "supplier_lot"
            ),

            supplier_send_date=payload.get(
                "supplier_send_date"
            ),

            supplier_receive_date=payload.get(
                "supplier_receive_date"
            ),

            material_size=payload.get(
                "material_size"
            ),

            material_length=payload.get(
                "material_length"
            ),

            material_qty=payload.get(
                "material_qty"
            ),

            material_uom=payload.get(
                "material_uom"
            ),

            material_type=payload.get(
                "material_type"
            ),
        )

        db.add(log)

        # Sync Supplier PO completed date
        sync_supplier_po_completed(
            db,
            log.supplier_po,
            log.work_date,
        )

        db.commit()

        db.refresh(log)

        recalc_step_status(
            db,
            step_id
        )
        lot_id = log.step.traveler.lot_id

        update_completed_qty(db, lot_id)
        rebuild_inventory(db, lot_id)
        # 🔥 IMPORTANT
        log.operator_name = (
            log.operator.name
            if log.operator
            else None
        )

        log.operator_nickname = (
            log.operator.nickname
            if log.operator
            else None
        )

        log.machine_name = (
            log.machine.code
            if log.machine
            else None
        )

        print("RETURN LOG ID =", log.id)

        return log

    except HTTPException:
        raise

    except Exception as e:

        db.rollback()

        print("ERROR:", str(e))

        raise HTTPException(
            500,
            str(e)
        )
    
# =======================
# UPDATE (PARTIAL ONLY)
# =======================
# @router.patch("/{log_id}")
# def update_log(log_id: int, payload: dict, db: Session = Depends(get_db)):
#     print("UPDATE PAYLOAD API:", payload)

#     try:
#         from models import ShopTravelerStep

#         log = db.get(ShopTravelerStepLog, log_id)
#         if not log:
#             raise HTTPException(404, "Log not found")

#         step = db.get(ShopTravelerStep, log.step_id)
#         if not step:
#             raise HTTPException(404, "Step not found")

#         # =========================
#         # NEW VALUES
#         # =========================
#         new_accept = Decimal(str(payload["qty_accept"])) if "qty_accept" in payload else log.qty_accept
#         new_reject = Decimal(str(payload["qty_reject"])) if "qty_reject" in payload else log.qty_reject
#         # if new_accept < 0:
#         #     raise HTTPException(400, "qty_accept must be >= 0")

#         # if new_reject < 0:
#         #     raise HTTPException(400, "qty_reject must be >= 0")

#         # =========================
#         # 🔥 CALCULATE RECEIVE FIRST (FIX)
#         # =========================
#         if step.seq == 1:
#             receive = sum(
#                 (l.qty_accept or 0) + (l.qty_reject or 0)
#                 for l in (step.logs or [])
#             )
#         else:
#             prev_step = db.query(ShopTravelerStep)\
#                 .filter(
#                     ShopTravelerStep.traveler_id == step.traveler_id,
#                     ShopTravelerStep.seq < step.seq
#                 )\
#                 .order_by(ShopTravelerStep.seq.desc())\
#                 .first()

#             receive = sum(
#                 (l.qty_accept or 0) + (l.qty_reject or 0)
#                 for l in prev_step.logs
#             ) if prev_step else 0
        
#         # =========================
#         # 🔥 CALCULATE TOTAL AFTER CHANGE
#         # =========================
#         existing_logs = step.logs or []

        
#         total_accept = sum((l.qty_accept or Decimal("0")) for l in existing_logs)
#         total_reject = sum((l.qty_reject or Decimal("0")) for l in existing_logs)
#         # subtract old
#         total_accept -= (log.qty_accept or 0)
#         total_reject -= (log.qty_reject or 0)

#         # add new
#         total_accept += new_accept
#         total_reject += new_reject

#         # =========================
#         # 🔥 FINAL VALIDATION (CORRECT)
#         # =========================
#         is_first = step.seq == min(s.seq for s in step.traveler.steps)

#         #
#         # if not is_first and (total_accept + total_reject > receive):
#         #     raise HTTPException(
#         #         400,
#         #         f"Total Accept + Reject ({total_accept + total_reject}) > Receive ({receive})"
#         #     )

#         # =========================
#         # APPLY UPDATE
#         # =========================
#         if "qty_accept" in payload:
#             log.qty_accept = payload["qty_accept"]

#         if "qty_reject" in payload:
#             log.qty_reject = payload["qty_reject"]

#         if "note" in payload:
#             log.note = payload["note"]

#         if "work_date" in payload:
#             log.work_date = datetime.fromisoformat(payload["work_date"]).date()

#         if "operator_id" in payload:
#             log.operator_id = int(payload["operator_id"]) if payload["operator_id"] else None

#         if "machine_id" in payload:
#             log.machine_id = int(payload["machine_id"]) if payload["machine_id"] else None

#         if "supplier_po" in payload:
#             print("Updating supplier_po to:", payload["supplier_po"])
#             log.supplier_po = payload["supplier_po"]

#         if "supplier_name" in payload:
#             log.supplier_name = payload["supplier_name"]

#         if "supplier_lot" in payload:
#             log.supplier_lot = payload["supplier_lot"]

#         if "supplier_send_date" in payload:
#             log.supplier_send_date = (
#                 datetime.fromisoformat(payload["supplier_send_date"]).date()
#                 if payload["supplier_send_date"]
#                 else None
#             )

#         if "supplier_receive_date" in payload:
#             log.supplier_receive_date = (
#                 datetime.fromisoformat(payload["supplier_receive_date"]).date()
#                 if payload["supplier_receive_date"]
#                 else None
#             )

#         if "material_size" in payload:
#             log.material_size = payload["material_size"]

#         if "material_length" in payload:
#             log.material_length = payload["material_length"]

#         if "material_uom" in payload:
#             log.material_uom = payload["material_uom"]

#         if "material_type" in payload:
#             log.material_type = payload["material_type"]

#         if "material_qty" in payload:
#             log.material_qty = payload["material_qty"]

       

#         db.commit()
#         db.refresh(log)

#         recalc_step_status(db, log.step_id)
#         db.commit()
#         print(f"Updated log {log.id}, recalculated step {log.step_id} status")
#         return log

#     except HTTPException:
#         raise

#     except SQLAlchemyError as e:
#         db.rollback()
#         raise HTTPException(500, str(e))

@router.patch("/{log_id}")
def update_log(
    log_id: int,
    payload: dict,
    db: Session = Depends(get_db)
):

    print("UPDATE LOG:", payload)

    try:

        log = db.get(
            ShopTravelerStepLog,
            log_id
        )

        if not log:
            raise HTTPException(
                404,
                "Log not found"
            )

        # =========================
        # APPLY FIELDS
        # =========================

        editable_fields = [

            "qty_accept",
            "qty_reject",

            "operator_id",
            "machine_id",

            "note",

            "supplier_po",
            "supplier_name",
            "supplier_lot",

            "supplier_send_date",
            "supplier_receive_date",

            "material_size",
            "material_length",
            "material_qty",
            "material_uom",
            "material_type",

            "work_date"
        ]

        for field in editable_fields:

            if field not in payload:
                continue

            value = payload[field]

            # Normalize Supplier PO
            if field == "supplier_po" and isinstance(value, str):
                value = value.strip() or None

            # =====================
            # TYPE FIXES
            # =====================

            # =====================
            # TYPE FIXES
            # =====================

            if field in [
                "qty_accept",
                "qty_reject",
                "material_qty"
            ]:

                value = (
                    Decimal(str(value))
                    if value not in [None, ""]
                    else Decimal("0")
                )

            elif field in [
                "operator_id",
                "machine_id"
            ]:

                value = (
                    int(value)
                    if value not in [None, ""]
                    else None
                )

            elif field in [
                "supplier_send_date",
                "supplier_receive_date",
                "work_date"
            ]:

                value = (
                    datetime
                    .fromisoformat(value)
                    .date()
                    if value
                    else None
                )

            setattr(log, field, value)

        ####

        # =========================
        # FORCE PASS
        # =========================

        # incoming_status = payload.get("status")
        # print("incoming_status:", incoming_status)

        # step = log.step

        # if incoming_status:

        #     allow_force = (

        #         step.input_mode == "machine_cut"

        #         or

        #         (
        #             step.step_code
        #             and
        #             step.step_code.startswith("M")
        #         )
        #     )

        #     if (
        #         allow_force
        #         and
        #         incoming_status == "passed"
        #     ):

        #         # 🔥 if no PO yet
        #         if not log.supplier_po:

        #             log.supplier_po = "-"

                # =========================
        # SYNC SUPPLIER PO DOCUMENTS
        # =========================

        if "supplier_po" in payload or "work_date" in payload:

            sync_supplier_po_completed(
                db,
                log.supplier_po,
                log.work_date,
            )

       
        # =========================
        # SAVE
        # =========================

        db.commit()

        db.refresh(log)

        # =========================
        # RECALC STEP STATUS
        # =========================

        recalc_step_status(
            db,
            log.step_id
        )

        lot_id = log.step.traveler.lot_id

        # update_completed_qty(db, lot_id)
        rebuild_inventory(db, lot_id)

        return {
            "success": True,
            "log": log.id
        }

    except HTTPException:
        raise

    except Exception as e:

        db.rollback()

        print("PATCH LOG ERROR:", str(e))

        raise HTTPException(
            500,
            str(e)
        )

# =======================
# DELETE
# =======================
@router.delete("/{log_id}")
def delete_log(log_id: int, db: Session = Depends(get_db)):

    try:
        log = db.get(ShopTravelerStepLog, log_id)
        if not log:
            raise HTTPException(404, "Log not found")
        
        step_id = log.step_id   # 🔥 ADD THIS

        db.delete(log)
        db.commit()
        # 🔥 ADD THIS
        recalc_step_status(db, step_id)
        db.commit()
        return {"status": "deleted"}

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(500, str(e))