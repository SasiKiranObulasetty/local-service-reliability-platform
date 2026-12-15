/* ReliableServe Frontend Application */
const state = {
  token: localStorage.getItem("rs_token") || null,
  user: null,
  zones: [],
  providers: [],
  selectedCategory: "",
  lastEstimate: null,
};

const DEMO_PASSWORD = "DemoUser123!";

// --- Utilities ---
function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!resp.ok) {
    const detail = data?.detail || `Request failed (${resp.status})`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function openModal(title, html) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = html;
  document.getElementById("modalBackdrop").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modalBackdrop").classList.add("hidden");
  document.getElementById("modalBody").innerHTML = "";
}

function statusPill(status) {
  const map = {
    verified: "pill-verified",
    completed: "pill-verified",
    resolved_provider: "pill-verified",
    accepted: "pill-info",
    under_review: "pill-info",
    requested: "pill-pending",
    pending: "pill-pending",
    open: "pill-pending",
    resolved_customer: "pill-danger",
    rejected: "pill-danger",
    cancelled: "pill-neutral",
    dismissed: "pill-neutral",
  };
  return `<span class="pill ${map[status] || "pill-neutral"}">${esc(status.replace(/_/g, " "))}</span>`;
}

// --- Navigation & Auth ---
function switchTab(tabName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  if (tabName === "tracker") loadTracker();
  if (tabName === "admin") loadAdminPanel();
}

function renderAuthBar() {
  const bar = document.getElementById("authBar");
  if (state.user) {
    bar.innerHTML = `
      <span class="pill pill-info">${esc(state.user.role)}</span>
      <span style="font-size:0.86rem;font-weight:600;">${esc(state.user.full_name)}</span>
      <button class="btn btn-xs btn-outline" id="logoutBtn">Sign Out</button>
    `;
    document.getElementById("logoutBtn").addEventListener("click", () => {
      state.token = null;
      state.user = null;
      localStorage.removeItem("rs_token");
      renderAuthBar();
      loadTracker();
      loadAdminPanel();
      showToast("Signed out.");
    });
  } else {
    bar.innerHTML = `
      <div class="demo-quick">
        <span class="muted-label">Demo:</span>
        <button class="btn btn-xs btn-outline" data-demo-email="customer@reliableserve.local">Customer</button>
        <button class="btn btn-xs btn-outline" data-demo-email="provider@reliableserve.local">Provider</button>
        <button class="btn btn-xs btn-outline" data-demo-email="admin@reliableserve.local">Admin</button>
      </div>
      <button class="btn btn-sm btn-primary" id="openAuthModalBtn">Sign In / Register</button>
    `;
    document.getElementById("openAuthModalBtn").addEventListener("click", showAuthModal);
    bindDemoButtons(bar);
  }
}

async function loginWithCredentials(email, password) {
  const res = await api("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  state.token = res.access_token;
  state.user = res.user;
  localStorage.setItem("rs_token", res.access_token);
  renderAuthBar();
  showToast(`Signed in as ${res.user.full_name} (${res.user.role})`, "success");
  loadTracker();
  loadAdminPanel();
}

function bindDemoButtons(root = document) {
  root.querySelectorAll("[data-demo-email]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await loginWithCredentials(btn.dataset.demoEmail, DEMO_PASSWORD);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function showAuthModal() {
  const zoneOpts = state.zones
    .map((z) => `<option value="${esc(z.zone)}">${esc(z.city)} — ${esc(z.zone)}</option>`)
    .join("");
  openModal(
    "Sign In or Create Account",
    `
      <div class="stack-form">
        <form id="loginForm" class="stack-form">
          <h4 style="margin:0;">Sign In</h4>
          <label class="field"><span>Email</span><input type="email" id="loginEmail" required /></label>
          <label class="field"><span>Password</span><input type="password" id="loginPass" required /></label>
          <button type="submit" class="btn btn-primary">Sign In</button>
        </form>
        <hr style="border:none;border-top:1px solid #e2e8f0;width:100%;" />
        <form id="registerForm" class="stack-form">
          <h4 style="margin:0;">Register New Account</h4>
          <div class="row-2">
            <label class="field"><span>Full Name</span><input type="text" id="regName" required /></label>
            <label class="field"><span>Role</span>
              <select id="regRole">
                <option value="customer">Customer</option>
                <option value="provider">Service Provider</option>
              </select>
            </label>
          </div>
          <div class="row-2">
            <label class="field"><span>Email</span><input type="email" id="regEmail" required /></label>
            <label class="field"><span>Password (6+ chars)</span><input type="password" id="regPass" minlength="6" required /></label>
          </div>
          <label class="field"><span>Home / Service Zone</span><select id="regZone">${zoneOpts}</select></label>
          <button type="submit" class="btn btn-outline">Create Account</button>
        </form>
      </div>
    `
  );

  document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await loginWithCredentials(
        document.getElementById("loginEmail").value,
        document.getElementById("loginPass").value
      );
      closeModal();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("registerForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("regName").value,
          email: document.getElementById("regEmail").value,
          password: document.getElementById("regPass").value,
          role: document.getElementById("regRole").value,
          zone: document.getElementById("regZone").value,
        }),
      });
      state.token = res.access_token;
      state.user = res.user;
      localStorage.setItem("rs_token", res.access_token);
      renderAuthBar();
      closeModal();
      showToast(`Welcome, ${res.user.full_name}!`, "success");
      loadTracker();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

// --- Zones & Discovery ---
async function loadZones() {
  state.zones = await api("/api/zones");
  const filterZone = document.getElementById("filterZone");
  const estZone = document.getElementById("estZone");
  const profZone = document.getElementById("profZone");

  const zoneOptions = state.zones
    .map((z) => `<option value="${esc(z.zone)}">${esc(z.zone)} (${esc(z.city)})</option>`)
    .join("");
  filterZone.innerHTML = `<option value="">Any Zone (No Distance Sort)</option>${zoneOptions}`;
  filterZone.value = "South Congress";
  estZone.innerHTML = zoneOptions;
  estZone.value = "South Congress";
  profZone.innerHTML = zoneOptions;
}

async function searchProviders() {
  const params = new URLSearchParams();
  if (state.selectedCategory) params.set("category", state.selectedCategory);
  const query = document.getElementById("filterQuery").value.trim();
  const zone = document.getElementById("filterZone").value;
  const sortBy = document.getElementById("filterSort").value;
  const maxCallout = document.getElementById("filterMaxCallout").value;
  const verifiedOnly = document.getElementById("filterVerifiedOnly").checked;

  if (query) params.set("query", query);
  if (zone) params.set("zone", zone);
  if (sortBy) params.set("sort_by", sortBy);
  if (maxCallout) params.set("max_callout", maxCallout);
  if (verifiedOnly) params.set("verified_only", "true");

  const providers = await api(`/api/providers?${params.toString()}`);
  state.providers = providers;
  renderProviders(providers);
  populateEstimatorProviders(providers);
}

function populateEstimatorProviders(providers) {
  const sel = document.getElementById("estProviderId");
  const current = sel.value;
  sel.innerHTML = `<option value="">Use Category Baseline Rates</option>` +
    providers
      .map(
        (p) =>
          `<option value="${p.id}" data-cat="${esc(p.category)}">${esc(p.business_name)} (${esc(p.category)} — $${p.base_callout_fee} callout, $${p.hourly_rate}/hr)</option>`
      )
      .join("");
  if (current) sel.value = current;
}

function renderProviders(providers) {
  const label = document.getElementById("providerCountLabel");
  const grid = document.getElementById("providerGrid");
  label.textContent = `${providers.length} service provider${providers.length === 1 ? "" : "s"} found`;

  if (!providers.length) {
    grid.innerHTML = `<div class="card empty-state">No providers matched your current filters. Try clearing Verified Only or switching zones.</div>`;
    return;
  }

  grid.innerHTML = providers
    .map((p) => {
      const badge = p.verified
        ? `<span class="pill pill-verified">✓ Verified Pro</span>`
        : statusPill(p.verification_status);
      const distText = p.distance_km !== null ? `${p.distance_km.toFixed(1)} km` : p.zone;
      const ratingDisplay = p.total_reviews > 0 ? `${p.weighted_rating.toFixed(2)} (${p.total_reviews})` : "New";
      const skillsHtml = p.skills.map((s) => `<span class="skill-tag">${esc(s)}</span>`).join("");

      return `
        <article class="provider-card">
          <div class="provider-top">
            <div>
              <h3 class="provider-title">${esc(p.business_name)}</h3>
              <div class="provider-sub">${esc(p.provider_name)} · <strong>${esc(p.category)}</strong> · ${esc(p.zone)}</div>
            </div>
            ${badge}
          </div>
          <div class="metrics-row">
            <div class="metric-box">
              <div class="metric-val">${p.reliability_score.toFixed(1)}/100</div>
              <div class="metric-lbl">Reliability</div>
            </div>
            <div class="metric-box">
              <div class="metric-val">★ ${ratingDisplay}</div>
              <div class="metric-lbl">Weighted Rating</div>
            </div>
            <div class="metric-box">
              <div class="metric-val">${esc(distText)}</div>
              <div class="metric-lbl">${p.distance_km !== null ? "Distance" : "Zone"}</div>
            </div>
          </div>
          <p class="subtext" style="margin:0;">${esc(p.bio)}</p>
          <div class="skills-row">${skillsHtml}</div>
          <div class="provider-sub">
            Callout: <strong>$${p.base_callout_fee.toFixed(0)}</strong> · Rate: <strong>$${p.hourly_rate.toFixed(0)}/hr</strong> · License: <code>${esc(p.license_number)}</code>
          </div>
          <div class="card-footer-actions">
            <button class="btn btn-sm btn-primary" data-book-provider="${p.id}">Book Service</button>
            <button class="btn btn-sm btn-outline" data-estimate-provider="${p.id}">Estimate</button>
            <button class="btn btn-sm btn-outline" data-detail-provider="${p.id}">Reviews (${p.total_reviews})</button>
          </div>
        </article>
      `;
    })
    .join("");

  grid.querySelectorAll("[data-estimate-provider]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pid = btn.dataset.estimateProvider;
      const prov = state.providers.find((x) => String(x.id) === pid);
      document.getElementById("estProviderId").value = pid;
      if (prov) document.getElementById("estCategory").value = prov.category;
      const z = document.getElementById("filterZone").value;
      if (z) document.getElementById("estZone").value = z;
      switchTab("estimator");
      runEstimate();
    });
  });

  grid.querySelectorAll("[data-detail-provider]").forEach((btn) => {
    btn.addEventListener("click", () => showProviderDetail(btn.dataset.detailProvider));
  });

  grid.querySelectorAll("[data-book-provider]").forEach((btn) => {
    btn.addEventListener("click", () => showBookingModal(btn.dataset.bookProvider));
  });
}

async function showProviderDetail(providerId) {
  try {
    const zone = document.getElementById("filterZone").value;
    const qs = zone ? `?zone=${encodeURIComponent(zone)}` : "";
    const p = await api(`/api/providers/${providerId}${qs}`);
    const reviewsHtml = p.reviews.length
      ? p.reviews
          .map(
            (r) => `
          <div class="item-card">
            <div class="section-header" style="margin:0;">
              <strong>${esc(r.customer_name)} — ★ ${r.rating}/5</strong>
              <span class="pill pill-verified">Verified Booking</span>
            </div>
            <div class="provider-sub">On time: ${r.on_time ? "Yes" : "No"} · Matched quote: ${r.price_matched_quote ? "Yes" : "No"}</div>
            <p style="margin:0;font-size:0.9rem;">${esc(r.comment || "No comment left.")}</p>
          </div>
        `
          )
          .join("")
      : `<div class="empty-state">No verified booking reviews yet.</div>`;

    openModal(
      p.business_name,
      `
        <div class="stack-form">
          <div class="inline-actions">
            ${p.verified ? `<span class="pill pill-verified">✓ Verified Pro</span>` : statusPill(p.verification_status)}
            <span class="pill pill-info">Reliability ${p.reliability_score}/100</span>
            <span class="pill pill-neutral">Completed Jobs: ${p.completed_jobs}</span>
            <span class="pill pill-neutral">Upheld Disputes: ${p.disputes_upheld}</span>
          </div>
          <p style="margin:0;">${esc(p.bio)}</p>
          <div class="provider-sub">
            License: <code>${esc(p.license_number)}</code> · Notes: ${esc(p.verification_notes)}
          </div>
          <h4 style="margin:8px 0 0;">Verified Customer Reviews</h4>
          <div class="stack-list">${reviewsHtml}</div>
        </div>
      `
    );
  } catch (err) {
    showToast(err.message, "error");
  }
}

// --- Dynamic Price Estimator ---
async function runEstimate() {
  const providerVal = document.getElementById("estProviderId").value;
  const hoursVal = document.getElementById("estHours").value;
  const payload = {
    provider_id: providerVal ? Number(providerVal) : null,
    category: document.getElementById("estCategory").value,
    scope_tier: document.getElementById("estScope").value,
    urgency: document.getElementById("estUrgency").value,
    estimated_hours: hoursVal ? Number(hoursVal) : null,
    materials_estimate: Number(document.getElementById("estMaterials").value || 0),
    customer_zone: document.getElementById("estZone").value,
  };

  try {
    const est = await api("/api/estimate", { method: "POST", body: JSON.stringify(payload) });
    state.lastEstimate = est;
    const body = document.getElementById("estimateResultBody");
    body.className = "";
    body.innerHTML = `
      <div class="quote-banner">
        <div class="provider-sub">${est.provider_name ? esc(est.provider_name) : "Category Baseline (" + esc(est.category) + ")"}</div>
        <div class="quote-big">$${est.recommended_quote.toFixed(2)}</div>
        <div class="provider-sub">Protected Estimate Range: <strong>$${est.min_estimate.toFixed(2)} – $${est.max_estimate.toFixed(2)}</strong></div>
      </div>
      <ul class="breakdown-list">
        <li><span>Base Callout Fee</span><strong>$${est.base_callout_fee.toFixed(2)}</strong></li>
        <li><span>Labor (${est.estimated_hours.toFixed(1)}h @ $${est.hourly_rate.toFixed(2)}/hr)</span><strong>$${est.labor_subtotal.toFixed(2)}</strong></li>
        <li><span>Urgency Surcharge (${est.urgency_multiplier.toFixed(2)}x)</span><strong>+$${est.urgency_surcharge.toFixed(2)}</strong></li>
        <li><span>Travel Surcharge ${est.distance_km !== null ? "(" + est.distance_km.toFixed(1) + " km)" : ""}</span><strong>+$${est.travel_surcharge.toFixed(2)}</strong></li>
        <li><span>Materials Estimate</span><strong>$${est.materials_estimate.toFixed(2)}</strong></li>
      </ul>
      ${
        est.provider_id
          ? `<button class="btn btn-primary" id="bookFromEstimateBtn">Book ${esc(est.provider_name)} at $${est.recommended_quote.toFixed(2)}</button>`
          : `<div class="provider-sub">Select a specific provider on the left to lock in a booking quote.</div>`
      }
    `;

    const bookBtn = document.getElementById("bookFromEstimateBtn");
    if (bookBtn) {
      bookBtn.addEventListener("click", () => showBookingModal(String(est.provider_id), est));
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function showBookingModal(providerId, prefillEstimate = null) {
  if (!state.user) {
    showToast("Please sign in as a Customer (or click Demo Customer) to book a service.", "error");
    return;
  }
  if (!["customer", "admin"].includes(state.user.role)) {
    showToast("Switch to a Customer account to create a booking request.", "error");
    return;
  }
  const prov = state.providers.find((p) => String(p.id) === String(providerId));
  const zoneOpts = state.zones
    .map((z) => `<option value="${esc(z.zone)}">${esc(z.zone)}</option>`)
    .join("");

  openModal(
    `Book ${prov ? prov.business_name : "Provider"}`,
    `
      <form id="bookingForm" class="stack-form">
        <div class="row-2">
          <label class="field">
            <span>Scope Tier</span>
            <select id="bkScope">
              <option value="diagnostic">Diagnostic (1h)</option>
              <option value="standard" selected>Standard (2h)</option>
              <option value="complex">Complex (4h)</option>
              <option value="major">Major (7h)</option>
            </select>
          </label>
          <label class="field">
            <span>Urgency</span>
            <select id="bkUrgency">
              <option value="scheduled">Scheduled</option>
              <option value="same_day">Same-Day</option>
              <option value="emergency">Emergency</option>
            </select>
          </label>
        </div>
        <div class="row-2">
          <label class="field"><span>Service Zone</span><select id="bkZone">${zoneOpts}</select></label>
          <label class="field"><span>Materials Est. ($)</span><input type="number" id="bkMaterials" min="0" value="${prefillEstimate ? prefillEstimate.materials_estimate : 30}" /></label>
        </div>
        <label class="field">
          <span>Issue Summary</span>
          <textarea id="bkSummary" rows="3" minlength="8" required placeholder="Describe the issue clearly (e.g., tripping 20A breaker in garage)"></textarea>
        </label>
        <button type="submit" class="btn btn-primary">Submit Booking Request</button>
      </form>
    `
  );

  if (prefillEstimate) {
    document.getElementById("bkScope").value = prefillEstimate.scope_tier;
    document.getElementById("bkUrgency").value = prefillEstimate.urgency;
  }
  document.getElementById("bkZone").value = document.getElementById("filterZone").value || state.user.zone || "Downtown";

  document.getElementById("bookingForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const booking = await api("/api/bookings", {
        method: "POST",
        body: JSON.stringify({
          provider_id: Number(providerId),
          scope_tier: document.getElementById("bkScope").value,
          urgency: document.getElementById("bkUrgency").value,
          materials_estimate: Number(document.getElementById("bkMaterials").value || 0),
          address_zone: document.getElementById("bkZone").value,
          issue_summary: document.getElementById("bkSummary").value,
        }),
      });
      closeModal();
      showToast(`Booking #${booking.id} created (Quoted $${booking.quoted_price.toFixed(2)})`, "success");
      switchTab("tracker");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

// --- Bookings & Disputes Tracker ---
async function loadTracker() {
  const gate = document.getElementById("trackerAuthGate");
  const content = document.getElementById("trackerContent");
  const profSection = document.getElementById("providerProfileSection");

  if (!state.user) {
    gate.classList.remove("hidden");
    content.classList.add("hidden");
    return;
  }
  gate.classList.add("hidden");
  content.classList.remove("hidden");

  if (state.user.role === "provider") {
    profSection.classList.remove("hidden");
    const mine = state.providers.find((p) => p.user_id === state.user.id);
    if (mine) {
      document.getElementById("myProviderBadge").outerHTML = mine.verified
        ? `<span id="myProviderBadge" class="pill pill-verified">✓ Verified</span>`
        : `<span id="myProviderBadge" class="pill pill-pending">${esc(mine.verification_status)}</span>`;
      document.getElementById("profBusinessName").value = mine.business_name;
      document.getElementById("profCategory").value = mine.category;
      document.getElementById("profZone").value = mine.zone;
      document.getElementById("profLicense").value = mine.license_number;
      document.getElementById("profCallout").value = mine.base_callout_fee;
      document.getElementById("profHourly").value = mine.hourly_rate;
      document.getElementById("profYears").value = mine.years_experience;
      document.getElementById("profSkills").value = mine.skills.join(", ");
      document.getElementById("profBio").value = mine.bio;
    }
  } else {
    profSection.classList.add("hidden");
  }

  try {
    const [bookings, disputes] = await Promise.all([api("/api/bookings"), api("/api/disputes")]);
    renderBookings(bookings);
    renderDisputes(disputes);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderBookings(bookings) {
  const el = document.getElementById("bookingsList");
  if (!bookings.length) {
    el.innerHTML = `<div class="empty-state">No bookings found for your account.</div>`;
    return;
  }
  el.innerHTML = bookings
    .map((b) => {
      const actions = [];
      if ((state.user.role === "provider" || state.user.role === "admin") && b.status === "requested") {
        actions.push(`<button class="btn btn-xs btn-primary" data-bk-accept="${b.id}">Accept</button>`);
      }
      if ((state.user.role === "provider" || state.user.role === "admin") && b.status === "accepted") {
        actions.push(`<button class="btn btn-xs btn-primary" data-bk-complete="${b.id}" data-quoted="${b.quoted_price}">Complete Job</button>`);
      }
      if (["requested", "accepted"].includes(b.status)) {
        actions.push(`<button class="btn btn-xs btn-outline" data-bk-cancel="${b.id}">Cancel</button>`);
      }
      if (state.user.role === "customer" && b.status === "completed" && !b.has_review) {
        actions.push(`<button class="btn btn-xs btn-primary" data-bk-review="${b.id}">Leave Verified Review</button>`);
      }
      if (state.user.role === "customer" && ["accepted", "completed"].includes(b.status) && !b.has_dispute) {
        actions.push(`<button class="btn btn-xs btn-warn" data-bk-dispute="${b.id}">File Dispute</button>`);
      }

      return `
        <div class="item-card">
          <div class="section-header" style="margin:0;">
            <strong>#${b.id} · ${esc(b.provider_business_name)}</strong>
            ${statusPill(b.status)}
          </div>
          <div class="provider-sub">
            Customer: ${esc(b.customer_name)} · ${esc(b.scope_tier)} / ${esc(b.urgency)} · Zone: ${esc(b.address_zone)}
          </div>
          <div style="font-size:0.88rem;">${esc(b.issue_summary)}</div>
          <div class="provider-sub">
            Quoted: <strong>$${b.quoted_price.toFixed(2)}</strong>
            (Est. $${b.estimated_min_price.toFixed(0)}–$${b.estimated_max_price.toFixed(0)})
            ${b.final_price !== null ? ` · Final Billed: <strong>$${b.final_price.toFixed(2)}</strong>` : ""}
          </div>
          <div class="inline-actions">${actions.join("")}</div>
        </div>
      `;
    })
    .join("");

  el.querySelectorAll("[data-bk-accept]").forEach((btn) =>
    btn.addEventListener("click", () => updateBookingStatus(btn.dataset.bkAccept, "accepted"))
  );
  el.querySelectorAll("[data-bk-cancel]").forEach((btn) =>
    btn.addEventListener("click", () => updateBookingStatus(btn.dataset.bkCancel, "cancelled"))
  );
  el.querySelectorAll("[data-bk-complete]").forEach((btn) =>
    btn.addEventListener("click", () => showCompleteBookingModal(btn.dataset.bkComplete, btn.dataset.quoted))
  );
  el.querySelectorAll("[data-bk-review]").forEach((btn) =>
    btn.addEventListener("click", () => showReviewModal(btn.dataset.bkReview))
  );
  el.querySelectorAll("[data-bk-dispute]").forEach((btn) =>
    btn.addEventListener("click", () => showDisputeModal(btn.dataset.bkDispute))
  );
}

async function updateBookingStatus(bookingId, status, finalPrice = null) {
  try {
    await api(`/api/bookings/${bookingId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, final_price: finalPrice }),
    });
    showToast(`Booking #${bookingId} marked ${status}.`, "success");
    loadTracker();
    searchProviders();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function showCompleteBookingModal(bookingId, quoted) {
  openModal(
    `Complete Booking #${bookingId}`,
    `
      <form id="completeBkForm" class="stack-form">
        <label class="field">
          <span>Final Billed Price ($)</span>
          <input type="number" id="finalPriceInput" step="0.01" min="1" value="${esc(quoted)}" required />
        </label>
        <button type="submit" class="btn btn-primary">Confirm Completion</button>
      </form>
    `
  );
  document.getElementById("completeBkForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const val = Number(document.getElementById("finalPriceInput").value);
    closeModal();
    await updateBookingStatus(bookingId, "completed", val);
  });
}

function showReviewModal(bookingId) {
  openModal(
    `Verified Review for Booking #${bookingId}`,
    `
      <form id="reviewForm" class="stack-form">
        <label class="field">
          <span>Star Rating (1–5)</span>
          <select id="revRating">
            <option value="5">5 - Outstanding</option>
            <option value="4">4 - Good</option>
            <option value="3">3 - Acceptable</option>
            <option value="2">2 - Below Expectations</option>
            <option value="1">1 - Poor</option>
          </select>
        </label>
        <label class="field checkbox-field"><input type="checkbox" id="revOnTime" checked /><span>Provider arrived on time</span></label>
        <label class="field checkbox-field"><input type="checkbox" id="revPriceMatch" checked /><span>Final price matched transparent quote</span></label>
        <label class="field"><span>Comment</span><textarea id="revComment" rows="3" placeholder="Share workmanship and pricing feedback"></textarea></label>
        <button type="submit" class="btn btn-primary">Submit Verified Review</button>
      </form>
    `
  );
  document.getElementById("reviewForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api(`/api/bookings/${bookingId}/reviews`, {
        method: "POST",
        body: JSON.stringify({
          rating: Number(document.getElementById("revRating").value),
          on_time: document.getElementById("revOnTime").checked,
          price_matched_quote: document.getElementById("revPriceMatch").checked,
          comment: document.getElementById("revComment").value,
        }),
      });
      closeModal();
      showToast("Verified review published & provider reliability recalculated!", "success");
      loadTracker();
      searchProviders();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function showDisputeModal(bookingId) {
  openModal(
    `File Dispute for Booking #${bookingId}`,
    `
      <form id="disputeForm" class="stack-form">
        <label class="field">
          <span>Reason</span>
          <select id="dispReason">
            <option value="overcharge">Unexpected Overcharge</option>
            <option value="incomplete_work">Incomplete Work</option>
            <option value="quality_issue">Quality Issue</option>
            <option value="no_show">No Show</option>
            <option value="safety_concern">Safety Concern</option>
          </select>
        </label>
        <label class="field">
          <span>Claimed Overcharge / Refund Requested ($)</span>
          <input type="number" id="dispAmount" min="0" step="1" value="50" />
        </label>
        <label class="field">
          <span>Description</span>
          <textarea id="dispDesc" rows="3" minlength="10" required placeholder="Provide details comparing quote vs final invoice or work performed"></textarea>
        </label>
        <button type="submit" class="btn btn-warn">Submit Dispute</button>
      </form>
    `
  );
  document.getElementById("disputeForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/disputes", {
        method: "POST",
        body: JSON.stringify({
          booking_id: Number(bookingId),
          reason: document.getElementById("dispReason").value,
          claimed_overcharge: Number(document.getElementById("dispAmount").value || 0),
          description: document.getElementById("dispDesc").value,
        }),
      });
      closeModal();
      showToast("Dispute submitted for admin review.", "success");
      loadTracker();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function renderDisputes(disputes) {
  const el = document.getElementById("disputesList");
  if (!disputes.length) {
    el.innerHTML = `<div class="empty-state">No disputes recorded.</div>`;
    return;
  }
  el.innerHTML = disputes
    .map(
      (d) => `
      <div class="item-card">
        <div class="section-header" style="margin:0;">
          <strong>Dispute #${d.id} · Booking #${d.booking_id} (${esc(d.provider_business_name)})</strong>
          ${statusPill(d.status)}
        </div>
        <div class="provider-sub">
          Reason: <strong>${esc(d.reason.replace(/_/g, " "))}</strong> · Claimed: $${d.claimed_overcharge.toFixed(2)}
          · Quoted $${d.booking_quoted_price.toFixed(2)} vs Final ${d.booking_final_price !== null ? "$" + d.booking_final_price.toFixed(2) : "N/A"}
        </div>
        <div style="font-size:0.88rem;">${esc(d.description)}</div>
        ${
          d.resolution_notes
            ? `<div class="provider-sub"><strong>Resolution:</strong> ${esc(d.resolution_notes)} (Refund: $${d.refund_amount.toFixed(2)})</div>`
            : ""
        }
      </div>
    `
    )
    .join("");
}

// --- Admin Verification & Dispute Panel ---
async function loadAdminPanel() {
  const gate = document.getElementById("adminAuthGate");
  const content = document.getElementById("adminContent");
  if (!state.user || state.user.role !== "admin") {
    gate.classList.remove("hidden");
    content.classList.add("hidden");
    return;
  }
  gate.classList.add("hidden");
  content.classList.remove("hidden");

  try {
    const statusFilter = document.getElementById("adminProvFilter").value;
    const provUrl = statusFilter ? `/api/admin/providers?status_filter=${statusFilter}` : "/api/admin/providers";
    const [metrics, providers, disputes] = await Promise.all([
      api("/api/admin/metrics"),
      api(provUrl),
      api("/api/disputes"),
    ]);

    document.getElementById("adminKpiGrid").innerHTML = `
      <div class="kpi-card"><div class="kpi-num">${metrics.verified_providers}/${metrics.total_providers}</div><div class="kpi-label">Verified Providers</div></div>
      <div class="kpi-card"><div class="kpi-num">${metrics.pending_verification}</div><div class="kpi-label">Pending License Checks</div></div>
      <div class="kpi-card"><div class="kpi-num">${metrics.completed_bookings}/${metrics.total_bookings}</div><div class="kpi-label">Completed Bookings</div></div>
      <div class="kpi-card"><div class="kpi-num">${metrics.open_disputes}</div><div class="kpi-label">Open Disputes</div></div>
    `;

    const provList = document.getElementById("adminProvidersList");
    provList.innerHTML = providers.length
      ? providers
          .map(
            (p) => `
          <div class="item-card">
            <div class="section-header" style="margin:0;">
              <strong>${esc(p.business_name)} (${esc(p.category)})</strong>
              ${p.verified ? `<span class="pill pill-verified">✓ Verified</span>` : statusPill(p.verification_status)}
            </div>
            <div class="provider-sub">
              Owner: ${esc(p.provider_name)} · License: <code>${esc(p.license_number)}</code> · Exp: ${p.years_experience} yrs · Reliability: ${p.reliability_score}/100
            </div>
            <div class="provider-sub">Notes: ${esc(p.verification_notes)}</div>
            <div class="inline-actions">
              <button class="btn btn-xs btn-primary" data-verify-id="${p.id}" data-decision="verified">Approve Verified Badge</button>
              <button class="btn btn-xs btn-danger" data-verify-id="${p.id}" data-decision="rejected">Reject</button>
            </div>
          </div>
        `
          )
          .join("")
      : `<div class="empty-state">No providers in this verification status.</div>`;

    provList.querySelectorAll("[data-verify-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const decision = btn.dataset.decision;
        const notes =
          decision === "verified"
            ? "License & liability insurance verified by platform admin."
            : "License documentation could not be verified.";
        try {
          await api(`/api/admin/providers/${btn.dataset.verifyId}/verify`, {
            method: "PATCH",
            body: JSON.stringify({ decision, verification_notes: notes }),
          });
          showToast(`Provider updated to '${decision}'.`, "success");
          loadAdminPanel();
          searchProviders();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    const dispList = document.getElementById("adminDisputesList");
    dispList.innerHTML = disputes.length
      ? disputes
          .map((d) => {
            const isOpen = ["open", "under_review"].includes(d.status);
            return `
              <div class="item-card">
                <div class="section-header" style="margin:0;">
                  <strong>Dispute #${d.id} · Booking #${d.booking_id} (${esc(d.provider_business_name)})</strong>
                  ${statusPill(d.status)}
                </div>
                <div class="provider-sub">
                  Customer: ${esc(d.customer_name)} · Reason: ${esc(d.reason)} · Claimed: $${d.claimed_overcharge.toFixed(2)}
                </div>
                <div style="font-size:0.88rem;">${esc(d.description)}</div>
                ${
                  isOpen
                    ? `<button class="btn btn-xs btn-primary" data-resolve-dispute="${d.id}" data-claimed="${d.claimed_overcharge}">Resolve Dispute</button>`
                    : `<div class="provider-sub"><strong>Resolution:</strong> ${esc(d.resolution_notes)} (Refund: $${d.refund_amount.toFixed(2)})</div>`
                }
              </div>
            `;
          })
          .join("")
      : `<div class="empty-state">No disputes to review.</div>`;

    dispList.querySelectorAll("[data-resolve-dispute]").forEach((btn) => {
      btn.addEventListener("click", () =>
        showResolveDisputeModal(btn.dataset.resolveDispute, btn.dataset.claimed)
      );
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function showResolveDisputeModal(disputeId, claimed) {
  openModal(
    `Resolve Dispute #${disputeId}`,
    `
      <form id="resolveDisputeForm" class="stack-form">
        <label class="field">
          <span>Decision</span>
          <select id="resStatus">
            <option value="resolved_customer">Resolve in Customer Favor (Refund + Reliability Penalty)</option>
            <option value="resolved_provider">Resolve in Provider Favor (No Penalty)</option>
            <option value="dismissed">Dismiss Dispute</option>
          </select>
        </label>
        <label class="field">
          <span>Refund Amount ($) — Customer Favor Only</span>
          <input type="number" id="resRefund" min="0" step="1" value="${esc(claimed)}" />
        </label>
        <label class="field">
          <span>Resolution Notes</span>
          <textarea id="resNotes" rows="3" minlength="5" required placeholder="Document audit findings and decision rationale"></textarea>
        </label>
        <button type="submit" class="btn btn-primary">Finalize Resolution</button>
      </form>
    `
  );

  document.getElementById("resolveDisputeForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const status = document.getElementById("resStatus").value;
    const refund = status === "resolved_customer" ? Number(document.getElementById("resRefund").value || 0) : 0;
    try {
      await api(`/api/disputes/${disputeId}/resolve`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          refund_amount: refund,
          resolution_notes: document.getElementById("resNotes").value,
        }),
      });
      closeModal();
      showToast(`Dispute #${disputeId} finalized (${status}).`, "success");
      loadAdminPanel();
      searchProviders();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

// --- Bootstrap ---
async function init() {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("closeModalBtn").addEventListener("click", closeModal);
  document.getElementById("modalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "modalBackdrop") closeModal();
  });

  bindDemoButtons(document);
  const authBtn = document.getElementById("openAuthModalBtn");
  if (authBtn) authBtn.addEventListener("click", showAuthModal);

  document.querySelectorAll("#categoryChips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll("#categoryChips .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.selectedCategory = chip.dataset.category;
      searchProviders();
    });
  });

  document.getElementById("searchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    searchProviders();
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", () => {
    state.selectedCategory = "";
    document.querySelectorAll("#categoryChips .chip").forEach((c, idx) => c.classList.toggle("active", idx === 0));
    document.getElementById("filterQuery").value = "";
    document.getElementById("filterMaxCallout").value = "";
    document.getElementById("filterVerifiedOnly").checked = false;
    document.getElementById("filterSort").value = "distance";
    searchProviders();
  });

  document.getElementById("estimatorForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runEstimate();
  });

  document.getElementById("estProviderId").addEventListener("change", (e) => {
    const opt = e.target.selectedOptions[0];
    if (opt && opt.dataset.cat) {
      document.getElementById("estCategory").value = opt.dataset.cat;
    }
  });

  document.getElementById("refreshTrackerBtn").addEventListener("click", loadTracker);
  document.getElementById("adminProvFilter").addEventListener("change", loadAdminPanel);

  document.getElementById("providerProfileForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/providers/profile", {
        method: "POST",
        body: JSON.stringify({
          business_name: document.getElementById("profBusinessName").value,
          category: document.getElementById("profCategory").value,
          zone: document.getElementById("profZone").value,
          license_number: document.getElementById("profLicense").value,
          base_callout_fee: Number(document.getElementById("profCallout").value),
          hourly_rate: Number(document.getElementById("profHourly").value),
          years_experience: Number(document.getElementById("profYears").value || 1),
          skills: document.getElementById("profSkills").value.split(",").map((s) => s.trim()).filter(Boolean),
          bio: document.getElementById("profBio").value,
        }),
      });
      showToast("Provider profile saved!", "success");
      await searchProviders();
      loadTracker();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  if (state.token) {
    try {
      state.user = await api("/api/auth/me");
    } catch {
      state.token = null;
      localStorage.removeItem("rs_token");
    }
  }
  renderAuthBar();
  await loadZones();
  await searchProviders();
}

init();
