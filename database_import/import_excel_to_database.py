import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import sys, os
from datetime import datetime, UTC



sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from models import (
    Customer,
    PO,
    POLine,
    Part,
    PartRevision,
    ProductionLot,
)

from models import ShopTraveler, ShopTravelerStep


DATABASE_URL = "postgresql+psycopg2://postgres:1234@127.0.0.1:5432/mydb"

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


# -------------------------
# helpers
# -------------------------

def get_or_create_customer(db, code):
    cust = db.query(Customer).filter(Customer.code == code).first()
    if not cust:
        cust = Customer(code=code, name=code)
        db.add(cust)
        db.flush()
    return cust


def get_or_create_part(db, part_no, description):
    part = db.query(Part).filter(Part.part_no == part_no).first()
    if not part:
        part = Part(part_no=part_no, name=description)
        db.add(part)
        db.flush()
    return part


def get_or_create_revision(db, part_id, rev):
    if not rev or rev == "nan":
        return None

    r = (
        db.query(PartRevision)
        .filter(PartRevision.part_id == part_id)
        .filter(PartRevision.rev == rev)
        .first()
    )

    if not r:
        r = PartRevision(part_id=part_id, rev=rev, is_current=True)
        db.add(r)
        db.flush()

    return r


def get_or_create_po_line(
    db,
    po_number,
    customer_id,
    part_id,
    revision_id,
    qty,
    due_date
):
    # --- PO ---
    po = db.query(PO).filter(PO.po_number == po_number).first()
    if not po:
        po = PO(po_number=po_number, customer_id=customer_id)
        db.add(po)
        db.flush()

    # --- PO LINE ---
    po_line = (
        db.query(POLine)
        .filter(POLine.po_id == po.id)
        .filter(POLine.part_id == part_id)
        .filter(POLine.revision_id == revision_id)
        .first()
    )

    if not po_line:
        po_line = POLine(
            po_id=po.id,
            part_id=part_id,
            revision_id=revision_id,
            qty_ordered=qty,
            due_date=due_date
        )
        db.add(po_line)
        db.flush()

    return po, po_line

def ensure_traveler_with_initial_step(db, lot_id: int, qty: float):
    from models import ShopTraveler, ShopTravelerStep

    traveler = (
        db.query(ShopTraveler)
        .filter(ShopTraveler.lot_id == lot_id)
        .first()
    )

    if not traveler:
        traveler = ShopTraveler(
            traveler_no=f"TRV-{lot_id}",
            lot_id=lot_id,
            status="completed",
            current_step_seq=1,
        )
        db.add(traveler)
        db.flush()

    step = (
        db.query(ShopTravelerStep)
        .filter(ShopTravelerStep.traveler_id == traveler.id)
        .first()
    )

    from datetime import datetime
    from models import ShopTravelerStepLog

    if not step:
        step = ShopTravelerStep(
            traveler_id=traveler.id,
            seq=1,
            step_code="AUTO",
            step_name="Auto Generated (Import)",
            status="passed",
            uom="pcs",
        )
        db.add(step)
        db.flush()  # 🔥 required

    # 🔥 overwrite logs (recommended)
    db.query(ShopTravelerStepLog).filter(
        ShopTravelerStepLog.step_id == step.id
    ).delete()

    log = ShopTravelerStepLog(
        step_id=step.id,
        qty_receive=qty,
        qty_accept=qty,
        qty_reject=0,
        
        work_date=datetime.now(UTC).date()
    )

    db.add(log)
    db.flush()


    return traveler

from datetime import datetime
def allocate_qty(db, lot_id: int, po_id: int, po_line_id: int, new_qty: float):
    from models import CustomerShipment, CustomerShipmentItem, ShopTravelerStep, ShopTraveler
    from sqlalchemy import func
    from datetime import datetime

    if new_qty < 0:
        raise Exception("qty cannot be negative")

    # ensure step exists
    ensure_traveler_with_initial_step(db, lot_id, new_qty)

    # =========================
    # FINISHED
    # =========================
    from models import ShopTravelerStepLog

    finished_qty = (
        db.query(func.coalesce(func.sum(ShopTravelerStepLog.qty_accept), 0))
        .join(ShopTravelerStep, ShopTravelerStep.id == ShopTravelerStepLog.step_id)
        .join(ShopTraveler, ShopTraveler.id == ShopTravelerStep.traveler_id)
        .filter(ShopTraveler.lot_id == lot_id)
        .scalar()
        or 0
    )

    if new_qty > finished_qty:
        raise Exception(f"Cannot allocate more than finished ({finished_qty})")

    # =========================
    # GET OR CREATE SHIPMENT
    # =========================
    shipment = (
        db.query(CustomerShipment)
        .filter(CustomerShipment.lot_id == lot_id)
        .order_by(CustomerShipment.id.desc())
        .first()
    )

    if not shipment:
        shipment = CustomerShipment(
            po_id=po_id,
            lot_id=lot_id,
            # shipped_at=datetime.utcnow(),
            status="pending",
        )
        db.add(shipment)
        db.flush()

    # =========================
    # 🔥 DELETE ALL OLD ITEMS
    # =========================
    db.query(CustomerShipmentItem)\
        .filter(CustomerShipmentItem.lot_allocate_id == lot_id)\
        .delete()
    db.flush()

    # =========================
    # INSERT NEW
    # =========================
    new_item = CustomerShipmentItem(
        shipment_id=shipment.id,
        po_line_id=po_line_id or 0,
        lot_id=lot_id,
        lot_allocate_id=lot_id,
        qty=new_qty,
    )
    db.add(new_item)
# -------------------------
# lot importer
# -------------------------
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

def upsert_lot(db, row):
    lot_no = str(row["Lot#"]).strip()
    part_no = str(row["Part No."]).strip()
    # po_number = str(row["PO"]).strip()
    fair_value = row.get("AS")

    fair_note = (
        str(fair_value).strip()
        if pd.notna(fair_value)
        else None
    )

    po_value = row["PO"]

    if pd.isna(po_value):
        po_number = ""
    else:
        po_number = str(po_value).removesuffix(".0").strip()
        
    customer_code = str(row["Name"]).strip()
    description = str(row["Description"])
    rev = str(row["Rev."])
    qty = int(row["Qty PO"])
    due_date = pd.to_datetime(
        row["Due Date"],
        errors="coerce"
    )

    if pd.notna(due_date):

        # convert pandas Timestamp -> Python date
        due_date = due_date.date()

        # subtract 1 month
        new_due_date = due_date - relativedelta(months=1)

        # Saturday -> Friday
        if new_due_date.weekday() == 5:
            new_due_date -= timedelta(days=1)

        # Sunday -> Friday
        elif new_due_date.weekday() == 6:
            new_due_date -= timedelta(days=2)

    else:
        due_date = None
        new_due_date = None

    print(
        f"DUE DATE: {due_date} -> LOT DUE DATE: {new_due_date}"
    )

    
    print(f"Processing Lot {lot_no}")

    customer = get_or_create_customer(db, customer_code)
    part = get_or_create_part(db, part_no, description)
    revision = get_or_create_revision(db, part.id, rev)

    po, po_line = get_or_create_po_line(
        db,
        po_number,
        customer.id,
        part.id,
        revision.id if revision else None,
        qty,
        due_date
    )

    lot = db.query(ProductionLot).filter(
        ProductionLot.lot_no == lot_no
    ).first()

    
    if not lot:
        lot = ProductionLot(
            lot_no=lot_no,
            part_id=part.id,
            part_revision_id=revision.id if revision else None,
            po_id=po.id,
            po_line_id=po_line.id,
            planned_qty=qty,
            # lot_po_qty=qty,
            lot_due_date=new_due_date,
            lot_po_duedate=new_due_date,
            lot_po_qty=qty,
            status="not_start",
            fair_note=fair_note,  # ADD
        )
        db.add(lot)
        db.flush()  # 🔥 important to get lot.id

        print(f"CREATE LOT {lot_no}")

        # =========================
        # CREATE SHOP TRAVELER
        # =========================

        ensure_traveler_with_initial_step(db, lot.id, qty)

        allocate_qty(
            db,
            lot_id=lot.id,
            po_id=po.id,
            po_line_id=po_line.id,
            new_qty=float(qty),
        )

    else:

        lot.planned_qty = qty
        lot.lot_po_qty = qty

        # Update FAIR number
        if fair_note:
            lot.fair_note = fair_note

        # ใช้ Due Date - 1 เดือน เหมือนตอน CREATE
        lot.lot_due_date = new_due_date
        lot.lot_po_duedate = new_due_date

        lot.po_line_id = po_line.id

        print(
            f"UPDATE LOT {lot_no} "
            f"Excel Due Date: {due_date} "
            f"-> Lot Due Date: {new_due_date}"
        )

        db.add(lot)
        db.flush()
      

        ensure_traveler_with_initial_step(db, lot.id, qty)
        allocate_qty(
            db,
            lot_id=lot.id,
            po_id=po.id,
            po_line_id=po_line.id,
            new_qty=float(qty),
        )
        


# -------------------------
# excel loader
# -------------------------

def import_excel(file_path):

    df = pd.read_excel(
        file_path,
        sheet_name="Sheet1",
        engine="openpyxl"
    )

    df.columns = df.columns.str.strip()

    # Use column M if header AS is not found
    if "AS" not in df.columns:
        df["AS"] = df.iloc[:, 12]

    # =========================
    # 🔥 GROUP BY LOT (FIX MULTI ROW BUG)
    # =========================
    df = df.groupby("Lot#", as_index=False).agg({
        "Part No.": "first",
        "PO": "first",
        "Name": "first",
        "Description": "first",
        "Rev.": "first",
        "Qty PO": "first",   # old: sum 🔥 CRITICAL
        "Due Date": "first",
        "AS": "first",  # FAIR number
    })

    print("Rows after grouping:", len(df))

    db = SessionLocal()

    try:
        for _, row in df.iterrows():

            lot_value = str(row.get("Lot#", "")).strip()

            if lot_value == "" or lot_value == "nan":
                continue

            upsert_lot(db, row)

        db.commit()
        print("IMPORT COMPLETE")

    except Exception as e:
        db.rollback()
        raise e

    finally:
        db.close()


if __name__ == "__main__":
    print("Starting import...")
    import_excel(r"Z:\Topnotch Group\Public\Data Base & Inventory Stock\update.xlsm")




# python database_import/import_excel_to_database.py