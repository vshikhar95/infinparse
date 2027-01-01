// ==UserScript==
// @name         Blinkit order export (purchase-history-parsers)
// @namespace    infinparse
// @version      0.2.0
// @description  Downloads blinkit-orders.PERSONAL.json for purchase_history_parsers.blinkit. Runs in your own logged-in session.
// @match        https://blinkit.com/account/orders*
// @grant        none
// ==/UserScript==
// Use: install in Tampermonkey/Violentmonkey and click the "Export orders" button on your Orders page,
// or paste this whole file into the browser console on blinkit.com/account/orders while logged in.
// Blinkit has no public API: this calls the same server-driven-UI endpoints the page itself uses
// (/v1/layout/order_history for the list, /v1/layout/order_details_v2 per order), with the same auth headers
// the page builds from your own localStorage/sessionStorage. Nothing is hard-coded or saved beyond the orders.
// Only allowlisted display slots leave the page. Unknown widgets become markers.

const DELAY_MS = 1500;  // polite: one call at a time, 429s are real after ~25 quick calls


function headers() {
  const loc = JSON.parse(localStorage.location ?? "{}").coords ?? {};
  const h = {
    "Content-Type": "application/json",
    auth_key: localStorage.authKey,
    access_token: JSON.parse(localStorage.auth ?? "{}").accessToken,
    device_id: localStorage.deviceId,
    session_uuid: sessionStorage.sessionId,
    app_client: "consumer_web",
    // the page sends its build versions; these literals are accepted by the API as of 2026-10
    app_version: "52434332",
    web_app_version: String(1_008_010_016),
    rn_bundle_version: String(1_009_003_012),
  };
  if (loc.lat != null) { h.lat = String(loc.lat); h.lon = String(loc.lon); }
  return h;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function post(url, body, log = () => {}) {
  const target = new URL(url, "https://blinkit.com");
  if (target.origin !== "https://blinkit.com" || !target.pathname.startsWith("/v1/layout/")) throw new Error("Unexpected endpoint");
  for (let attempt = 0, wait = 10000; ; attempt++) {
    const r = await fetch(target, { redirect: "error", method: "POST", credentials: "include", headers: headers(), body: JSON.stringify(body ?? {}) });
    if (r.status === 429 && attempt < 8) { log(`429, backing off ${wait / 1000}s`); await sleep(wait); wait = Math.min(wait * 2, 120000); continue; }
    if (!r.ok) throw new Error(`${url.split("?")[0]} -> HTTP ${r.status}`);
    return r.json();
  }
}

function listOrder(snippet) {  // one order_history_container_vr from the list response
  const head = snippet.data?.items?.[0];
  const ca = head?.tracking?.common_attributes ?? {};
  const subtitle = head?.data?.subtitle?.text;
  if (typeof ca.order_id !== "string" || !/^[A-Za-z0-9_-]+$/.test(ca.order_id)
      || (ca.order_status != null && typeof ca.order_status !== "string")
      || (subtitle != null && typeof subtitle !== "string")) throw new Error("Unexpected order header");
  return {
    id: ca.order_id,
    cart_id: /cart_id=(\d+)/.exec(ca.deeplink ?? "")?.[1] ?? null,
    status: ca.order_status ?? null,
    subtitle: subtitle ?? null,  // "₹<total> • <date>"
  };
}

// Project only purchase-related display slots. No generic tree walk or raw response dump.
function captureWidget(widget) {
  const data = widget.data ?? {};
  const title = data.title?.text ?? "";
  const type = widget.widget_type;
  let fields;
  if (typeof title !== "string") return { type: "unrecognised" };
  if (type === "image_text_snippet_type_30") fields = ["title", "subtitle1", "subtitle3"];
  else if (type === "cart_bill_item") fields = ["left_header", "right_header"];
  else if (type === "text" && /^Order placed\b/i.test(title)) fields = ["title", "subtitle2"];
  else if (type === "text" && /^Paid via\s+/i.test(title)) {
    // Only retain a known method, never a card, phone, email or UPI handle.
    const safe = /^Paid via\s+(Credit Card|Debit Card|Card|Cash on delivery|Cash|UPI|Wallet|Net Banking)\b/i.exec(title);
    if (safe) return { type, fields: { title: safe[0] }, extra: extraFields(data, ["title"]) };
  } else if (type === "text" && /^(Deliver to|Delivery address|Phone number)$/i.test(title)) {
    return { type: "excluded" };
  }
  if (!fields) return { type: "unrecognised" };
  const slots = {};
  for (const key of fields) {
    const value = data[key]?.text;
    if (typeof value === "string") slots[key] = value;
  }
  return { type, fields: slots, extra: extraFields(data, fields) };
}

function extraFields(data, keys) {
  return Object.keys(data).filter(k => !keys.includes(k) || typeof data[k]?.text !== "string").length;
}

function captureOrder(list, detail) {
  if (!Array.isArray(detail?.response?.snippets)) throw new Error("Incomplete order detail");
  return { header: listOrder(list), widgets: detail.response.snippets.map(captureWidget),
    extra: Math.max(0, (list.data?.items?.length ?? 0) - 1) };
}

function envelope(orders, unknownList) {
  return { format: "infinparse.blinkit", version: 2, unknownList, orders };
}

async function exportOrders(progress = {}) {
  const log = (m) => { progress.msg = m; console.log(`[blinkit] ${m}`); };
  Object.assign(progress, { phase: "list", orders: 0, detailed: 0, done: false });
  const snippets = [];
  let unknownList = 0;
  const seen = new Set();
  const pages = new Set();
  let page = await post("/v1/layout/order_history", {}, log);
  for (;;) {
    if (!Array.isArray(page.response?.snippets)) throw new Error("Unrecognised order list");
    for (const s of page.response.snippets) {
      if (s.widget_type !== "order_history_container_vr") { unknownList++; continue; }
      const { id, cart_id } = listOrder(s);
      if (!id || !cart_id || seen.has(id)) throw new Error("Incomplete or repeated order list");
      seen.add(id);
      snippets.push(s);
    }
    progress.orders = snippets.length;
    const next = page.response?.pagination?.next_url;
    if (!next) break;
    const cursor = JSON.stringify([next, page.postback_params]);
    if (pages.has(cursor)) throw new Error("Repeated page");
    pages.add(cursor);
    log(`list: ${snippets.length} orders`);
    await sleep(DELAY_MS);
    page = await post(next, page.postback_params, log);
  }
  if (!snippets.length) throw new Error("No recognised orders");
  progress.phase = "detail";
  const out = [];
  for (const s of snippets) {
    const o = listOrder(s);
    const url = `/v1/layout/order_details_v2?cart_id=${o.cart_id}&order_id=${encodeURIComponent(o.id)}`;
    await sleep(DELAY_MS);
    out.push(captureOrder(s, await post(url, {}, log)));
    progress.detailed = out.length;
    if (out.length % 10 === 0) log(`detail: ${out.length}/${snippets.length}`);
  }
  progress.phase = "download";
  if (typeof document !== "undefined") download("blinkit-orders.PERSONAL.json", JSON.stringify(envelope(out, unknownList), null, 1));  // personal data: keep it private
  progress.done = true;
  log(`done: ${out.length} orders`);
  return out.length;
}

function download(name, text) {
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob([text], { type: "application/json" })), download: name,
  });
  a.click();
  URL.revokeObjectURL(a.href);
}

if (typeof module !== "undefined") {
  module.exports = { captureOrder, envelope, exportOrders };  // tests
} else if (typeof GM_info !== "undefined") {
  const b = Object.assign(document.createElement("button"), { textContent: "Export orders" });
  b.style.cssText = "position:fixed;bottom:16px;right:16px;z-index:99999;padding:8px 12px";
  b.onclick = async () => { b.disabled = true; const p = {}; const t = setInterval(() => { b.textContent = `${p.phase}: ${p.detailed ?? 0}/${p.orders ?? 0}`; }, 1000); try { b.textContent = `Exported ${await exportOrders(p)} orders`; }
    catch { b.textContent = "Export failed · retry"; b.disabled = false; }
    finally { clearInterval(t); } };
  document.body.append(b);
} else {
  exportOrders().then((n) => console.log(`blinkit-orders.PERSONAL.json: ${n} orders`));
}
