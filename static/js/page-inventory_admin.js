import { $, jfetch, toast, withBase } from "./api.js";
// Get highlighted lot from URL
const highlightLotId = new URLSearchParams(
  window.location.search
).get("lot_id");

let hasScrolledToLot = false;

const ENDPOINTS = {
  list: "/inventory",
  rebuild: "/inventory/rebuild",
  adjust: "/inventory/adjust",
};

let table;

function fmtQty(value) {
  if (value === null || value === undefined || value === "") {
    return "0";
  }

  const number = Number(value);

  if (!Number.isFinite(number)) {
    return "0";
  }

  return number.toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
}

function countedColumn(title, field) {
  return {
    title,
    field,
    hozAlign: "right",
    width: 110,
    editor: "number",
    editorParams: { min: 0 },

    editable: (cell) =>
      !String(cell.getRow().getData().from_lot ?? "").trim(),

    formatter: (cell) => {
      const el = cell.getElement();

      el.style.setProperty(
        "background-color",
        "#fff3b0",
        "important"
      );

      el.style.fontWeight = "bold";

      const value = cell.getValue();

      return value == null ? "" : fmtQty(value);
    },

    cellEdited: async function (cell) {
      const { lot_id } = cell.getRow().getData();
      const value = cell.getValue();
      const qty = Number(value);

      if (
        value == null ||
        String(value).trim() === "" ||
        !Number.isFinite(qty) ||
        qty < 0
      ) {
        cell.restoreOldValue();
        toast("Enter a valid quantity");
        return;
      }

      try {
        await jfetch(ENDPOINTS.adjust, {
          method: "POST",
          headers: { "Content-Type": "application/json" },

          body: JSON.stringify({
            lot_id,
            [field]: qty,
          }),
        });
      } catch (err) {
        console.error("Save failed:", err);
        cell.restoreOldValue();
        toast("Save failed");
        return;
      }

      toast("Saved");
    },
  };
}

function makeColumns() {

  return [

    // {
    //   title: "Lot",
    //   field: "lot_no",
    //   width: 100,
    //   sorter: (a, b) =>
    //     String(a ?? "").localeCompare(String(b ?? ""), undefined, {
    //       numeric: true,
    //       sensitivity: "base",
    //     }),
    // },
    {
  title: "Lot",
  field: "lot_no",
  width: 100,

  sorter: (a, b) =>
    String(a ?? "").localeCompare(String(b ?? ""), undefined, {
      numeric: true,
      sensitivity: "base",
    }),

  formatter: (cell) => {
    const { lot_id, lot_no } = cell.getRow().getData();

    const link = document.createElement("a");
    link.href = `/static/traveler-detail.html?lot_id=${lot_id}`;
    link.textContent = lot_no;
    link.style.color = "#0d6efd";
    link.style.textDecoration = "underline";
    link.target = "_blank";

    return link;
  },
},

    {
      title: "Part",
      field: "part_no",
      width: 120,
    },

    {
      title: "Rev",
      field: "rev",
      width: 80,
    },
    {
      title: "Customer",
      field: "customer_no",
      width: 130,
    },
    {
      title: "Ship Date",
      field: "ship_date",
      width: 110,
      hozAlign: "center",
      formatter: (cell) => {
        const value = cell.getValue();
        if (!value) return "";

        return new Date(value).toLocaleDateString("en-US", {
          month: "2-digit",
          day: "2-digit",
          year: "2-digit",
          timeZone: "America/Los_Angeles",
        });
      },
    },
    {
      title: "Start<br>QTY",
      field: "qty_start",
      hozAlign: "right",
      width: 90,
    },
    {
      title: "Final<br>QTY",
      field: "qty_final",
      hozAlign: "right",
      width: 90,
    },

    {
      title: "Produced (old)",
      field: "qty_produced",
      hozAlign: "right",
      width: 120,
    },

    {
      title: "Ship",
      field: "qty_shipped",
      hozAlign: "right",
      width: 100,
    },

    {
      title: "On Hand",
      field: "qty_on_hand",
      hozAlign: "right",
      width: 120,
    },
    {
      title: "Adjust",
      field: "qty_adjust",
      hozAlign: "right",
      width: 100,

      editor: "number",

      // formatter: (cell) => {
      //   const el = cell.getElement();

      //   el.style.setProperty("background-color", "#fff3b0", "important");
      //   el.style.setProperty("font-weight", "bold", "important");

      //   return fmtQty(cell.getValue());
      // },

      cellEdited: async function (cell) {
        const { lot_id } = cell.getRow().getData();
        const qty = Number(cell.getValue());
        const oldValue = cell.getOldValue();

        if (!Number.isFinite(qty)) {
          cell.setValue(oldValue, true);
          toast("Enter a valid adjustment");
          return;
        }

        try {
          await jfetch(ENDPOINTS.adjust, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ lot_id, qty }),
          });
        } catch (err) {
          console.error("Adjustment save failed:", err);
          cell.setValue(oldValue, true);
          toast("Save failed");
          return;
        }

        try {
          await loadData();
          toast("Saved");
        } catch (err) {
          console.error("Inventory reload failed:", err);
          toast("Saved, but the table could not reload");
        }
      },
    },

    {
      title: "Counted<br>QTY",
      field: "counted_qty",
      hozAlign: "right",
      width: 110,
      editor: "number",
      editorParams: { min: 0 },

      editable: (cell) =>
        !String(cell.getRow().getData().from_lot ?? "").trim(),

      formatter: (cell) => {
        const el = cell.getElement();

        el.style.setProperty("background-color", "#fff3b0", "important");
        el.style.setProperty("font-weight", "bold", "important");

        const value = cell.getValue();
        return value == null ? "" : fmtQty(value);
      },

      cellEdited: async function (cell) {
        const { lot_id } = cell.getRow().getData();
        const value = cell.getValue();
        const counted_qty = Number(value);

        if (
          value == null ||
          String(value).trim() === "" ||
          !Number.isFinite(counted_qty) ||
          counted_qty < 0
        ) {
          cell.restoreOldValue();
          toast("Enter a valid counted quantity");
          return;
        }

        try {
          await jfetch(ENDPOINTS.adjust, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ lot_id, counted_qty }),
          });
        } catch (err) {
          console.error("Counted quantity save failed:", err);
          cell.restoreOldValue();
          toast("Save failed");
          return;
        }

        try {
          await loadData();
          toast("Saved");
        } catch (err) {
          console.error("Inventory reload failed:", err);
          toast("Saved, but the table could not reload");
        }
      },


    },


    // {
    //   title: "Scrap",
    //   field: "qty_scrap",
    //   hozAlign: "right",
    // },


    {
      title: "Status",
      field: "status",
      width: 140,
      editor: "list",
      editorParams: {
        values: [
          "normal",
          "good",
          "checked",
          "not_checked",
          "used",
          "scrap",
          "rework",
        ],
      },

      cellEdited: async function (cell) {
        const lotId = cell.getRow().getData().lot_id;
        const status = cell.getValue();
        const oldValue = cell.getOldValue();

        try {
          await jfetch(ENDPOINTS.adjust, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              lot_id: lotId,
              status,
            }),
          });
        } catch (err) {
          console.error("Status save failed:", err);
          cell.setValue(oldValue, true);
          toast("Save failed");
          return;
        }

        try {
          await loadData();
          toast("Saved");
        } catch (err) {
          console.error("Inventory reload failed:", err);
          toast("Saved, but the table could not reload");
        }
      },
    },

    {
      title: "Container",
      field: "container",
      width: 300,

      formatter: (cell) => {
        const current = cell.getValue() ?? "";
        const wrapper = document.createElement("div");

        wrapper.style.cssText =
          "display:flex; align-items:center; gap:12px; height:100%;";

        for (const [value, text] of [
          ["", "—"],
          ["egg", "Egg"],
          ["bag", "Bag"],
          ["box", "Box"],
          ["tray", "Tray"],
          // ["wip", "WIP"],
          // ["mrb", "MRB"],
          // ["rework", "Rework"]
        ]) {
          const label = document.createElement("label");
          label.style.cssText =
            "display:flex; align-items:center; gap:4px; cursor:pointer;";

          const radio = document.createElement("input");
          radio.type = "radio";
          radio.value = value;
          radio.checked = current === value;

          label.append(radio, document.createTextNode(text));
          wrapper.append(label);

          radio.addEventListener("click", (e) => e.stopPropagation());

          radio.addEventListener("change", async () => {
            const inputs = wrapper.querySelectorAll("input");
            inputs.forEach((input) => {
              input.disabled = true;
            });

            try {
              const { lot_id } = cell.getRow().getData();

              await jfetch(ENDPOINTS.adjust, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  lot_id,
                  container: value,
                }),
              });
            } catch (err) {
              console.error("Container save failed:", err);

              inputs.forEach((input) => {
                input.checked = input.value === current;
                input.disabled = false;
              });

              toast("Save failed");
              return;
            }

            cell.setValue(value);
            toast("Saved");
          });
        }

        return wrapper;
      },
    },

    countedColumn("Counted<br>Rework", "counted_rework_qty"),

    countedColumn("Counted<br>WIP", "counted_wip_qty"),


    {
      title: "Note",
      field: "note",
      width: 400,
      editor: "input",

      cellEdited: async function (cell) {
        const oldValue = cell.getOldValue();

        try {
          const row = cell.getRow().getData();

          const updated = await jfetch(ENDPOINTS.adjust, {
            method: "POST",
            body: JSON.stringify({
              lot_id: row.lot_id,
              note: cell.getValue()
            })
          });

          cell.getRow().update(updated);
          toast("Saved");

        } catch (err) {
          cell.setValue(oldValue, true);
          toast("Save failed");
        }
      }
    },

    {
      title: "Used by<br>Other Lots",
      field: "used_by_other_lots",
      hozAlign: "right",
      width: 130,
    },
    {
      title: "From Lot",
      field: "from_lot",
      width: 110,
    },
    {
      title: "From Lot<br>QTY",
      field: "from_lot_qty",
      hozAlign: "right",
      width: 95,
    },


    // {

    //   title: "",
    //   width: 100,

    //   formatter() {

    //     return `
    //                 <button class="btn btn-sm btn-primary">
    //                     Adjust
    //                 </button>
    //             `;

    //   },

    //   async cellClick(e, cell) {

    //     const row = cell.getRow().getData();

    //     const qty = prompt(
    //       `Adjust Qty (${row.lot_no})`,
    //       row.qty_adjust
    //     );

    //     if (qty === null) return;

    //     const updated = await jfetch(
    //       ENDPOINTS.adjust,
    //       {
    //         method: "POST",
    //         body: JSON.stringify({
    //           lot_id: row.lot_id,
    //           qty: Number(qty),
    //           note: "Manual"
    //         })
    //       }
    //     );

    //     cell.getRow().update({

    //       qty_adjust: updated.qty_adjust,
    //       qty_on_hand: updated.qty_on_hand,
    //       status: updated.status

    //     });

    //     toast("Adjusted");
    //   }

    // }

  ];

}
function initTable() {
  table = new Tabulator("#listBody", {
    layout: "fitColumns",
    height: "100%",
    data: [],
    columns: makeColumns(),

    initialSort: [
      { column: "lot_no", dir: "asc" },
    ],

    rowFormatter: function (row) {

      const data = row.getData();
      const el = row.getElement();

      if (
        highlightLotId &&
        String(data.lot_id) === String(highlightLotId)
      ) {

        el.style.setProperty(
          "background-color",
          "#fff3a3",
          "important"
        );

        el.style.boxShadow =
          "inset 5px 0 0 #f59e0b";

        el.style.fontWeight = "bold";

      } else {

        el.style.removeProperty("background-color");
        el.style.removeProperty("box-shadow");
        el.style.removeProperty("font-weight");

      }

    },

  });
}
let inventoryRequestId = 0;

async function loadData() {
  const requestId = ++inventoryRequestId;
  const search = $("_q")?.value.trim() ?? "";
  const params = new URLSearchParams({ limit: "200" });

  if (search) {
    params.set("q", search);
  }

  // const rows = await jfetch(`${ENDPOINTS.list}?${params}`);
  const rows = await jfetch(`${ENDPOINTS.list}?${params}`, {
    cache: "no-store",
  });
  if (requestId === inventoryRequestId) {

  await table.setData(rows);

  // Auto scroll to highlighted lot
  if (
    highlightLotId &&
    !hasScrolledToLot &&
    requestId === inventoryRequestId
  ) {

    const targetRow = table.getRows().find(row =>
      String(row.getData().lot_id) === String(highlightLotId)
    );

    if (targetRow) {

      await targetRow.scrollTo("center", true);

      hasScrolledToLot = true;

    }

  }
}
}

function bindSearch() {
  const box = $("_q");
  if (!box) return;

  let timer;

  box.addEventListener("input", () => {
    clearTimeout(timer);

    timer = setTimeout(async () => {
      try {
        await loadData();
      } catch (err) {
        console.error("Inventory search failed:", err);
        toast("Search failed");
      }
    }, 300);
  });
}

function bindButtons() {

  $("_add").innerHTML = "Rebuild All";

  $("_add").onclick = async () => {

    await jfetch(
      ENDPOINTS.rebuild,
      {
        method: "POST"
      }
    );

    toast("Inventory Rebuilt");

    loadData();

  };

}

document.addEventListener("DOMContentLoaded", async () => {
  initTable();

  bindSearch();
  bindButtons();

  // Get lot number from URL
  const params = new URLSearchParams(window.location.search);
  const lotNo = params.get("q");

  if (lotNo && $("_q")) {
    $("_q").value = lotNo;
  }

  await loadData();
});