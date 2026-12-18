const API_URL = "/api/v1/documents";

const $ = (id) => document.getElementById(id);

let table = null;
let currentDocument = null;
let searchTimer = null;


// ==================================================
// DOCUMENT TYPE LABELS
// ==================================================

const DOCUMENT_TYPES = {
    supplier_po: "Supplier PO",
    supplier_cert: "Supplier Certificate",
    material_cert: "Material Certificate",
    cofc: "Certificate of Conformance",
    drawing: "Drawing",
    lot_open: "Lot Open",
    lot_closed: "Lot Closed",
    blueprint: "Blueprint",
};


// ==================================================
// URL PARAMETERS
// ==================================================

const urlParams = new URLSearchParams(
    window.location.search
);

let exactFilters = {
    po_number: urlParams.get("po_number") || "",
    lot_number: urlParams.get("lot_number") || "",
    part_number: urlParams.get("part_number") || "",
    revision: urlParams.get("revision") || "",
};
async function copyFilePath(filePath) {

    if (!filePath) return;

    // Modern clipboard API
    if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(filePath);
        return;
    }

    // Fallback for local HTTP server
    const textarea = document.createElement("textarea");

    textarea.value = filePath;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";

    document.body.appendChild(textarea);

    textarea.select();

    try {
        if (!document.execCommand("copy")) {
            throw new Error("Copy failed");
        }
    } finally {
        textarea.remove();
    }
}
function filePathFormatter(cell) {

    const fullPath = cell.getValue() || "";

    // Remove filename
    const folderPath = fullPath.replace(/[\\/][^\\/]+$/, "");

    // Convert server path to client path
    const filePath = folderPath.replace(
        /^Z:\\Topnotch Group\\/i,
        "Z:\\"
    );

    const container = document.createElement("div");

    container.style.display = "flex";
    container.style.alignItems = "flex-start";
    container.style.gap = "6px";
    container.style.width = "100%";

    // File path text
    const text = document.createElement("span");

    text.textContent = filePath;

    text.style.flex = "1";
    text.style.minWidth = "0";
    text.style.whiteSpace = "normal";
    text.style.overflowWrap = "anywhere";
    text.style.wordBreak = "break-word";
    text.style.lineHeight = "20px";
    text.style.userSelect = "text";

    container.appendChild(text);

    if (!filePath) return container;

    // Copy icon
    const copyBtn = document.createElement("button");

    copyBtn.type = "button";
    copyBtn.title = "Copy file path";
    copyBtn.setAttribute("aria-label", "Copy file path");

    const copyIcon = `
        <svg width="16" height="16" viewBox="0 0 24 24"
            fill="none" stroke="currentColor"
            stroke-width="2" stroke-linecap="round"
            stroke-linejoin="round">
            <rect x="8" y="8" width="12" height="12" rx="2"/>
            <path d="M16 8V6a2 2 0 0 0-2-2H6
                     a2 2 0 0 0-2 2v8
                     a2 2 0 0 0 2 2h2"/>
        </svg>
    `;

    copyBtn.innerHTML = copyIcon;

    copyBtn.style.flexShrink = "0";
    copyBtn.style.border = "none";
    copyBtn.style.background = "transparent";
    copyBtn.style.cursor = "pointer";
    copyBtn.style.color = "#2563eb";
    copyBtn.style.padding = "2px 4px";

    copyBtn.addEventListener("click", async (event) => {

        event.stopPropagation();

        try {

            await copyFilePath(filePath);

            copyBtn.textContent = "✓";
            copyBtn.style.color = "#16a34a";
            copyBtn.title = "Copied!";

            setTimeout(() => {
                copyBtn.innerHTML = copyIcon;
                copyBtn.style.color = "#2563eb";
                copyBtn.title = "Copy file path";
            }, 1500);

        } catch (error) {

            console.error("Copy failed:", error);
            alert("Unable to copy file path.");

        }
    });

    copyBtn.addEventListener("dblclick", (event) => {
        event.stopPropagation();
    });

    container.appendChild(copyBtn);

    return container;
}
// ==================================================
// API REQUEST
// ==================================================

async function jfetch(url, options = {}) {

    const response = await fetch(url, {
        credentials: "same-origin",
        ...options,
    });

    if (!response.ok) {

        const message = await response.text();

        throw new Error(
            `${response.status}: ${message}`
        );

    }

    return response.json();

}


// ==================================================
// FORMAT FILE SIZE
// ==================================================

function formatFileSize(bytes) {

    if (bytes === null || bytes === undefined) {
        return "";
    }

    if (bytes === 0) {
        return "0 B";
    }

    const units = [
        "B",
        "KB",
        "MB",
        "GB",
        "TB"
    ];

    const index = Math.min(
        Math.floor(Math.log(bytes) / Math.log(1024)),
        units.length - 1
    );

    const value = bytes / Math.pow(1024, index);

    return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;

}


// ==================================================
// FORMAT DATE
// ==================================================

function formatDate(value) {

    if (!value) return "";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "";
    }

    const mm = String(
        date.getMonth() + 1
    ).padStart(2, "0");

    const dd = String(
        date.getDate()
    ).padStart(2, "0");

    const yy = String(
        date.getFullYear()
    ).slice(-2);

    return `${mm}/${dd}/${yy}`;

}


// ==================================================
// LOAD DOCUMENT TYPES
// ==================================================
async function loadDocumentTypes() {
    const container = $("documentTypeCheckboxes");

    const types = await jfetch(`${API_URL}/types`);

    const selectedTypes = (
        urlParams.get("document_type") || ""
    ).split(",").filter(Boolean);

    container.replaceChildren();

    for (const type of types) {
        const label = document.createElement("label");

        label.className = "document-type-option";

        const checkbox = document.createElement("input");

        checkbox.type = "checkbox";
        checkbox.name = "document_type";
        checkbox.value = type;

        checkbox.checked =
            selectedTypes.length === 0 ||
            selectedTypes.includes(type);

        label.appendChild(checkbox);

        label.appendChild(
            document.createTextNode(
                DOCUMENT_TYPES[type] || type
            )
        );

        container.appendChild(label);
    }

    updateAllDocumentTypes();
}

function getDocumentTypeCheckboxes() {
    return Array.from(
        document.querySelectorAll(
            '#documentTypeCheckboxes input[type="checkbox"]'
        )
    );
}

function updateAllDocumentTypes() {
    const boxes = getDocumentTypeCheckboxes();

    const checkedCount = boxes.filter(
        box => box.checked
    ).length;

    $("allDocumentTypes").checked =
        boxes.length > 0 &&
        checkedCount === boxes.length;

    $("allDocumentTypes").indeterminate =
        checkedCount > 0 &&
        checkedCount < boxes.length;
}

// ==================================================
// BUILD SEARCH PARAMETERS
// ==================================================

function getSearchParams() {
    const params = {};

    const q = $("searchInput").value.trim();

    const boxes = getDocumentTypeCheckboxes();

    const selectedTypes = boxes
        .filter(box => box.checked)
        .map(box => box.value);

    if (q) {
        params.q = q;
    }

    if (selectedTypes.length === 0) {
        params.document_type = "__none__";
    } else {
        params.document_type = selectedTypes.join(",");
    }

    for (const [key, value] of Object.entries(exactFilters)) {
        if (value) {
            params[key] = value;
        }
    }

    return params;
}


// ==================================================
// PDF PREVIEW
// ==================================================

function previewDocument(documentData) {

    currentDocument = documentData;

    $("pdfTitle").textContent =
        documentData.file_name || "PDF Preview";

    $("pdfFrame").src =
        documentData.preview_url ||
        `${API_URL}/${documentData.id}/preview`;

    $("pdfModal").classList.add("active");

    $("closePdfBtn").focus();

}


// ==================================================
// CLOSE PDF PREVIEW
// ==================================================

function closePreview() {

    $("pdfModal").classList.remove("active");

    $("pdfFrame").src = "about:blank";

    currentDocument = null;

}


// ==================================================
// DOWNLOAD DOCUMENT
// ==================================================

function downloadDocument(documentData) {

    const url =
        documentData.download_url ||
        `${API_URL}/${documentData.id}/download`;

    const link = document.createElement("a");

    link.href = url;

    link.download = documentData.file_name || "";

    document.body.appendChild(link);

    link.click();

    link.remove();

}


// ==================================================
// OPEN PDF IN NEW TAB
// ==================================================

function openDocument(documentData) {

    const url =
        documentData.preview_url ||
        `${API_URL}/${documentData.id}/preview`;

    window.open(
        url,
        "_blank",
        "noopener,noreferrer"
    );

}


// ==================================================
// ACTION BUTTON FORMATTER
// ==================================================

function actionFormatter(cell) {

    const data = cell.getRow().getData();

    const container = document.createElement("div");

    container.style.display = "flex";
    container.style.gap = "6px";
    container.style.justifyContent = "center";
    container.style.alignItems = "center";

    function createIconButton(title, svg, color, action) {

        const btn = document.createElement("button");

        btn.type = "button";
        btn.title = title;
        btn.setAttribute("aria-label", title);
        btn.innerHTML = svg;

        btn.style.display = "inline-flex";
        btn.style.alignItems = "center";
        btn.style.justifyContent = "center";
        btn.style.width = "30px";
        btn.style.height = "28px";
        btn.style.padding = "4px";
        btn.style.border = "1px solid #ddd";
        btn.style.borderRadius = "4px";
        btn.style.background = "transparent";
        btn.style.color = color;
        btn.style.cursor = "pointer";

        btn.addEventListener("click", (event) => {
            event.stopPropagation();
            action(data);
        });

        btn.addEventListener("dblclick", (event) => {
            event.stopPropagation();
        });

        return btn;
    }

    // Preview icon
    const previewBtn = createIconButton(
        "Preview PDF",
        `<svg width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="2"
            stroke-linecap="round" stroke-linejoin="round">
            <path d="M2 12s3.6-7 10-7 10 7 10 7
                     -3.6 7-10 7-10-7-10-7Z"/>
            <circle cx="12" cy="12" r="3"/>
        </svg>`,
        "#2563eb",
        previewDocument
    );

    // Download icon
    const downloadBtn = createIconButton(
        "Download PDF",
        `<svg width="18" height="18" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="2"
            stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3v12"/>
            <path d="m7 10 5 5 5-5"/>
            <path d="M4 16v5h16v-5"/>
        </svg>`,
        "#16a34a",
        downloadDocument
    );

    container.appendChild(previewBtn);
    container.appendChild(downloadBtn);

    return container;
}

function multilineFormatter(cell) {
    const value = cell.getValue();

    const div = document.createElement("div");

    div.style.whiteSpace = "pre";
    div.style.lineHeight = "24px";

    div.textContent = value ?? "";

    return div;
}

function createLotSearchButton(lotNo) {

    const btn = document.createElement("button");

    btn.type = "button";
    btn.textContent = "🔍";
    btn.title = `Search documents for ${lotNo}`;
    btn.setAttribute("aria-label", btn.title);

    btn.style.border = "none";
    btn.style.background = "transparent";
    btn.style.cursor = "pointer";
    btn.style.padding = "0 4px";
    btn.style.marginLeft = "4px";
    btn.style.fontSize = "12px";

    btn.addEventListener("click", (event) => {

        event.preventDefault();
        event.stopPropagation();

        clearTimeout(searchTimer);

        // Clear previous exact filters
        exactFilters = {
            po_number: "",
            lot_number: "",
            part_number: "",
            revision: "",
        };

        // Put Lot No into search box
        $("searchInput").value = lotNo;

        // Search immediately
        searchDocuments();

    });

    btn.addEventListener("dblclick", (event) => {
        event.stopPropagation();
    });

    return btn;
}

function lotLinkFormatter(cell) {

    const data = cell.getRow().getData();
    const relations = data.relations || [];

    const container = document.createElement("div");

    container.style.lineHeight = "24px";
    container.style.whiteSpace = "pre";

    // Use database Lot No when no relations exist
    const lots = relations.length
        ? relations
        : String(cell.getValue() || "")
            .split("\n")
            .filter(Boolean)
            .map(lotNo => ({
                lot_number: lotNo,
                lot_id: null
            }));

    for (const relation of lots) {

        const lotNo = relation.lot_number || "";

        const line = document.createElement("div");

        line.style.height = "24px";
        line.style.display = "flex";
        line.style.alignItems = "center";

        if (relation.lot_id) {

            const link = document.createElement("a");

            link.href =
                `/static/traveler-detail.html?lot_id=${encodeURIComponent(relation.lot_id)}`;

            link.textContent = lotNo;

            link.target = "_blank";
            link.rel = "noopener noreferrer";

            link.style.color = "#2563eb";
            link.style.textDecoration = "underline";
            link.style.cursor = "pointer";

            link.addEventListener("click", (event) => {
                event.stopPropagation();
            });

            link.addEventListener("dblclick", (event) => {
                event.stopPropagation();
            });

            line.appendChild(link);

        } else {

            const span = document.createElement("span");

            span.textContent = lotNo;

            line.appendChild(span);
        }

        // Add search icon beside Lot No
        if (lotNo) {
            line.appendChild(
                createLotSearchButton(lotNo)
            );
        }

        container.appendChild(line);
    }

    return container;
}

function completedDateEditor(
    cell,
    onRendered,
    success,
    cancel
) {
    const input = document.createElement("input");

    input.type = "date";
    input.style.width = "100%";
    input.style.boxSizing = "border-box";

    const oldValue = cell.getValue()
        ? String(cell.getValue()).substring(0, 10)
        : "";

    input.value = oldValue;

    let finished = false;

    function save() {
        if (finished) return;
        finished = true;

        if (!input.validity.valid) {
            cancel();
            return;
        }

        if (input.value === oldValue) {
            cancel();
        } else {
            success(input.value || null);
        }
    }

    onRendered(() => {
        input.focus();
    });

    // Save only when leaving the input
    input.addEventListener("blur", save);

    input.addEventListener("keydown", (event) => {

        // Prevent Tabulator from intercepting date input
        if (event.key !== "Tab") {
            event.stopPropagation();
        }

        if (event.key === "Enter") {
            event.preventDefault();
            save();
        }

        if (event.key === "Escape") {
            event.preventDefault();
            finished = true;
            cancel();
        }
    });

    input.addEventListener("dblclick", (event) => {
        event.stopPropagation();
    });

    return input;
}

function completedStampFormatter(cell) {

    const button = document.createElement("button");

    button.type = "button";
    button.title = "Stamp Completed Date on PDF";

    button.innerHTML = `
        <svg width="18" height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round">

            <path d="M5 22h14"/>
            <path d="M19 17v-2a2 2 0 0 0-2-2
                h-1a2 2 0 0 1-2-2V9
                a3 3 0 1 0-4 0v2
                a2 2 0 0 1-2 2H7
                a2 2 0 0 0-2 2v2z"/>

        </svg>
    `;

    button.style.width = "30px";
    button.style.height = "28px";
    button.style.border = "1px solid #ddd";
    button.style.borderRadius = "4px";
    button.style.background = "transparent";
    button.style.color = "#16a34a";
    button.style.cursor = "pointer";

    button.disabled = !cell.getRow().getData().completed_at;

    button.addEventListener("click", async (event) => {

        event.preventDefault();
        event.stopPropagation();

        const data = cell.getRow().getData();

        if (!data.completed_at) {
            alert("Please select Completed Date first.");
            return;
        }

        const confirmed = confirm(
            `Stamp Completed Date on PDF?\n\n` +
            `${data.file_name}\n` +
            `${String(data.completed_at).substring(0, 10)}`
        );

        if (!confirmed) return;

        button.disabled = true;

        try {

            const result = await jfetch(
                `${API_URL}/${data.id}/stamp-completed`,
                {
                    method: "POST"
                }
            );

            // Preview updated PDF
            previewDocument({
                ...data,
                preview_url:
                    `${API_URL}/${data.id}/preview?t=${Date.now()}`
            });

            console.log("Stamped:", result.stamp_text);

        } catch (error) {

            console.error("Stamp failed:", error);

            alert(`Stamp failed:\n${error.message}`);

        } finally {

            button.disabled = false;

        }

    });

    button.addEventListener("dblclick", (event) => {
        event.stopPropagation();
    });

    return button;
}
// ==================================================
// CREATE TABULATOR TABLE
// ==================================================

function createTable() {

    table = new Tabulator("#documentsTable", {

        layout: "fitData",
        responsiveLayout: false,

        height: "calc(100vh - 280px)",

        index: "id",

        placeholder: "No documents found",

        // ------------------------------------------
        // SERVER-SIDE PAGINATION
        // ------------------------------------------

        pagination: true,
        paginationMode: "remote",
        sortMode: "remote",

        paginationSize: 50,

        paginationSizeSelector: [
            25,
            50,
            100,
            200,
            500
        ],

        paginationCounter: "rows",

        // ------------------------------------------
        // API CONFIGURATION
        // ------------------------------------------

        ajaxURL: API_URL,

        ajaxParams: getSearchParams(),

        ajaxRequestFunc: async function (
            url,
            config,
            params
        ) {

            const searchParams = new URLSearchParams();

            for (const [key, value] of Object.entries(params)) {

                if (
                    value !== null &&
                    value !== undefined &&
                    value !== ""
                ) {

                    searchParams.set(key, value);

                }

            }

            return await jfetch(
                `${url}?${searchParams.toString()}`
            );

        },

        ajaxResponse: function (
            url,
            params,
            response
        ) {

            $("documentCount").textContent =
                `${Number(response.total || 0).toLocaleString()} documents found`;

            return response;

        },

        // ------------------------------------------
        // TABLE COLUMNS
        // ------------------------------------------

        columns: [

            // {
            //     title: "ID",
            //     field: "id",
            //     width: 75,
            //     hozAlign: "center",
            //     headerSort: true,
            // },

            {
                title: "Document Type",
                field: "document_type",
                width: 190,
                headerSort: true,

                formatter: function (cell) {

                    const value = cell.getValue();

                    const span = document.createElement("span");

                    span.textContent =
                        DOCUMENT_TYPES[value] || value || "";

                    return span;

                },
            },

            {
                title: "PO",
                field: "po_number",
                width: 80,
                headerSort: true,
                formatter: "plaintext",
            },
            // {
            //     title: "File Name",
            //     field: "file_name",
            //     minWidth: 250,
            //     widthGrow: 3,
            //     variableHeight: true,
            //     formatter: "plaintext",
            //     headerSort: true,

            //     cellClick: function (event, cell) {

            //         previewDocument(
            //             cell.getRow().getData()
            //         );

            //     },
            // },

           {
    title: "File Name",
    field: "file_name",
    width: 330,
    variableHeight: true,
    headerSort: true,
    tooltip: true,

    formatter: function (cell) {

        const container = document.createElement("div");

        container.style.display = "flex";
        container.style.alignItems = "flex-start";
        container.style.gap = "8px";
        container.style.width = "100%";

        // File name
        const fileName = document.createElement("div");

        fileName.textContent = cell.getValue() || "";

        fileName.style.flex = "1";
        fileName.style.minWidth = "0";
        fileName.style.whiteSpace = "normal";
        fileName.style.overflowWrap = "anywhere";
        fileName.style.wordBreak = "break-word";
        fileName.style.lineHeight = "1.4";

        // Existing action buttons
        const actions = actionFormatter(cell);

        actions.style.flexShrink = "0";

        container.appendChild(fileName);
        container.appendChild(actions);

        return container;
    },
},
            {
                title: "Lot No",
                field: "lot_number",
                width: 130,
                headerSort: true,
                variableHeight: true,
                formatter: lotLinkFormatter,
            },




            {
                title: "Part No",
                field: "part_number",
                width: 120,
                headerSort: true,
                variableHeight: true,
                formatter: multilineFormatter,
            },

            {
                title: "Rev",
                field: "revision",
                width: 65,
                hozAlign: "center",
                headerSort: true,
                variableHeight: true,
                formatter: multilineFormatter,
            },

            // {
            //     title: "PO",
            //     field: "customer_po",
            //     width: 140,
            //     headerSort: true,
            //     variableHeight: true,
            //     formatter: multilineFormatter,
            // },

            {
                title: "Customer",
                field: "customer_code",
                width: 120,
                headerSort: true,
                variableHeight: true,
                formatter: multilineFormatter,
            },




            {
                title: "File Path",
                field: "file_path",
                width: 350,
                variableHeight: true,
                formatter: filePathFormatter,
                headerSort: true,
                tooltip: true,
            },


            {
                title: "Modified",
                field: "modified_at",
                width: 110,
                hozAlign: "center",
                headerSort: true,

                formatter: function (cell) {

                    return formatDate(
                        cell.getValue()
                    );

                },
            },

            // {
            //     title: "Completed Date",
            //     field: "completed_at",
            //     width: 150,
            //     hozAlign: "center",
            //     headerHozAlign: "center",
            //     headerSort: true,

            //     editable: true,
            //     editor: completedDateEditor,

            //     formatter: function (cell) {
            //         const value = cell.getValue();

            //         if (!value) return "";

            //         const [year, month, day] =
            //             String(value).substring(0, 10).split("-");

            //         return `${month}/${day}/${year}`;
            //     },
            // },

            // {
            //     title: "Stamp",
            //     field: "completed_stamp",
            //     width: 75,
            //     hozAlign: "center",
            //     headerHozAlign: "center",
            //     headerSort: false,
            //     formatter: completedStampFormatter,
            // },

            {
                title: "Stamp Date",
                field: "completed_at",
                width: 150,
                hozAlign: "center",
                headerHozAlign: "center",
                headerSort: true,

                editable: true,
                editor: completedDateEditor,

                formatter: function (cell) {

                    const container = document.createElement("div");

                    container.style.display = "flex";
                    container.style.alignItems = "center";
                    container.style.justifyContent = "space-between";
                    container.style.gap = "8px";
                    container.style.width = "100%";

                    // Completed Date
                    const dateText = document.createElement("span");

                    dateText.style.flex = "1";
                    dateText.style.cursor = "pointer";

                    const value = cell.getValue();

                    if (value) {

                        const [year, month, day] =
                            String(value).substring(0, 10).split("-");

                        dateText.textContent = `${month}/${day}/${year}`;

                    } else {

                        dateText.textContent = "";

                    }

                    // Reuse existing Stamp button
                    const stampButton = completedStampFormatter(cell);

                    stampButton.style.flexShrink = "0";

                    stampButton.addEventListener("mousedown", (event) => {
                        event.stopPropagation();
                    });

                    container.appendChild(dateText);
                    container.appendChild(stampButton);

                    return container;
                },
            },
            {
                title: "Note",
                field: "note",
                width: 150,
                variableHeight: true,
                formatter: multilineFormatter,
                editor: "textarea",
                headerSort: false,
                editable: true,
            },


        ],

    });

    // Automatically save edited notes

    table.on("cellEdited", async function (cell) {

        const field = cell.getField();
        const data = cell.getRow().getData();
        const value = cell.getValue();

        let endpoint;
        let payload;

        if (field === "note") {

            endpoint = "note";

            payload = {
                note: value ?? ""
            };

        } else if (field === "completed_at") {

            endpoint = "completed";

            payload = {
                completed_at: value
                    ? `${value.substring(0, 10)}T00:00:00`
                    : null
            };

        } else {
            return;
        }

        try {

            await jfetch(`${API_URL}/${data.id}/${endpoint}`, {
                method: "PATCH",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(payload)
            });

            console.log("Updated:", field, data.id);
            if (field === "completed_at") {
                cell.getRow().reformat();
            }

        } catch (error) {

            console.error("Update failed:", error);

            cell.restoreOldValue();

            alert(`Failed to update ${field}\n${error.message}`);
        }

    });
    // Double-click row to preview

    table.on("rowDblClick", function (event, row) {

        const cell = event.target.closest(".tabulator-cell");

        const field = cell?.getAttribute("tabulator-field");

        if (["note", "completed_at"].includes(field)) {
            return;
        }

        previewDocument(row.getData());

    });

    table.on("dataLoadError", function (error) {

        console.error("Document loading failed:", error);

        $("documentCount").textContent =
            "Failed to load documents.";

    });

}


// ==================================================
// SEARCH DOCUMENTS
// ==================================================

async function searchDocuments() {

    if (!table) return;

    try {

        await table.setData(
            API_URL,
            getSearchParams()
        );

    } catch (error) {

        console.error(
            "Search failed:",
            error
        );

    }

}


// ==================================================
// CLEAR SEARCH
// ==================================================

function clearSearch() {

    $("searchInput").value = "";

    getDocumentTypeCheckboxes().forEach(box => {
        box.checked = true;
    });

    updateAllDocumentTypes();

    exactFilters = {
        po_number: "",
        lot_number: "",
        part_number: "",
        revision: "",
    };

    window.history.replaceState(
        {},
        "",
        window.location.pathname
    );

    searchDocuments();

}


// ==================================================
// APPLY URL PARAMETERS
// ==================================================

function applyUrlParams() {

    $("searchInput").value =
        urlParams.get("q") ||
        exactFilters.po_number ||
        exactFilters.lot_number ||
        exactFilters.part_number ||
        "";

}


// ==================================================
// EVENT LISTENERS
// ==================================================

function bindEvents() {

    // Search button

    $("searchBtn").addEventListener(
        "click",
        searchDocuments
    );


    // Clear button

    $("clearBtn").addEventListener(
        "click",
        clearSearch
    );


    // Refresh button

    $("refreshBtn").addEventListener(
        "click",
        searchDocuments
    );


    // Document type filter

    // Select or deselect all document types
    $("allDocumentTypes").addEventListener(
        "change",
        function () {
            getDocumentTypeCheckboxes().forEach(box => {
                box.checked = this.checked;
            });

            updateAllDocumentTypes();
            searchDocuments();
        }
    );

    // Individual document type checkbox
    $("documentTypeCheckboxes").addEventListener(
        "change",
        function () {
            updateAllDocumentTypes();
            searchDocuments();
        }
    );


    // Automatic search

    $("searchInput").addEventListener(
        "input",
        function () {

            clearTimeout(searchTimer);

            // Remove previous exact URL filters
            // when the user starts a new search.

            exactFilters = {
                po_number: "",
                lot_number: "",
                part_number: "",
                revision: "",
            };

            searchTimer = setTimeout(
                searchDocuments,
                400
            );

        }
    );


    // Enter key search

    $("searchInput").addEventListener(
        "keydown",
        function (event) {

            if (event.key === "Enter") {

                clearTimeout(searchTimer);

                searchDocuments();

            }

        }
    );


    // Close PDF modal

    $("closePdfBtn").addEventListener(
        "click",
        closePreview
    );


    // Download PDF from modal

    $("downloadPdfBtn").addEventListener(
        "click",
        function () {

            if (currentDocument) {

                downloadDocument(
                    currentDocument
                );

            }

        }
    );


    // Open PDF in new tab

    $("openPdfBtn").addEventListener(
        "click",
        function () {

            if (currentDocument) {

                openDocument(
                    currentDocument
                );

            }

        }
    );


    // Close modal when clicking outside

    $("pdfModal").addEventListener(
        "click",
        function (event) {

            if (event.target === $("pdfModal")) {

                closePreview();

            }

        }
    );


    // Escape key

    document.addEventListener(
        "keydown",
        function (event) {

            if (event.key === "Escape") {

                closePreview();

            }

        }
    );

}


// ==================================================
// INITIALIZE PAGE
// ==================================================

async function init() {

    applyUrlParams();

    await loadDocumentTypes();

    createTable();

    bindEvents();

}


init().catch((error) => {

    console.error(
        "Document initialization failed:",
        error
    );

    $("documentCount").textContent =
        "Unable to initialize Document Management.";

});