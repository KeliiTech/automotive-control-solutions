"use strict";
const $ = (id) => document.getElementById(id);
const state = { loaded: false, defOffset: 0, defQuery: "", selectedAddress: null };

async function api(path, opts) {
  const r = await fetch(path, opts);
  return r.json();
}
function post(path, obj) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" },
                     body: JSON.stringify(obj || {}) });
}
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ---------------- tabs ---------------- */
document.querySelectorAll(".tab").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
    document.querySelectorAll(".panel").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    $("tab-" + b.dataset.tab).classList.add("active");
    if (b.dataset.tab === "defs") loadDefs(true);
    if (b.dataset.tab === "tune") refreshTuneState();
    if (b.dataset.tab === "connect") loadTransports();
  });
});
function goTab(name) {
  document.querySelector(`.tab[data-tab="${name}"]`).click();
}

/* ---------------- open / identify ---------------- */
async function refreshBanner() {
  const s = await api("/api/state");
  state.loaded = !!s.loaded;
  const b = $("file-banner");
  if (s.loaded) {
    b.classList.remove("hidden");
    b.classList.toggle("working", !!s.has_working_copy);
    b.textContent = "Open now: " + s.file_name +
      (s.has_working_copy ? " — you are working on a COPY. The original is untouched."
                          : " — original file, read-only.");
  } else {
    b.classList.add("hidden");
  }
  $("tune-nofile").classList.toggle("hidden", state.loaded);
  $("tune-main").classList.toggle("hidden", !state.loaded);
}

async function showSamples() {
  const r = await api("/api/samples");
  const box = $("samples");
  if (r.samples && r.samples.length) {
    box.innerHTML = "<p class='small'>Files already on this computer:</p>" +
      r.samples.map((s) =>
        `<button class="big" data-sample="${esc(s.path)}">Open ${esc(s.name)}</button>`).join("");
    box.querySelectorAll("[data-sample]").forEach((btn) =>
      btn.addEventListener("click", () => openPath(btn.dataset.sample)));
  }
}

async function openPath(p) {
  const r = await post("/api/open", { path: p });
  $("path-msg").textContent = r.plain || "";
  if (r.ok) { await afterOpen(); }
}
async function afterOpen() {
  await refreshBanner();
  const r = await post("/api/identify");
  renderIdentify(r);
}

$("path-btn").addEventListener("click", () => openPath($("path-input").value.trim()));
$("upload-btn").addEventListener("click", async () => {
  const f = $("upload-input").files[0];
  if (!f) { $("upload-msg").textContent = "Choose a file first."; return; }
  const fd = new FormData();
  fd.append("file", f);
  $("upload-msg").textContent = "Sending…";
  const r = await api("/api/upload", { method: "POST", body: fd });
  $("upload-msg").textContent = r.plain || "";
  if (r.ok) { await afterOpen(); }
});

function segmentTable(segments) {
  if (!segments) return "";
  const rows = segments.map((s) =>
    `<tr><td>${esc(s.name)}</td>
         <td><span class="pill ${s.sum_ok ? "pass" : "fail"}">${s.sum_ok ? "PASS" : "FAIL"}</span></td>
         <td><span class="pill ${s.cvn_ok ? "pass" : "fail"}">${s.cvn_ok ? "PASS" : "FAIL"}</span></td></tr>`).join("");
  return `<table class="segments"><tr><th>Part of the file</th><th>Safety sum</th><th>Safety code</th></tr>${rows}</table>`;
}

function renderIdentify(r) {
  const card = $("identify-card");
  if (!r.ok) { card.classList.add("hidden"); return; }
  card.classList.remove("hidden");
  const i = r.identity;
  $("identity-body").innerHTML =
    `<p style="font-size:20px"><strong>${esc(i.family)}</strong>
       <span class="pill ${i.confidence === "CONFIRMED" ? "pass" : "fail"}">${esc(i.confidence)}</span></p>
     <p><strong>Vehicle:</strong> ${esc(i.vehicle)}<br>
        <strong>Made by:</strong> ${esc(i.maker)}<br>
        <strong>Brain chip:</strong> ${esc(i.chip)}<br>
        <strong>Support in this app:</strong> ${esc(r.controller.support)}</p>
     <p class="small">Program IDs found: ${i.os_ids.map(esc).join(", ") || "none"}<br>
        Part numbers found: ${i.part_numbers.map(esc).join(", ") || "none"}</p>`;
  $("checksum-body").innerHTML =
    `<p class="${r.checksum.status === "VERIFIED" ? "ok" : "bad"}" style="font-size:19px">` +
    `${r.checksum.status === "VERIFIED" ? "✓" : "✗"} ${esc(r.checksum.plain)}</p>`;
  $("segment-body").innerHTML = segmentTable(r.segments);
}

/* ---------------- definitions ---------------- */
async function loadDefs(reset) {
  if (reset) { state.defOffset = 0; $("def-list").innerHTML = ""; }
  const q = encodeURIComponent(state.defQuery);
  const r = await api(`/api/definitions?q=${q}&offset=${state.defOffset}&limit=100`);
  $("pack-label").textContent = r.pack.label +
    `  (${r.pack.settings_total} named settings, ${r.pack.areas_total} areas, ${r.total} match the search)`;
  const list = $("def-list");
  r.entries.forEach((e) => {
    const b = document.createElement("button");
    b.className = "def-item";
    if (e.type === "setting") {
      b.innerHTML = `<span class="addr">${esc(e.address_hex)}</span> · ${esc(e.name)}
                     <span class="kind">setting · size ${esc(e.size)}</span>`;
      b.addEventListener("click", () => showEntry(e.address, e.name));
    } else {
      b.innerHTML = `<span class="addr">${esc(e.start_hex)} – ${esc(e.end_hex)}</span> · ${esc(e.name)}
                     <span class="kind">area · ${e.count} settings inside</span>`;
      b.addEventListener("click", () => showEntry(e.start, e.name));
    }
    list.appendChild(b);
  });
  state.defOffset += r.entries.length;
  $("def-more").classList.toggle("hidden", state.defOffset >= r.total);
}
let defTimer = null;
$("def-search").addEventListener("input", () => {
  clearTimeout(defTimer);
  defTimer = setTimeout(() => { state.defQuery = $("def-search").value.trim(); loadDefs(true); }, 300);
});
$("def-more").addEventListener("click", () => loadDefs(false));

async function showEntry(address, name) {
  const r = await api(`/api/entry?address=${address}`);
  const d = $("def-detail");
  d.classList.remove("hidden");
  let vals = "";
  if (r.loaded && r.values_current) {
    vals = "<p><strong>Values in the file right now</strong> (tap one to change it in tab 3):</p>" +
      `<div class="values">` + r.values_current.map((v, idx) => {
        const changed = r.values_original && r.values_original[idx] !== v;
        return `<button class="value ${changed ? "changed" : ""}" data-idx="${idx}">
                  <span class="idx">#${idx + 1}</span>${v}</button>`;
      }).join("") + "</div>";
  } else {
    vals = "<p class='small'>Open a controller file (tab 1) to see the values stored at this setting.</p>";
  }
  d.innerHTML = `<h3>${esc(r.entry.name)}</h3>
    <p>Position in the file: <strong>${esc(r.entry.address_hex)}</strong>
       ${r.entry.size ? " · Size: " + esc(r.entry.size) : ""}</p>
    ${vals}
    <button class="big primary" id="def-use">Change this in the safe sandbox →</button>`;
  d.querySelectorAll(".value").forEach((el) =>
    el.addEventListener("click", () => useInTune(address, parseInt(el.dataset.idx, 10), name)));
  $("def-use").addEventListener("click", () => useInTune(address, 0, name));
  d.scrollIntoView({ behavior: "smooth" });
}

function useInTune(address, index, name) {
  state.selectedAddress = address;
  $("tune-address").value = "0x" + address.toString(16).toUpperCase();
  $("tune-index").value = index;
  $("tune-setting-name").textContent = (name || "Setting") +
    " at 0x" + address.toString(16).toUpperCase();
  goTab("tune");
  loadTuneValues();
}

/* ---------------- tune ---------------- */
async function loadTuneValues() {
  const a = parseInt($("tune-address").value.trim(), 0);
  if (isNaN(a)) { $("tune-values").innerHTML = "<p class='bad'>Type a position first, like 0x40E68.</p>"; return; }
  state.selectedAddress = a;
  const r = await api(`/api/entry?address=${a}`);
  if (!r.loaded) { $("tune-values").innerHTML = "<p>Open a controller file first.</p>"; return; }
  $("tune-setting-name").textContent = r.entry.name + " at " + r.entry.address_hex;
  $("tune-values").innerHTML =
    `<div class="values">` + r.values_current.map((v, idx) => {
      const changed = r.values_original && r.values_original[idx] !== v;
      return `<button class="value ${changed ? "changed" : ""}" data-idx="${idx}">
                <span class="idx">#${idx + 1}</span>${v}</button>`;
    }).join("") + "</div>" +
    (r.using_working_copy ? "<p class='small'>Showing your working copy (changed values are outlined).</p>"
                          : "<p class='small'>Showing the original file — no changes yet.</p>");
  $("tune-values").querySelectorAll(".value").forEach((el) =>
    el.addEventListener("click", () => {
      $("tune-index").value = el.dataset.idx;
      $("tune-value").value = el.textContent.replace(/^#\d+/, "").trim();
      $("tune-values").querySelectorAll(".value").forEach((x) => x.classList.remove("selected"));
      el.classList.add("selected");
    }));
}
$("tune-load").addEventListener("click", loadTuneValues);

$("tune-apply").addEventListener("click", async () => {
  const box = $("tune-result");
  box.innerHTML = "<div class='result'>Working…</div>";
  const r = await post("/api/tune/apply", {
    address: $("tune-address").value.trim(),
    index: parseInt($("tune-index").value, 10) || 0,
    value: $("tune-value").value.trim(),
    fix_safety: $("tune-fix").checked,
  });
  if (!r.ok) { box.innerHTML = `<div class="result refused">${esc(r.plain || "Something went wrong.")}</div>`; return; }
  const cls = r.refused ? "refused" : "good";
  let html = `<div class="result ${cls}"><strong>${r.refused ? "✗ REFUSED" : "✓ SAVED"}</strong>\n${esc(r.plain)}\n` +
    `Value #${r.index + 1} at ${esc(r.address_hex)}: ${r.old_value} → ${r.new_value}` +
    (r.fixed_areas && r.fixed_areas.length ? `\nSafety numbers re-done for: ${r.fixed_areas.map(esc).join(", ")}` : "") +
    `</div>`;
  if (r.after && r.after.segments) {
    html += "<h4>Safety numbers after the change</h4>" + segmentTable(r.after.segments);
  }
  box.innerHTML = html;
  await refreshBanner();
  await refreshTuneState();
  loadTuneValues();
});

async function refreshTuneState() {
  const r = await api("/api/tune/state");
  const el = $("tune-state");
  if (!r.loaded) { el.textContent = ""; return; }
  if (!r.has_working_copy) {
    el.innerHTML = "<p>No working copy yet — you are looking at the original file.</p>";
  } else {
    el.innerHTML = `<p class="${r.checksum.status === "VERIFIED" ? "ok" : "bad"}">` +
      `Working copy exists · ${r.changed_positions} changed position(s) · ${esc(r.checksum.plain)}</p>`;
  }
}
$("tune-reset").addEventListener("click", async () => {
  const r = await post("/api/tune/reset");
  $("tune-result").innerHTML = `<div class="result">${esc(r.plain)}</div>`;
  await refreshBanner();
  await refreshTuneState();
  loadTuneValues();
});

/* ---------------- transport ---------------- */
async function loadTransports() {
  const r = await api("/api/transport/status");
  $("transport-list").innerHTML = r.transports.map((t) =>
    `<div class="transport-row"><div><strong>${esc(t.name)}</strong>
       <div class="small">${esc(t.note)}</div></div>
     <span class="badge ${t.state === "ready" ? "" : "lock"}">${t.state === "ready" ? "READY" : "LOCKED"}</span></div>`).join("");
}
$("sim-btn").addEventListener("click", async () => {
  const r = await post("/api/transport/sim-demo");
  const box = $("sim-result");
  if (!r.ok) { box.innerHTML = `<div class="result refused">${esc(r.plain)}</div>`; return; }
  box.innerHTML = `<div class="result good"><strong>SIMULATOR</strong>\n${esc(r.plain)}\n` +
    `The practice controller answered: ${esc(r.controller_said)}\n` +
    `Read-back matched your file: ${r.readback_matches ? "YES" : "NO"}\n` +
    `Steps: ${(r.steps || []).map(esc).join(" · ")}</div>`;
});
$("elm-mode").addEventListener("change", () => {
  const wifi = $("elm-mode").value === "wifi";
  $("elm-wifi").classList.toggle("hidden", !wifi);
  $("elm-serial").classList.toggle("hidden", wifi);
});
$("elm-btn").addEventListener("click", async () => {
  const box = $("elm-result");
  box.innerHTML = "<div class='result'>Asking the plug… this can take a few seconds.</div>";
  const pids = Array.from(document.querySelectorAll(".elm-pid:checked")).map((x) => x.value);
  const r = await post("/api/transport/elm-probe", {
    mode: $("elm-mode").value,
    host: $("elm-host").value, port: $("elm-port").value,
    device: $("elm-device").value, baud: $("elm-baud").value,
    checks: { power_safe: $("elm-chk-power").checked,
              my_vehicle_or_spare: $("elm-chk-mine").checked,
              present: $("elm-chk-present").checked },
    pids,
  });
  if (r.locked) {
    box.innerHTML = `<div class="result refused"><strong>LOCKED</strong>\n${esc(r.plain)}\nStill needed: ${(r.missing || []).map(esc).join("; ")}</div>`;
    return;
  }
  if (!r.connected) {
    box.innerHTML = `<div class="result refused">${esc(r.plain)}</div>`;
    return;
  }
  box.innerHTML = `<div class="result good"><strong>READ-ONLY PROBE DONE</strong>\n${esc(r.plain)}</div>` +
    (r.lines || []).map((l) =>
      `<div class="result"><strong>${esc(l.label)}:</strong> ${esc(l.plain)}</div>`).join("");
});

/* ---------------- start ---------------- */
refreshBanner();
showSamples();
