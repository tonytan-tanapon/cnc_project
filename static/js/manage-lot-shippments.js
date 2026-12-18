// /static/js/manage-lot-shippments.js
import { $, jfetch, toast } from "./api.js";

/* ========= CONFIG ========= */

const lotId = new URLSearchParams(location.search).get("lot_id");
if (!lotId) {
  toast("Missing lot_id in URL", false);
  throw new Error("Missing lot_id");
}
let TABLE_HEADER = null; // 👈 เก็บ header data
const ENDPOINTS = {
  lotHeader: `/api/v1/lot-shippments/lot/${lotId}/header`,
  lotShipments: `/api/v1/lot-shippments/${lotId}`,
  createShipment: `/api/v1/lot-shippments`,
  partInventory: `/api/v1/lot-shippments/lot/${lotId}/part-inventory/all`,
  allocatePart: `/api/v1/lot-shippments/allocate-part`,
  returnPart: `/api/v1/lot-shippments/return-part`,
};

/* ========= STATE ========= */
let tablePart = null;
let tableShipment = null;
let allShipments = [];

/* Utility: inline update handler */
function updateField(fieldName) {
  return async (cell) => {
    const row = cell.getRow().getData();
    const newVal = cell.getValue();

    try {
      await jfetch(`/api/v1/lot-shippments/${row.id}/update-fields`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [fieldName]: newVal }),
      });
      toast(`Updated ${fieldName}`);
      loadShipmentTable();
    } catch (err) {
      console.error("❌ inline update failed:", err);
      toast("Update failed", false);
      cell.restoreOldValue();
    }
  };
}

async function markLotAsShipped(row) {
  try {

    console.log("🚀 markLotAsShipped row =", row);

    const res = await jfetch(
      `/api/v1/lot-shippments/${row.id}/update-fields`,
      {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          status: "shipped",
        }),
      }
    );

    console.log("✅ API RESULT =", res);

    toast("✅ Shipment + Lot marked as shipped");

  } catch (err) {

    console.error("❌ FULL ERROR =", err);

    toast("❌ Failed to update status", false);
  }
}

/* ========= LOAD LOT HEADER ========= */
async function loadLotHeader() {
  try {
    const lot = await jfetch(ENDPOINTS.lotHeader);
    TABLE_HEADER = lot; // 👈 เก็บลง state
    const hdr = document.getElementById("lotHeader");
    console.log("LOT Header", lot)

    hdr.innerHTML = `
  <div class="lot-vertical">
  <div><b>Customer:</b> ${lot.customer_code ?? "-"}</div>
  <div><b>Part No:</b> ${lot.part_no ?? "-"}</div>      
    <div><b>Lot No:</b> ${lot.lot_no}</div>

    <div><b>PO No:</b> ${lot.po_number ?? "-"}</div>
      
   
    <div><b>Status:</b> ${lot.status ?? "-"}</div>
  
  </div>
`;
  } catch (err) {
    console.error("loadLotHeader:", err);
    toast("Failed to load lot info", false);
  }
}

/* ========= LOAD SHIPMENT LIST ========= */
async function loadShipmentsList() {
  try {
    allShipments = await jfetch(ENDPOINTS.lotShipments);

    // 🟡 DEBUG SHIPMENT LIST จาก server
    console.log("📦 Shipment list from server:", allShipments);
  } catch (err) {
    console.error("❌ Failed to load shipments:", err);
    toast("Failed to load shipments", false);
    allShipments = [];
  }
}

/* ========= PART INVENTORY TABLE ========= */
function initPartTable() {
  tablePart = new Tabulator("#partTable", {
    layout: "fitColumns",
    height: "350px",
    placeholder: "No part inventory data",

    columns: [
      { title: "Lot No", field: "lot_no", width: 120 },
      { title: "Part No", field: "part_no" },
      { title: "Planned Qty", field: "planned_qty", hozAlign: "right" },
      { title: "Shipped Qty", field: "shipped_qty", hozAlign: "right" },
      { title: "Available", field: "available_qty", hozAlign: "right" },
      { title: "UOM", field: "uom", width: 80, hozAlign: "center" },

      {
        title: "Shipment",
        field: "shipment_id",
        editor: "list",
        width: 160,
        editorParams: () => ({
          values: allShipments.reduce((acc, s) => {
            acc[s.id] = `${s.shipment_no} (${s.status})`;
            return acc;
          }, {}),
        }),
        formatter: (cell) => {
          const id = Number(cell.getValue());
          const s = allShipments.find((x) => x.id === id);
          return s
            ? `${s.shipment_no} <small style="color:#999">(${s.status})</small>`
            : `<span style="color:#ccc">(none)</span>`;
        },
      },

      {
        title: "QTY",
        field: "qty",
        editor: "number",
        width: 100,

        formatter: (cell) => {
          const data = cell.getRow().getData();
          const available = data.available_qty ?? 0;

          // ✅ set default qty = available_qty
          if (!data.qty || data.qty === 0) {
            data.qty = available;
          }

          // ✅ ใส่ background สีเหลืองเฉพาะ column นี้
          return `<div style="background:yellow; padding:4px; border-radius:4px;">
              <span>${data.qty}</span>
            </div>`;
        },
      },

      ,
      {
        title: "Action",
        formatter: (cell) => {
          const row = cell.getRow().getData();
          if (row.available_qty != null)
            return `<button data-act="allocate" class="btn-mini btn-green">Allocate</button>`;
          if (row.source_lot_ids)
            return `<button data-act="return" class="btn-mini btn-red">Return</button>`;
          return "";
        },
        cellClick: async (e, cell) => handlePartAction(e, cell),
      },
    ],
  });

  loadPartInventory();
}

/* ========= LOAD PART INVENTORY ========= */
async function loadPartInventory() {
  try {
    const data = await jfetch(ENDPOINTS.partInventory);
    // console.log("av df dsf", data)
    // ✅ กรองเฉพาะ Available > 0
    const filtered = data.filter((row) => row.available_qty > 0);

    tablePart.setData(filtered);
    toast(`Loaded ${filtered.length} lot(s) with available qty`);
  } catch (err) {
    console.error("❌ Failed to load part inventory:", err);
    toast("Failed to load part inventory", false);
  }
}

/* ========= ACTION HANDLER ========= */
async function handlePartAction(e, cell) {
  const row = cell.getRow().getData();
  const act = e.target.dataset.act;
  const qtyValue = Number(row.qty_input || row.qty || 0);

  if (qtyValue <= 0) return toast("Invalid quantity", false);

  try {
    if (act === "allocate") {
      await jfetch(ENDPOINTS.allocatePart, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_lot_id: row.lot_id,
          target_lot_id: Number(lotId),
          shipment_id: Number(row.shipment_id),
          qty: qtyValue,
        }),
      });

      toast("Allocated successfully");
    }

    if (act === "return") {
      await jfetch(ENDPOINTS.returnPart, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source_lot_id: row.source_lot_ids[0],
          target_lot_id: Number(lotId),
          qty: qtyValue,
        }),
      });

      toast("Returned successfully");
    }

    await Promise.all([
      loadPartInventory(),
      loadShipmentTable(),
      loadLotHeader(),
    ]);
  } catch (err) {
    toast("Action failed", false);
  }
}

function downloadCofC(row) {
  const url = `/api/v1/lot-shippments/${row.id}/download/cofc`;
  return downloadDoc(url, "cofc.docx", "Failed to download CofC");
}

function downloadPacking(row) {
  const url = `/api/v1/lot-shippments/${row.id}/download/packing`;
  return downloadDoc(url, "packing.docx", "Failed to download Packing List");
}
function downloadPackingFA(row) {
  const url = `/api/v1/lot-shippments/${row.id}/download/packingFA`;
  return downloadDoc(url, "packingFA.docx", "Failed to download Packing List");
}
function downloadPackingFromLot(row) {
  const url = `/api/v1/lot-shippments/${row.id}/download/packingFA`;
  return downloadDoc(url, "packingFromLot.docx", "Failed to download Packing List");
}

async function downloadDoc(url, fallbackName, errorMsg = "Download failed") {
  try {
    const res = await fetch(url);
    if (!res.ok) {
      toast(errorMsg, false);
      return;
    }

    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition");

    let filename = fallbackName;
    if (disposition && disposition.includes("filename=")) {
      filename = disposition.split("filename=")[1].replace(/["']/g, "");
    }

    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } catch (err) {
    toast(errorMsg, false);
  }
}

async function downloadLabel(row, size, type) {

  const shipmentId = row.id;

  const params = new URLSearchParams();

  if (type) {
    params.set("type", type);
  }

  // ✅ BOX POPUP
  if (type === "box") {

    const boxQty = prompt(
      "Enter number of boxes",
      "1"
    );

    if (!boxQty) {
      return;
    }

    params.set(
      "box_qty",
      Number(boxQty)
    );
  }

  const url =
    `/api/v1/lot-shippments/${shipmentId}/download/label/${size}` +
    (params.toString()
      ? `?${params.toString()}`
      : "");

  try {
    const res = await fetch(url);
    if (!res.ok) {
      toast("Failed to download label", false);
      return;
    }

    let downloadName = `label_${shipmentId}_${size}.docx`;
    const disposition = res.headers.get("Content-Disposition");

    if (disposition && disposition.includes("filename=")) {
      downloadName = disposition
        .split("filename=")[1]
        .replace(/["']/g, "")
        .trim();
    }

    const blob = await res.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = downloadName;
    document.body.appendChild(link);
    link.click();
    link.remove();

    toast("Label downloaded");
  } catch (err) {
    console.error("Label download error:", err);
    toast("Error downloading label", false);
  }
}

function confirmReworkLot() {
  const lotNo = TABLE_HEADER?.lot_no || "";

  console.log("LOT CHECK =", lotNo);

  if (lotNo.toUpperCase().includes("R")) {
    return confirm(
      `⚠️ This Lot is rework lot.\n\nDo you want to process ${lotNo}?`
    );
  }

  return true;
}

function logShipmentRow(row) {
  console.log("====== Shipment Log ======");

  const h = TABLE_HEADER || {};

  console.log("Shipment ID:", row.id);
  console.log("Shipment No:", row.shipment_no);

  // 👇 ถ้าไม่มีใน row → อ่านจาก header state
  console.log("Lot No:", row.lot_no ?? h.lot_no ?? "-");
  console.log("Part No:", row.part_no ?? h.part_no ?? "-");
  console.log("Revision:", row.rev ?? h.part_rev ?? "-");

  // Customer Code
  console.log("Customer Code:", row.customer_code ?? h.customer_code ?? "-");

  // Shipment Date
  console.log("Date:", row.date ?? new Date().toLocaleDateString());

  console.log("=========================");
}

async function downloadReport(row) {
  const year = 2025;
  const h = TABLE_HEADER || {};

  const lotNo = h.lot_no || "UNKNOWN_LOT";
  const partNo = h.part_no || "UNKNOWN_PART";
  const rev = row.rev || h.part_rev || "UNKNOWN_REV";
  const cusCode = row.customer_code || h.customer_code || "UNKNOWN_CUS";

  const dateCreate = "11-12-25";

  const cusKey = {
    AF6182: "Aero Fluid",
    BE5503: "BEI",
    "AUTO-EMBEIN-458674": "EMBE",
    Resource: "Resource",
    SIE: "SIE",
    SA8884: "Skurka",
    TS1046: "T-System",
  };

  // customer name lookup พร้อม fallback
  const customerName = cusKey[cusCode] || "UNKNOWN_CUSTOMER";

  // path ใช้ \\ ต้อง escape ให้ BAT ใช้ได้ (BAT รับ \ ปกติ)
  const folderPath = `Z:\\Topnotch Group\\Public\\${year}\\Inspection Report ${year}\\${customerName}`;
  const template = `Z:\\Topnotch Group\\Public\\template.xlsx`;
  const fullFile = `${folderPath}\\${partNo} ${dateCreate} ${lotNo}.xlsx`;
  console.log(fullFile);

  const batContent = [
    "@echo off",
    `echo Lot: ${lotNo}`,
    `echo Part: ${partNo}`,
    `echo Rev: ${rev}`,
    `echo Customer Code: ${cusCode}`,
    "",
    // check folder if not exist → create
    `if not exist "${folderPath}" mkdir "${folderPath}"`,
    // copy Excel template ถ้า file ยังไม่มี
    `if not exist "${fullFile}" copy "${template}" "${fullFile}"`,
    // open file
    `start "" "${fullFile}"`,
    // "pause",
  ].join("\r\n");

  const blob = new Blob([batContent], { type: "text/plain" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `InspectionReport_${lotNo}_${partNo}_${cusCode}.bat`;
  a.click();
  URL.revokeObjectURL(a.href);
}

// function generateFullPath(row, partNo, filename) {
//   const folderPath = `Z:\\Topnotch Group\\Public\\2025\\Inspection Report 2025\\${row.customer_code}\\${partNo}`;

//   const fullFile = `${folderPath}\\${filename}`;
//   return { folderPath, fullFile };
// }

// async function downloadReport(row) {
//   const filename = `${row.part_no}.xlsx`; // หรืออะไรก็ได้ที่ UI มีอยู่แล้ว
//   const { folderPath, fullFile } = generateFullPath(row, row.part_no, filename);
//   console.log(fullFile);
//   const batLines = [
//     "@echo off",
//     `echo Shipment for Customer: ${row.customername}`,
//     `echo Part: ${row.part_no}`,
//     `echo Rev: ${row.rev}`,
//     "",
//     `if not exist "${folderPath}" mkdir "${folderPath}"`,
//     `if not exist "${fullFile}" echo Empty report created > "${fullFile}"`,
//     `start "" "${fullFile}"`,
//     "pause",
//   ];

//   const blob = new Blob([batLines.join("\r\n")], { type: "text/plain" });
//   const a = document.createElement("a");
//   a.href = URL.createObjectURL(blob);
//   a.download = `open_${row.part_no}_REV_${row.rev}.bat`;
//   a.click();
//   URL.revokeObjectURL(a.href);
// }


function showPictureReminder() {
  const modal = document.createElement("div");

  modal.innerHTML = `
    <div style="
      position:fixed;
      inset:0;
      background:rgba(0,0,0,.5);
      display:flex;
      justify-content:center;
      align-items:center;
      z-index:99999;
    ">
      <div style="
        background:white;
        padding:40px;
        border-radius:12px;
        text-align:center;
        min-width:500px;
      ">
        <div style="font-size:48px;">📷</div>
        <div style="font-size:32px; font-weight:bold; margin:20px 0;">
          Don't forget to take a picture!!!
        </div>

        <button id="closeReminder"
          style="
            font-size:22px;
            padding:10px 30px;
            cursor:pointer;
          ">
          OK
        </button>
      </div>
    </div>
  `;

  document.body.appendChild(modal);

  modal.querySelector("#closeReminder").onclick = () => {
    modal.remove();
  };
}

/* ========= SHIPMENT TABLE (INLINE EDIT ENABLED) ========= */
function initShipmentTable() {
  tableShipment = new Tabulator("#shipmentTable", {
    layout: "fitColumns",
    height: "100%",
    placeholder: "No shipment data",

    columns: [
      // { title: "#Ship", field: "shipment_no", width: 95 },
      {
        title: "Lot",
        field: "lots",
        formatter: (cell) => {
          const lots = cell.getValue() || [];
          return lots.map((l) => l.lot_no).join(", "); // แสดงเฉพาะ lot_no
        },

        width: 100,
      },

      { title: "Cus.", field: "customer_code", width: 80 },
      {
        title: "Date",
        field: "date", // 👈 ต้องตรงกับ response จาก server
        editor: "input",
        editorParams: { elementAttributes: { type: "date" } },
        width: 90,

        formatter: (cell) => {
          let v = cell.getValue();

          // ✅ Default = today ถ้า server ไม่ได้ส่งมา
          if (!v) {
            const v = cell.getValue();

            if (!v) {
              return "";
            } // YYYY-MM-DD
          }

          const d = new Date(v);
          const mm = String(d.getMonth() + 1).padStart(2, "0");
          const dd = String(d.getDate()).padStart(2, "0");
          const yy = String(d.getFullYear()).slice(-2);

          return `<div style=" padding:4px; border-radius:6px;">
              ${mm}/${dd}/${yy}
            </div>`;
        },

        cellEdited: async (cell) => {
          const row = cell.getRow().getData();
          const newDate = cell.getValue(); // YYYY-MM-DD จาก input date

          try {
            await jfetch(`/api/v1/lot-shippments/${row.id}/update-fields`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ shipped_date: newDate }), // 👈 backend ต้องรับ key นี้
            });

            toast("✅ Updated date");
            await loadShipmentTable(); // redraw table update พอ ไม่ต้อง refresh page
          } catch (err) {
            console.error("date update failed:", err);
            toast("❌ Failed to update date", false);
            cell.restoreOldValue();
          }
        },
      },

      {
        title: "Tracking #",
        field: "tracking_number",
        editor: "textarea",
        formatter: "textarea",
        variableHeight: true,
        width: 200,

        cellEdited: async (cell) => {
          const row = cell.getRow().getData();

          const oldTracking = String(cell.getOldValue() ?? "").trim();
          const newTracking = String(cell.getValue() ?? "").trim();

          const payload = {
            tracking_number: newTracking
          };

          // Update date only when entering tracking for the first time
          if (!oldTracking && newTracking) {
            payload.shipped_date = new Date()
              .toLocaleDateString("en-CA", {
                timeZone: "America/Los_Angeles"
              });
          }

          await jfetch(
            `/api/v1/lot-shippments/${row.id}/update-fields`,
            {
              method: "PATCH",
              body: JSON.stringify(payload)
            }
          );

          await loadShipmentTable();
        },
      },

      //   {
      //     title: "Lot Use",
      //     field: "allocated_lots",
      //     width: 150,
      //     formatter: (cell) => {
      //       const row = cell.getRow().getData();
      //       const lots = cell.getValue();
      //       if (!lots || !Array.isArray(lots) || !lots.length) {
      //         return `<span style="color:#ccc">(no alloc)</span>`;
      //       }

      //       return lots
      //         .map((lot) => {
      //           const disabled =
      //             row.status === "shipped" ? "disabled btn-disabled" : "";
      //           return `
      //   <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
      //     <span>${lot.lot_no}, (${lot.qty}) </span>
      //     <button data-act="return-one"
      //             data-lot-id="${lot.lot_id}"
      //             data-qty="${lot.qty}"
      //             class="btn-mini btn-orange ${disabled}">
      //       Return
      //     </button>
      //   </div>
      // `;
      //         })
      //         .join("");
      //     },
      //     cellClick: async (e, cell) => {
      //       const btn = e.target;
      //       if (btn.dataset.act !== "return-one") return;

      //       const row = cell.getRow().getData();
      //       if (row.status === "shipped") {
      //         return toast("⛔ Cannot return, shipment already shipped", false);
      //       }

      //       const sourceLotId = Number(btn.dataset.lotId);
      //       const shipmentId = row.id;

      //       try {
      //         await jfetch(ENDPOINTS.returnPart, {
      //           method: "POST",
      //           headers: { "Content-Type": "application/json" },
      //           body: JSON.stringify({
      //             source_lot_id: sourceLotId,
      //             target_lot_id: Number(lotId),
      //             qty: Number(btn.dataset.qty),
      //             shipment_id: shipmentId,
      //           }),
      //         });

      //         toast("✅ Return success");

      //         await loadShipmentTable();
      //         await loadPartInventory();
      //         cell.getRow().update({}); // redraw row
      //       } catch (err) {
      //         console.error("Return error:", err);
      //         toast("❌ Return failed", false);
      //       }
      //     },
      //   },

      {
        title: "Qty",
        field: "qty",
        // editor: "number",
        width: 80,

        formatter: (cell) => {
          const v = cell.getValue() ?? 0;
          return `<div style="
          background: yellow;
          padding: 4px 8px;
          border-radius: 6px;
        ">${v}</div>`;
        },

        cellEdited: async (cell) => {
          const row = cell.getRow().getData();
          const newQty = Number(cell.getValue());

          if (isNaN(newQty) || newQty <= 0) {
            toast("Invalid QTY", false);
            cell.restoreOldValue();
            return;
          }

          try {
            await jfetch(`/api/v1/lot-shippments/${row.id}/update-fields`, {
              method: "PATCH",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ qty: newQty }),
            });

            toast("✅ Updated Qty");
            await loadShipmentTable();
            await loadPartInventory();
          } catch (err) {
            console.error("Qty update failed:", err);
            toast("❌ Failed to update Qty", false);
            cell.restoreOldValue();
          }
        },
      },

      // {
      //   title: "Status",
      //   field: "status",
      //   editor: "select",
      //   editorParams: { values: ["pending", "shipped", "cancelled"] },
      //   width: 110,
      //   cellEdited: updateField("status"),
      //   formatter: (cell) => {
      //     const v = cell.getValue();
      //     const colors = {
      //       pending: "#fbbf24",
      //       shipped: "#22c55e",
      //       cancelled: "#ef4444",
      //     };
      //     return `<span style="
      //       background:${colors[v] || "#ccc"};
      //       color:#fff;padding:3px 8px;border-radius:6px;
      //       text-transform:capitalize;
      //     ">${v}</span>`;
      //   },
      // },


      //     {
      //       title: "Docs",
      //       width: 140,
      //       hozAlign: "center",
      //       formatter: () => `
      //   <div style="display:flex; flex-direction:column; gap:6px; align-items:center;">
      //     <button class="btn-mini btn-blue" data-action="cofc">CofC</button>
      //     <button class="btn-mini btn-green" data-action="packing">Packing</button>
      //     <button class="btn-mini btn-green" data-action="packingfa">PackingFA</button>
      //   </div>
      // `,
      //       cellClick: (e, cell) => {
      //         const action = e.target?.dataset?.action;
      //         const rowData = cell.getRow().getData();

      //         if (action === "cofc") {
      //           const row = cell.getRow();
      //           const rowData = row.getData();

      //           // ✅ 1. download first (optional order)
      //           downloadCofC(rowData);

      //           // ✅ 2. get tracking cell
      //           const trackingCell = row.getCell("tracking_number");

      //           // ✅ 3. set value + trigger cellEdited
      //           trackingCell.setValue("Print CofC", true);
      //           // 🔥 true = trigger cellEdited → updateField("tracking_number") runs

      //         }
      //       },
      //     },

      {
        title: "Docs",
        width: 140,
        hozAlign: "center",
        formatter: () => `
          <div style="display:flex; flex-direction:column; gap:6px; align-items:center;">
            <button class="btn-mini btn-blue" data-action="cofc">CofC</button>
            <button class="btn-mini btn-green" data-action="packing">Packing</button>
            <button class="btn-mini btn-green" data-action="packingfa">PackingFA</button>
          </div>
        `,
        cellClick: async (e, cell) => {
          const btn = e.target.closest("button");
          if (!btn) return;

          const action = btn.dataset.action;
          const row = cell.getRow();
          const rowData = row.getData();
          console.log("Doc action:", { action, rowData });
          try {
            if (!confirmReworkLot()) return;
            if (action === "cofc") {
              await markLotAsShipped(rowData);

              const currentNote = String(rowData.notes ?? "").trim();
              // const newNote = currentNote
              //   ? `${currentNote}\nPrint CofC`
              //   : "Print CofC";

              const date = new Date().toLocaleDateString("en-US", {
                month: "2-digit",
                day: "2-digit",
                year: "2-digit"
              });

              const newNote = currentNote
                ? `${currentNote}\n${date} Print CofC`
                : `${date} Print CofC`;

              await jfetch(
                `/api/v1/lot-shippments/${rowData.id}/update-fields`,
                {
                  method: "PATCH",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ notes: newNote }),
                }
              );

              await downloadCofC(rowData);
              await loadShipmentTable();
              await loadLotHeader();

              toast("✅ CofC downloaded + note appended");
            }

            if (action === "packing") {
              await markLotAsShipped(rowData);
              await downloadPacking(rowData);
              toast("✅ Lot marked as shipped");
            }

            if (action === "packingfa") {
              await markLotAsShipped(rowData);
              await downloadPackingFA(rowData);
              toast("✅ Lot marked as shipped");
            }

          } catch (err) {
            console.error(err);
            toast("❌ Action failed", false);
          }

        },
      },

      {
        title: "Label",
        width: 150,
        formatter: () => `
  <div class="label-buttons">
    <!-- SIZE -->
    <button class="btn-mini btn-orange" data-action="size" data-size="80">80</button>
    <button class="btn-mini btn-blue"   data-action="size" data-size="60">60</button>
    <button class="btn-mini btn-green"  data-action="size" data-size="30">30</button>

    <!-- TYPE -->
    <button class="btn-mini btn-gray" data-action="type" data-type="fair">Fair</button>
    <button class="btn-mini btn-gray" data-action="type" data-type="cmm">CMM</button>
    <button class="btn-mini btn-gray" data-action="type" data-type="number">#</button>
    <button class="btn-mini btn-gray" data-action="type" data-type="box">Box</button>
  </div>
`,

        cellClick: async (e, cell) => {
          if (!confirmReworkLot()) return;

          // ✅ เช็ค Customer TS1046
          const customerCode =
            TABLE_HEADER?.customer_code ||
            cell.getRow().getData().customer_code;

          console.log("customerCode:", customerCode)

          if (customerCode === "TS1046") {

            const proceed = confirm(
              `Customer: ${customerCode}\n\nTS1046 does not require a label.\n\nContinue anyway?`
            );

            if (!proceed) {
              return;
            }
          }

          const btn = e.target.closest("button");
          if (!btn) return;

          const rowComponent = cell.getRow();
          const row = rowComponent.getData();

          const action = btn.dataset.action;
          let size = btn.dataset.size;
          let type = btn.dataset.type;



          if (size === undefined) {
            size = 30;
          }

          if (type === undefined) {
            type = "label";
          }

          console.log("type", type)

          // ✅ Show reminder for AF6182 when Fair label is clicked
          if (customerCode === "AF6182" && type === "fair") {
            // alert("📷 Don't forget to take a picture.");
            showPictureReminder();
          }

          await markLotAsShipped(row);

          const date = new Date().toLocaleDateString("en-US", {
            month: "2-digit",
            day: "2-digit",
            year: "2-digit"
          });

          const currentNote = String(row.notes ?? "").trim();

          const message = `${date} Print Label (${type}, ${size})`;

          const newNote = currentNote
            ? `${currentNote}\n${message}`
            : message;

          await jfetch(
            `/api/v1/lot-shippments/${row.id}/update-fields`,
            {
              method: "PATCH",
              body: JSON.stringify({ notes: newNote })
            }
          );
          await loadShipmentTable();
          await loadLotHeader();

          await downloadLabel(row, Number(size), type);
          toast("✅ Lot marked as shipped");
        },

      },

      {
        title: "Note",
        field: "notes",
        editor: "textarea",
        formatter: "textarea",
        variableHeight: true,
        width: 400,
        cellEdited: updateField("notes"),
      },

      // {
      //   title: "Report",
      //   width: 100,
      //   formatter: () =>
      //     `<button class="btn-mini btn-orange" data-act="report">Report</button>`,
      //   cellClick: async (e, cell) => {
      //     const row = cell.getRow().getData();
      //     if (e.target.dataset.act === "report") {
      //       logShipmentRow(row); // 👈 log detail row
      //       await downloadReport(row);
      //     }
      //   },
      // },

      {
        title: "Delete",
        width: 90,
        formatter: () => `<button class="btn-mini btn-red">Delete</button>`,
        cellClick: async (e, cell) => {
          const rowComponent = cell.getRow();
          const row = rowComponent.getData();

          if (!confirm(`Delete shipment ${row.shipment_no}?`)) return;

          try {
            // 1) Call API ลบข้อมูล
            await jfetch(`/api/v1/lot-shippments/delete/${row.id}`, {
              method: "DELETE",
            });

            toast("✅ Shipment deleted");

            // 2) ลบ row ออกจากตารางทันที (UI feedback เร็ว)
            rowComponent.delete();

            // 3) โหลดข้อมูลใหม่มาใส่ table ทั้งหมด เพื่อ update state
            const rows = await jfetch(ENDPOINTS.lotShipments);
            tableShipment.setData(rows); // 👈 update table

            // 4) ถ้ามี inventory ที่เกี่ยวข้องก็ update ด้วย
            await loadPartInventory();
          } catch (err) {
            console.error("Delete error:", err);
            toast("❌ Delete failed", false);
          }
        },
      },
    ],
  });

  loadShipmentTable();
}

/* ========= LOAD SHIPMENTS ========= */
async function loadShipmentTable() {
  try {
    const rows = await jfetch(ENDPOINTS.lotShipments);
    console.log("🔍 rows sample:", rows[0]);

    rows.forEach((r) => {
      if (!r.shipped_at) {
        r.shipped_at = new Date().toISOString().split("T")[0]; // ✅ วันนี้ YYYY-MM-DD
      }
    });

    tableShipment.setData(rows);
  } catch (err) {
    console.error("❌ loadShipmentTable error:", err);
    toast("Failed to load shipments", false);
  }
}

/* ========= TOOLBAR ========= */
function initToolbar() {
  const btn = document.getElementById("btnCreateShipment");
  btn.addEventListener("click", async () => {
    try {
      await jfetch(ENDPOINTS.createShipment, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lot_id: Number(lotId) }),
      });

      toast("New shipment created");

      await loadShipmentsList();
      await loadShipmentTable();
      await loadPartInventory();
    } catch (err) {
      toast("Create failed", false);
    }
  });
}


function makeLotLinks(lotId) {
  if (!lotId) return;

  const links = [
    {
      id: "lot_link",
      href: `/static/lot-detail.html?lot_id=${encodeURIComponent(lotId)}`,
      title: "Traveler",
    },
    {
      id: "traveler_link",
      href: `/static/traveler-detail.html?lot_id=${encodeURIComponent(lotId)}`,
      title: "Traveler",
    },
    {
      id: "material_link",
      href: `/static/manage-lot-materials.html?lot_id=${encodeURIComponent(lotId)}`,
      title: "Materials",
    },
    {
      id: "inspection_link",
      href: `/static/travelerQA-detail.html?lot_id=${encodeURIComponent(lotId)}`,
      title: "Inspection",
    },
    {
      id: "shippment_link",
      href: `/static/manage-lot-shippments.html?lot_id=${encodeURIComponent(lotId)}`,
      title: "Shipment",
    },
  ];

  links.forEach(({ id, href, title }) => {
    const el = document.getElementById(id);
    if (!el) return;

    const a = document.createElement("a");
    a.href = href;
    a.title = title;
    // a.target = "_blank";
    a.style.textDecoration = "none";
    a.style.color = "inherit";
    a.style.cursor = "pointer";

    // move existing content (icon + text) inside <a>
    while (el.firstChild) {
      a.appendChild(el.firstChild);
    }

    el.replaceWith(a);
  });
}

/* ========= BOOT ========= */
document.addEventListener("DOMContentLoaded", async () => {
  await loadLotHeader();
  await loadShipmentsList();
  initPartTable();
  initShipmentTable();
  initToolbar();
  makeLotLinks(lotId);
});
