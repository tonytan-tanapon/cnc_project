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
    container.style.gap = "4px";

    // Preview Button

    const previewBtn = document.createElement("button");

    previewBtn.type = "button";
    previewBtn.className = "doc-action-btn";
    previewBtn.textContent = "Preview";
    previewBtn.title = "Preview PDF";

    previewBtn.addEventListener("click", (event) => {

        event.stopPropagation();

        previewDocument(data);

    });


    // Download Button

    const downloadBtn = document.createElement("button");

    downloadBtn.type = "button";
    downloadBtn.className = "doc-action-btn";
    downloadBtn.textContent = "Download";
    downloadBtn.title = "Download PDF";

    downloadBtn.addEventListener("click", (event) => {

        event.stopPropagation();

        downloadDocument(data);

    });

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
// ==================================================
// CREATE TABULATOR TABLE
// ==================================================

function createTable() {

    table = new Tabulator("#documentsTable", {

        layout: "fitData",
        responsiveLayout: false,

        height: "calc(100vh - 180px)",

        index: "id",

        placeholder: "No documents found",

        // ------------------------------------------
        // SERVER-SIDE PAGINATION
        // ------------------------------------------

        pagination: true,

        paginationMode: "remote",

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
            //     headerSort: false,
            // },

            {
                title: "Document Type",
                field: "document_type",
                width: 190,
                headerSort: false,

                formatter: function (cell) {

                    const value = cell.getValue();

                    const span = document.createElement("span");

                    span.textContent =
                        DOCUMENT_TYPES[value] || value || "";

                    return span;

                },
            },

            {
                title: "PO No",
                field: "po_number",
                width: 120,
                headerSort: false,
                formatter: "plaintext",
            },

            {
                title: "Lot No",
                field: "lot_number",
                width: 130,
                headerSort: false,
                variableHeight: true,
                formatter: lotLinkFormatter,
            },
            {
                title: "Part No",
                field: "part_number",
                width: 160,
                headerSort: false,
                variableHeight: true,
                formatter: multilineFormatter,
            },

            {
                title: "Rev",
                field: "revision",
                width: 65,
                hozAlign: "center",
                headerSort: false,
                variableHeight: true,
                formatter: multilineFormatter,
            },

            {
                title: "Customer PO",
                field: "customer_po",
                width: 140,
                headerSort: false,
                variableHeight: true,
                formatter: multilineFormatter,
            },

            {
                title: "Customer",
                field: "customer_code",
                width: 120,
                headerSort: false,
                variableHeight: true,
                formatter: multilineFormatter,
            },



            {
                title: "File Name",
                field: "file_name",
                minWidth: 250,
                widthGrow: 3,
                variableHeight: true,
                formatter: "plaintext",
                headerSort: false,

                cellClick: function (event, cell) {

                    previewDocument(
                        cell.getRow().getData()
                    );

                },
            },



            {
                title: "Modified",
                field: "modified_at",
                width: 110,
                hozAlign: "center",
                headerSort: false,

                formatter: function (cell) {

                    return formatDate(
                        cell.getValue()
                    );

                },
            },

            {
                title: "Note",
                field: "note",
                minWidth: 150,
                variableHeight: true,
                formatter: "plaintext",
                headerSort: false,
            },

            {
                title: "Actions",
                width: 185,
                headerSort: false,
                hozAlign: "center",
                formatter: actionFormatter,
            },

        ],

    });


    // Double-click row to preview

    table.on("rowDblClick", function (event, row) {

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