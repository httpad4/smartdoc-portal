/* Shared footer documentation/policy modal (FR-28).
   Topic copy is static and trusted; no user-supplied value is interpolated into
   innerHTML. The dialog is created on first use so the five portal pages stay
   free of hidden modal markup and the auth/chat layouts are untouched. */
(() => {
  "use strict";

  const FOOTER_TOPICS = Object.freeze({
    // KIOSK & SCANNING
    "scan-guides": {
      category: "Kiosk & Scanning",
      title: "Assessment Sheet Scan Guides",
      ctaLabel: "Go to Scanned Batches",
      ctaHref: "batches.html",
      html: `
        <p>At the SmartDoc kiosk, select the class section and assessment type, then start the batch before feeding sheets. The feeder and OCR stages are simulated in this build, so the workflow runs without kiosk hardware.</p>
        <ul>
          <li><strong>Sheet preparation:</strong> Use flat, unfolded A4 or Letter sheets and keep the student number and score box clear of staples or heavy marks.</li>
          <li><strong>Batch size:</strong> A batch accepts up to <code>MAX_PAPERS_PER_BATCH</code> sheets (50 by default); confirm the expected count on the touchscreen.</li>
          <li><strong>Feeding:</strong> Keep sheets aligned in the tray and let each page finish processing before adding another.</li>
        </ul>
      `
    },
    "feeder-troubleshooting": {
      category: "Kiosk & Scanning",
      title: "Feeder & Optical Sensor Troubleshooting",
      ctaLabel: "Check Kiosk Status",
      ctaHref: "index.html",
      html: `
        <p>If scanning pauses with a Jam, Double feed or Empty tray alert, the kiosk keeps the batch position and waits for you to clear the cause:</p>
        <ul>
          <li><strong>Paper jam:</strong> Open the feeder cover, remove the sheet without pulling against the rollers, straighten the stack, close the cover and choose <em>Resume</em>.</li>
          <li><strong>Double feed:</strong> Fan the stack to break static adhesion, reload it and resume.</li>
          <li><strong>Empty tray:</strong> Load the remaining sheets and resume. In the simulator these faults can be triggered from the <code>?dev=1</code> strip for practice.</li>
        </ul>
      `
    },
    "resolution-workflow": {
      category: "Kiosk & Scanning",
      title: "Flagged Record Resolution Workflow",
      ctaLabel: "Open Review Queue",
      ctaHref: "batches.html",
      html: `
        <p>When OCR or schema validation is uncertain about a student number or score, the page is held in the local staging buffer instead of overwriting your ledger:</p>
        <ol>
          <li>Open <strong>Scanned batches</strong> and select an item marked <em>Needs review</em>.</li>
          <li>Inspect the simulated scan alongside the roster candidate proposed by the kiosk.</li>
          <li>Confirm or correct the student number and score, then commit the verified record; rejecting a page keeps it out of the ledger.</li>
        </ol>
      `
    },

    // CLASS LEDGERS
    "ledger-formats": {
      category: "Class Ledgers",
      title: "Supported Class Ledger Formats",
      ctaLabel: "Open Class Ledgers",
      ctaHref: "ledgers.html",
      html: `
        <p>SmartDoc stores verified records locally and exports them for standard university spreadsheet workflows:</p>
        <ul>
          <li><strong>Microsoft Excel (<code>.xlsx</code>):</strong> a class-record workbook with section, assessment, student number, student, score, out-of and date columns.</li>
          <li><strong>Comma-Separated Values (<code>.csv</code>):</strong> a UTF-8 flat export for quick import into an LMS or registrar portal. Assistant query results also offer CSV export.</li>
        </ul>
        <p>Every export is authenticated, scoped to your assigned sections and recorded in the audit log.</p>
      `
    },
    "formula-preservation": {
      category: "Class Ledgers",
      title: "Excel Formula Preservation Engine",
      ctaLabel: "View Class Ledgers",
      ctaHref: "ledgers.html",
      html: `
        <p>Current exports create a fresh workbook or CSV from reviewed scores; they do not flatten or overwrite a faculty-uploaded template.</p>
        <ul>
          <li>Only verified score records are written to the export.</li>
          <li>Template-based population that writes into designated cells while retaining your workbook's formulas is target work and is not available in this build.</li>
        </ul>
      `
    },
    "bulk-csv-upload": {
      category: "Class Ledgers",
      title: "Bulk Class Roster CSV Upload",
      ctaLabel: "Upload Roster in Settings",
      ctaHref: "settings.html",
      html: `
        <p>Importing the official class roster lets the kiosk resolve student identities locally before any cloud validation occurs:</p>
        <ul>
          <li><strong>Required format:</strong> a plain <code>.csv</code> file with one student per line using <code>student_number, full_name</code>.</li>
          <li><strong>Section binding:</strong> create the section code in <strong>Account settings</strong>, select it from the dropdown and import the matching CSV file. The importer caps input at 1,000 rows and 200,000 characters.</li>
        </ul>
      `
    },

    // AI ASSISTANT
    "supported-queries": {
      category: "AI Assistant",
      title: "Supported Natural-Language Queries",
      ctaLabel: "Open AI Assistant",
      ctaHref: "assistant.html",
      html: `
        <p>SmartDoc AI translates plain-language faculty questions into scoped, read-only queries over your assigned class records:</p>
        <ul>
          <li><strong>Score summaries:</strong> <em>"Show me the grade breakdown for my latest scanned batch."</em></li>
          <li><strong>Outlier &amp; flag checks:</strong> <em>"Which students have missing scores or flagged papers needing review?"</em></li>
          <li><strong>Section comparisons:</strong> <em>"Compare mean quiz scores across my assigned sections."</em></li>
        </ul>
      `
    },
    "context-referencing": {
      category: "AI Assistant",
      title: "Batch & Section Context Referencing",
      ctaLabel: "Launch AI Assistant",
      ctaHref: "assistant.html",
      html: `
        <p>Use the toolbar below the composer in the AI Assistant to narrow the context of a question:</p>
        <ul>
          <li><strong>Batch context:</strong> attach a scanned batch so summaries reflect only that assessment session.</li>
          <li><strong>Section scope:</strong> limit the answer to one assigned class section when you teach multiple blocks of the same course.</li>
        </ul>
      `
    },
    "ai-system-concerns": {
      category: "AI Assistant",
      title: "AI Guardrails & Read-Only Boundaries",
      ctaLabel: "View Audit Logs",
      ctaHref: "audit.html",
      html: `
        <p>SmartDoc AI is governed by institutional isolation and data-integrity guardrails:</p>
        <ul>
          <li><strong>Strict read-only access:</strong> only a single <code>SELECT</code> over allowlisted tables is accepted; writes and non-allowlisted tables are rejected.</li>
          <li><strong>Instructor isolation:</strong> queries are scoped to sections assigned to your authenticated faculty account.</li>
          <li><strong>Cloud boundary:</strong> student identifiers in questions are tokenized before an external model call; cloud calls stay off unless <code>CLOUD_AGENT_URL</code> is configured.</li>
        </ul>
      `
    },

    // SUPPORT & PRIVACY
    "data-privacy-compliance": {
      category: "Support & Privacy",
      title: "Data Privacy Compliance (RA 10173)",
      ctaLabel: "Inspect Logs & Audit",
      ctaHref: "audit.html",
      html: `
        <p>SmartDoc is designed around the <strong>Philippine Data Privacy Act of 2012 (Republic Act No. 10173)</strong> principles of legitimate processing, data minimization and local control of student identity:</p>
        <ul>
          <li><strong>Edge-first identity resolution:</strong> student names and numbers are matched locally against the roster you uploaded.</li>
          <li><strong>Pseudonymized cloud validation:</strong> opaque tokens replace raw identifiers before outbound validation; no page images or templates are sent.</li>
          <li><strong>Reviewable audit trail:</strong> roster uploads, score commits and exports are recorded with actor and timestamp. The current log is an ordinary SQLite table, not a tamper-evident chain.</li>
        </ul>
      `
    },
    "technical-support-ticket": {
      category: "Support & Privacy",
      title: "Submit a Technical Support Request",
      ctaLabel: "Email Campus IT Support",
      ctaHref: "mailto:it-support@university.edu?subject=SmartDoc%20Kiosk%20Support%20Request",
      html: `
        <p>If the physical SmartDoc kiosk terminal is unresponsive, offline or needs hardware calibration, include these details when contacting Campus IT Support:</p>
        <ul>
          <li>Kiosk terminal location / room number and the status shown on the Faculty overview page.</li>
          <li>Batch ID or approximate timestamp of the scan session.</li>
          <li>Any error code or message displayed on the kiosk touchscreen.</li>
        </ul>
      `
    },
    "it-helpdesk-diagnostics": {
      category: "Support & Privacy",
      title: "IT Helpdesk & System Diagnostics",
      ctaLabel: "View System Audit Logs",
      ctaHref: "audit.html",
      html: `
        <p>Before escalating a network or sync issue, faculty and lab technicians can check these subsystems:</p>
        <ul>
          <li><strong>Edge-to-portal status:</strong> confirm the <em>Kiosk Online</em> pill on the Faculty overview page; it is a static status label in this build, not a heartbeat probe.</li>
          <li><strong>Staged records:</strong> check <em>Scanned batches</em> for pages awaiting manual student-number confirmation.</li>
          <li><strong>Session credentials:</strong> confirm your 6-digit kiosk PIN is configured under <em>Account settings</em> before authenticating at the terminal.</li>
        </ul>
      `
    },

    // LEGAL & POLICIES
    "terms": {
      category: "Legal & Governance",
      title: "Terms of Use",
      html: `
        <p>Access to the <strong>SmartDoc Assessment Kiosk System</strong> is restricted to authorized university faculty and academic personnel for official instructional assessment and grading workflows.</p>
        <ul>
          <li>Faculty users are responsible for safeguarding their portal credentials and 6-digit physical kiosk PIN.</li>
          <li>Exported class ledgers remain official academic records subject to institutional grading policies and registrar submission guidelines.</li>
          <li>Unauthorized attempts to bypass authentication, inspect other instructors' sections or tamper with audit logs are prohibited.</li>
        </ul>
      `
    },
    "privacy": {
      category: "Legal & Governance",
      title: "Privacy Notice",
      html: `
        <p>SmartDoc processes student names, student numbers and assessment scores solely to automate faculty grading and class-record preparation under <strong>RA 10173</strong>:</p>
        <ul>
          <li><strong>Data minimization:</strong> only roster fields needed for identity matching and score recording are ingested.</li>
          <li><strong>Local identifiers:</strong> raw names and numbers stay in the local database; cloud validation uses pseudonymous tokens.</li>
          <li><strong>Retention:</strong> raw scan-image retention is configurable in Logs &amp; audit; broader retention and at-rest protection remain institutional decisions.</li>
        </ul>
      `
    },
    "cookies": {
      category: "Legal & Governance",
      title: "Essential Cookies & Local Storage",
      html: `
        <p>The SmartDoc portal uses only necessary browser storage; no third-party advertising or cross-site tracking cookies are used:</p>
        <ul>
          <li><strong>Authentication session token:</strong> a signed HttpOnly cookie maintains your faculty session across portal pages.</li>
          <li><strong>Interface preference (<code>localStorage</code>):</strong> remembers your chosen Light or Dark appearance theme locally.</li>
        </ul>
      `
    },
    "cookie-policy": {
      category: "Legal & Governance",
      title: "Cookie & Session Storage Policy",
      html: `
        <p>All portal cookies and browser storage entries are classified as <strong>Strictly Necessary</strong>:</p>
        <ul>
          <li>Signing out clears the session cookie. Portal tokens also expire after a configured lifetime (8 hours by default via <code>PORTAL_SESSION_HOURS</code>, or 30 days with <em>Remember me</em>) to protect shared faculty workstations.</li>
          <li>Clearing browser site data signs you out and resets the theme preference to the default Light mode.</li>
        </ul>
      `
    }
  });

  const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])';
  let opener = null;

  function ensureModalElement() {
    let backdrop = document.getElementById("footer-info-backdrop");
    if (backdrop) return backdrop;

    backdrop = document.createElement("div");
    backdrop.id = "footer-info-backdrop";
    backdrop.className = "footer-modal-backdrop";
    backdrop.setAttribute("hidden", "");
    backdrop.innerHTML = `
      <div class="footer-modal" role="dialog" aria-modal="true" aria-labelledby="footer-modal-title" aria-describedby="footer-modal-body">
        <div class="footer-modal-header">
          <div>
            <span class="footer-modal-eyebrow" id="footer-modal-eyebrow">SmartDoc System</span>
            <h2 class="footer-modal-title" id="footer-modal-title">Title</h2>
          </div>
          <button type="button" class="footer-modal-close" id="footer-modal-close" aria-label="Close dialog">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>
        <div class="footer-modal-body" id="footer-modal-body"></div>
        <div class="footer-modal-footer">
          <button type="button" class="btn-secondary-sm" id="footer-modal-dismiss">Close</button>
          <a href="#" class="btn btn-primary btn-sm footer-modal-cta" id="footer-modal-cta" hidden>Action</a>
        </div>
      </div>
    `;
    document.body.appendChild(backdrop);

    const closeModal = () => {
      backdrop.setAttribute("hidden", "");
      // Remove aria-hidden before restoring focus to the footer link behind it.
      document.querySelector(".portal-shell")?.removeAttribute("aria-hidden");
      const target = opener && opener.isConnected ? opener : null;
      opener = null;
      if (target) target.focus();
    };

    backdrop.querySelector("#footer-modal-close").addEventListener("click", closeModal);
    backdrop.querySelector("#footer-modal-dismiss").addEventListener("click", closeModal);
    backdrop.addEventListener("click", (e) => { if (e.target === backdrop) closeModal(); });
    document.addEventListener("keydown", (e) => {
      if (backdrop.hasAttribute("hidden")) return;
      if (e.key === "Escape") { e.preventDefault(); closeModal(); return; }
      if (e.key !== "Tab") return;
      const focusables = [...backdrop.querySelectorAll(FOCUSABLE)].filter((el) => !el.hidden && !el.closest("[hidden]"));
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && (document.activeElement === first || !backdrop.contains(document.activeElement))) {
        e.preventDefault(); last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !backdrop.contains(document.activeElement))) {
        e.preventDefault(); first.focus();
      }
    });

    return backdrop;
  }

  function openTopicModal(topicKey) {
    const data = FOOTER_TOPICS[topicKey];
    if (!data) return false;

    opener = document.activeElement;
    const backdrop = ensureModalElement();
    backdrop.querySelector("#footer-modal-eyebrow").textContent = data.category;
    backdrop.querySelector("#footer-modal-title").textContent = data.title;
    backdrop.querySelector("#footer-modal-body").innerHTML = data.html;

    const cta = backdrop.querySelector("#footer-modal-cta");
    if (data.ctaLabel && data.ctaHref) {
      cta.textContent = data.ctaLabel;
      cta.setAttribute("href", data.ctaHref);
      cta.hidden = false;
    } else {
      cta.hidden = true;
    }

    backdrop.removeAttribute("hidden");
    document.querySelector(".portal-shell")?.setAttribute("aria-hidden", "true");
    backdrop.querySelector("#footer-modal-close").focus();
    return true;
  }

  function bindFooterLinks() {
    document.querySelectorAll("[data-footer-topic]").forEach((link) => {
      link.addEventListener("click", (e) => {
        const topic = link.getAttribute("data-footer-topic");
        if (!Object.prototype.hasOwnProperty.call(FOOTER_TOPICS, topic)) return;
        e.preventDefault();
        openTopicModal(topic);
      });
    });
  }

  // The script tag is at the end of <body>, so the footer links already exist.
  // Bind immediately: hosts that inject this script after parsing may have
  // already dispatched DOMContentLoaded, which would leave a listener inert.
  bindFooterLinks();
})();
