// /static/js/manage-shoptraveler.js

import { $, jfetch, toast } from "./api.js";

/* ===================================== */
/* CONFIG */
/* ===================================== */

const API_URL =
    "/api/v1/reports/shop-traveler-status";

const UI = {
    q: "_q",
    reload: "_reload",
    export: "_export",
    table: "listBody",
};

/* ===================================== */
/* STATE */
/* ===================================== */

let els = {};
let table = null;

/* ===================================== */
/* FORMAT */
/* ===================================== */

function formatDate(v) {

    if (!v) return "";

    const [y, m, d] =
        String(v)
            .substring(0, 10)
            .split("-");

    return `${m}/${d}/${y.slice(-2)}`;
}
/* ===================================== */
/* EXPORT */
/* ===================================== */

function exportExcel() {

    table.download(
        "xlsx",
        "shop_traveler_status.xlsx",
        {

            sheetName:
                "ShopTraveler",

            downloadDataFormatter:
                (data) => {

                    return data.map((d) => ({

                        Lot:
                            d.lot_no,

                        Part:
                            d.part_no,

                        Rev:
                            d.rev,

                        Customer:
                            d.customer_code,

                        "Current OP":
                            d.step_code,

                        "Current Step":
                            d.step_name,

                        "OP Status":
                            d.op_status,

                        Progress:
                            d.progress_percent,

                        Operator:
                            d.operator_name,

                        Machine:
                            d.machine_code,

                        Receive:
                            d.total_receive,

                        Accept:
                            d.total_accept,

                        Reject:
                            d.total_reject,

                        Remain:
                            d.remain_qty,

                        "Last Activity":
                            formatDate(
                                d.last_work_date
                            ),

                    }));
                },
        }
    );
}

/* ===================================== */
/* COLUMNS */
/* ===================================== */

function makeColumns() {

    return [

        
        {
            title: "Last ",
            field: "last_work_date",
            width: 80,

            sorter: function (a, b) {

                const da = new Date(a);
                const db = new Date(b);

                return da - db;
            },

            formatter: (cell) =>
                formatDate(cell.getValue())
        },
        /* ===================================== */
        /* LOT */
        /* ===================================== */

        {
            title: "Lot",
            field: "lot_no",
            width: 80,

            formatter: (cell) => {

                const row =
                    cell.getRow().getData();

                return `

          <div style="
            display:flex;
            align-items:center;
            gap:6px;
          ">

            <a
              href="/static/traveler-detail.html?lot_id=${row.lot_id}"
              style="
                color:#2563eb;
                text-decoration:underline;
                font-weight:600;
              "
            >
              ${row.lot_no || ""}
            </a>

          </div>

        `;
            },
        },

        /* ===================================== */
        /* PART */
        /* ===================================== */

        {
            title: "Part",
            field: "part_no",
            width: 120,

            formatter: (cell) => {

                const d = cell.getData();

                const rev =
                    d.rev
                        ? ` (${d.rev})`
                        : "";

                const ecar =
                    d.ecar === "Y"
                        ? `
                <a
                    href="/static/ecars.html?q=${encodeURIComponent(d.part_no || "")}"
                    style="
                        color:#c0392b;
                        font-weight:bold;
                        text-decoration:none;
                    "
                >
                    ⛔ CAR
                </a>
                `
                        : "";

                const icar =
                    d.icar === "Y"
                        ? `
                <a
                    href="/static/icars.html?q=${encodeURIComponent(d.part_no || "")}"
                    style="
                        color:#2980b9;
                        font-weight:bold;
                        text-decoration:none;
                    "
                >
                    ⚠️ ICAR
                </a>
                `
                        : "";

                const tags =
                    [ecar, icar]
                        .filter(Boolean)
                        .join(" | ");

                return `

            <div>

                <div style="font-weight:bold;">
                    ${d.part_no || ""}
                    ${rev}
                </div>

                ${tags
                        ? `
                        <div
                            style="
                                margin-top:2px;
                                font-size:11px;
                            "
                        >
                            ${tags}
                        </div>
                    `
                        : ""
                    }

            </div>

        `;
            }
        },

        {
            title: "Drawing",
            width: 100,
            headerSort: false,
            hozAlign: "center",
            download: false,
            formatter(cell) {
                const row = cell.getRow().getData();
                if (!row.lot_id) return "—";
                const button = document.createElement("button");
                button.type = "button";
                button.className = "btn-mini";
                button.textContent = "📐 View";
                button.title = "Preview drawing for lot " + (row.lot_no ?? row.lot_id);
                button.onclick = (event) => {
                    event.stopPropagation();
                    previewDrawing(row.lot_id);
                };
                return button;
            }
        },

        /* ===================================== */
        /* CUSTOMER */
        /* ===================================== */
        {
            title: "Customer",
            field: "customer_code",
            width: 80,
        },

        /* ===================================== */
        /* CURRENT OP */
        /* ===================================== */
        {
            title: "OP",
            field: "current_op",
            width: 160,

           formatter: (cell) => {

    const row =
        cell.getRow().getData();

    const status =
        String(
            row.current_status || ""
        ).toLowerCase();

    const colors = {

        pending: "#6b7280",

        running: "#3b82f6",

        passed: "#10b981",

        failed: "#ef4444",
    };

    return `

<div class="op-card">

    <div style="
        font-weight:700;
        font-size:14px;
        color:#2563eb;
    ">
        ${row.current_op || "-"}
        <span style="
            color:${colors[status] || "#6b7280"};
            font-weight:600;
            margin-left:4px;
        ">
            (${status})
        </span>
    </div>

    <div class="op-sub">
        ${row.current_operation || ""}
    </div>

</div>

    `;
},
        },
        /* ===================================== */
        /* OPERATOR */
        /* ===================================== */

        /* ===================================== */
        /* OPERATOR */
        /* ===================================== */

        {
            title: "Operator",
            field: "current_operator",
            width: 80,
            sorter: "string",

            formatter: (cell) => {

                return `
            <div>
                ${cell.getValue() || "-"}
            </div>
        `;
            },
        },

        /* ===================================== */
        /* MACHINE */
        /* ===================================== */

        {
            title: "Machine",
            field: "current_machine",
            width: 80,
            sorter: "string",
        },

        /* ===================================== */
        /* RECEIVE */
        /* ===================================== */

        {
            title: "Receive",
            field: "current_receive",
            width: 90,
            hozAlign: "right",
        },

        /* ===================================== */
        /* ACCEPT */
        /* ===================================== */

        {
            title: "Accept",
            field: "current_accept",
            width: 90,
            hozAlign: "right",
        },

        /* ===================================== */
        /* REJECT */
        /* ===================================== */

        {
            title: "Reject",
            field: "current_reject",
            width: 90,
            hozAlign: "right",
        },

        /* ===================================== */
        /* REMAIN */
        /* ===================================== */

        {
            title: "Remain",
            field: "current_remain",
            width: 90,
            hozAlign: "right",
        },

        {
            title: "First Input",
            field: "first_input_qty",
            width: 110,
            hozAlign: "right",
        },

        {
            title: "Final Good",
            field: "final_good_qty",
            width: 110,
            hozAlign: "right",
        },

        {
            title: "Yield %",
            field: "production_yield",
            width: 110,
            hozAlign: "right",

            formatter: function (cell) {

                const v =
                    Number(
                        cell.getValue() || 0
                    );

                let color = "#ef4444";

                if (v >= 95)
                    color = "#10b981";

                else if (v >= 80)
                    color = "#f59e0b";

                return `
            <div style="
                font-weight:700;
                color:${color};
            ">
                ${v.toFixed(2)}%
            </div>
        `;
            }
        },
        /* ===================================== */
        /* PROGRESS */
        /* ===================================== */
        {
            title: "% Progress",
            field: "progress_percent",
            width: 120,
            hozAlign: "center",

            sorter: (a, b) => {
                return Number(a || 0) - Number(b || 0);
            },

            formatter: (cell) => {

                const v =
                    Number(
                        cell.getValue() || 0
                    );

                let color =
                    "#ef4444";

                if (v >= 100)
                    color = "#10b981";

                else if (v >= 50)
                    color = "#f59e0b";

                else if (v > 0)
                    color = "#3b82f6";

                return `
            <div
            class="progress-bar"
            style="
                position:relative;
                height:22px;
            "
            >

            <div
                class="progress-inner"
                style="
                width:${v}%;
                background:${color};
                height:100%;
                "
            ></div>

            <div style="
                position:absolute;
                top:0;
                left:0;
                width:100%;
                height:100%;

                display:flex;
                align-items:center;
                justify-content:center;

                color:black;
                font-weight:700;
                font-size:12px;
            ">

                ${v.toFixed(0)}%

            </div>

            </div>
            `;
            },
        },


        {
            title: "Lot Status",
            field: "lot_status",
            width: 140,
            hozAlign: "center",

            editor: "select",

            editorParams: {
                values: {
                    not_start: "Not Start",
                    in_process: "In Process",
                    shipped: "Shipped",
                    completed: "Completed",
                    canceled: "Canceled",
                }
            },

            formatter: (cell) => {
                const v = cell.getValue();
                const colors = {
                    not_start: "#6b7280",
                    in_process: "#3b82f6",
                    hold: "#f59e0b",
                    completed: "#10b981",
                    canceled: "#ef4444",
                };

                return `
        <span style="
            background:${colors[v] || "#6b7280"};
            color:white;
            padding:4px 8px;
            border-radius:6px;
            font-weight:600;
        ">
            ${v || ""}
        </span>
        `;
            },

            cellEdited: async (cell) => {
                const row =
                    cell.getRow().getData();

                try {
                    await jfetch(
                        `/api/v1/lots/${row.lot_id}/status`,
                        {
                            method: "PUT",
                            headers: {
                                "Content-Type":
                                    "application/json"
                            },

                            body: JSON.stringify({
                                status:
                                    cell.getValue()
                            })
                        }
                    );
                    toast("Lot status updated");

                } catch (err) {
                    toast("Update failed", false);
                    cell.restoreOldValue();
                }
            }
        },

        /* ===================================== */
        /* LAST ACTIVITY */
        /* ===================================== */

        {
            title: "Lot Note",
            field: "lot_note",
            width: 250,

            editor: "textarea",

            formatter: "textarea",

            cellEdited: async (cell) => {

                const row =
                    cell.getRow().getData();

                try {

                    await jfetch(
                        `/api/v1/lots/${row.lot_id}`,
                        {
                            method: "PUT",
                            headers: {
                                "Content-Type":
                                    "application/json"
                            },
                            body: JSON.stringify({
                                note: cell.getValue()
                            })
                        }
                    );

                    toast("Note updated");

                } catch (err) {

                    toast(
                        "Update failed",
                        false
                    );

                    cell.restoreOldValue();
                }
            }
        },
    ];


}

/* ===================================== */
/* FILTER */
/* ===================================== */

function applyFilter() {
    const q =
        els[UI.q]
            .value
            .trim()
            .toLowerCase();

    const status =
        document.querySelector(
            'input[name="lot_status"]:checked'
        )?.value || "";

    table.clearFilter(true);

    /* SEARCH */

    if (q) {
        table.addFilter((d) => {
            return (
                String(
                    d.lot_no || ""
                )
                    .toLowerCase()
                    .includes(q)

                ||

                String(
                    d.part_no || ""
                )
                    .toLowerCase()
                    .includes(q)

                ||

                String(
                    d.customer_code || ""
                )
                    .toLowerCase()
                    .includes(q)

                ||

                String(
                    d.current_op || ""
                )
                    .toLowerCase()
                    .includes(q)

            );
        });
    }

    /* STATUS */

    if (status) {
        table.addFilter(
            "current_status",
            "=",
            status
        );
    }
}

/* ===================================== */
/* LOAD */
/* ===================================== */

async function loadData() {

    els[UI.reload]
        .disabled = true;

    try {
        const rows =
            await jfetch(API_URL);

        console.log(
            "shop traveler rows",
            rows
        );
        table.setData(rows);

        applyFilter();

        // table.setSort(
        //     "progress_percent",
        //     "desc"
        // );

        toast(
            `Loaded ${rows.length} travelers`
        );

    } catch (err) {

        console.error(err);

        toast(
            err?.message ||
            "Load failed",
            false
        );
    }

    els[UI.reload]
        .disabled = false;
}

/* ===================================== */
/* INIT TABLE */
/* ===================================== */

function initTable() {

    table =
        new Tabulator(
            `#${UI.table}`,
            {
                layout:
                    "fitColumns",

                height:
                    "100%",

                placeholder:
                    "No traveler data",

                columns:
                    makeColumns(),

                initialSort: [
                    {
                        column:
                            "last_work_date",

                        dir:
                            "desc",
                    },
                ],
            }
        );

    window.table =
        table;
}

/* ===================================== */
/* START */
/* ===================================== */

document.addEventListener(
    "DOMContentLoaded",
    () => {

        Object
            .values(UI)
            .forEach((id) => {

                els[id] = $(id);

            });

        initTable();
        loadData();
        /* SEARCH */

        els[UI.q]
            .addEventListener(
                "input",
                () => {

                    clearTimeout(
                        window._flt
                    );

                    window._flt =
                        setTimeout(
                            applyFilter,
                            300
                        );
                }
            );

        /* EXPORT */

        els[UI.export]
            .addEventListener(
                "click",
                exportExcel
            );

        /* RADIO */

        document
            .querySelectorAll(
                'input[name="lot_status"]'
            )
            .forEach((radio) => {

                radio
                    .addEventListener(
                        "change",
                        applyFilter
                    );

            });

        /* RELOAD */

        els[UI.reload]
            .addEventListener(
                "click",
                loadData
            );

    }
);
async function previewDrawing(lotId) {
  if (!lotId) return toast("Missing lot_id", false);
  const url = `/api/v1/lot_stamp/${encodeURIComponent(lotId)}`;
  const dialog = document.createElement("dialog");
  dialog.setAttribute("aria-label", "Drawing PDF preview");
  dialog.style.cssText = "width:96vw;height:94dvh;padding:0;border:0;border-radius:10px;overflow:hidden";
  dialog.innerHTML = `
    <div style="display:flex;flex-direction:column;height:100%">
      <header style="display:flex;align-items:center;gap:12px;padding:10px">
        <strong style="flex:1">Drawing PDF</strong>
        <button type="button" class="btn-mini" autofocus>Close</button>
      </header>
      <p role="status" style="margin:auto;padding:16px">Loading drawing…</p>
      <iframe hidden title="Drawing PDF" style="width:100%;flex:1;min-height:0;border:0"></iframe>
    </div>`;
  const frame = dialog.querySelector("iframe");
  const status = dialog.querySelector("p");
  const controller = new AbortController();
  let objectUrl;
  dialog.querySelector("button").onclick = () => dialog.close();
  dialog.onclose = () => {
    controller.abort();
    dialog.remove();
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  };
  document.body.append(dialog);
  dialog.showModal();
  try {
    if (navigator.pdfViewerEnabled === false)
      throw new Error("This browser cannot display PDFs here.");
    const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
    if (!response.ok) throw new Error(`Drawing unavailable (HTTP ${response.status}).`);
    const file = await response.blob();
    if (!(await file.slice(0, 1024).text()).includes("%PDF-"))
      throw new Error("The drawing service did not return a PDF.");
    if (!dialog.open) return;
    objectUrl = URL.createObjectURL(file.slice(0, file.size, "application/pdf"));
    frame.src = objectUrl + "#view=FitH";
    status.hidden = true;
    frame.hidden = false;
  } catch (error) {
    if (dialog.open) status.textContent = error.message || "Unable to load drawing.";
  }
}

