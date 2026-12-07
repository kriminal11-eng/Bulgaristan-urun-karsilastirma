// Bulgaristan Fiyat Karşılaştırma - arayüz
const $ = (s) => document.querySelector(s);
const state = { stores: [], data: null, mode: "live" };
const LIGHT_BADGES = new Set(["billa"]);

const fmt = (v) => (v == null ? "" : v.toFixed(2).replace(".", ",") + " €");

function el(tag, props = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v;
    else if (k === "style") e.setAttribute("style", v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const c of children) {
    if (c == null || c === false) continue;
    e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}

function storeInfo(id) {
  return state.stores.find((s) => s.id === id) || { id, name: id, color: "#666" };
}

function badge(id, name) {
  const s = storeInfo(id);
  return el("span", { class: "badge" + (LIGHT_BADGES.has(id) ? " light" : ""), style: `background:${s.color}` }, name || s.name);
}

async function loadStores() {
  state.stores = await (await fetch("/api/stores")).json();
  const box = $("#storeToggles");
  box.innerHTML = "";
  for (const s of state.stores) {
    const cb = el("input", { type: "checkbox", value: s.id });
    cb.checked = localStorage.getItem("off_" + s.id) !== "1";
    cb.addEventListener("change", () => localStorage.setItem("off_" + s.id, cb.checked ? "0" : "1"));
    box.append(el("label", {}, cb, el("span", { class: "dot", style: `display:inline-block;width:9px;height:9px;border-radius:50%;background:${s.color}` }), s.name));
  }
}

function selectedStores() {
  return [...document.querySelectorAll("#storeToggles input:checked")].map((i) => i.value);
}

// Kullanıcının seçimlerine göre etkin (en iyi) fiyat
function effPrice(r) {
  const c = [];
  if (r.price != null) c.push(r.price);
  if ($("#optCard").checked && r.card_price != null) c.push(r.card_price);
  if ($("#optMulti").checked) for (const m of r.multi_buy || []) c.push(m.unit_price);
  if (!c.length && r.card_price != null) c.push(r.card_price); // sadece kart fiyatı biliniyorsa
  return c.length ? Math.min(...c) : null;
}

async function doSearch(opts = {}) {
  const q = $("#q").value.trim();
  if (q.length < 2) return;
  const btns = ["#btnSearch", "#btnRefresh", "#btnLibrary"].map($);
  btns.forEach((b) => (b.disabled = true));
  state.mode = opts.library ? "library" : "live";
  const status = $("#statusBar");
  status.innerHTML = "";
  if (opts.library) {
    status.append(el("span", { class: "chip loading" }, "Kütüphanede aranıyor…"));
  } else {
    for (const id of selectedStores()) status.append(el("span", { class: "chip loading" }, badge(id), "aranıyor…"));
  }
  try {
    let url;
    if (opts.library) url = `/api/library?q=${encodeURIComponent(q)}`;
    else url = `/api/search?q=${encodeURIComponent(q)}&stores=${selectedStores().join(",")}${opts.refresh ? "&refresh=1" : ""}`;
    const res = await fetch(url);
    if (!res.ok) throw new Error("Sunucu hatası: " + res.status);
    state.data = await res.json();
    if (opts.library) {
      const allowed = new Set(selectedStores());
      state.data.results = state.data.results.filter((r) => allowed.has(r.store));
    }
    renderStatus();
    render();
  } catch (e) {
    status.innerHTML = "";
    status.append(el("span", { class: "chip err" }, "Hata: " + e.message));
  } finally {
    btns.forEach((b) => (b.disabled = false));
  }
}

function renderStatus() {
  const status = $("#statusBar");
  status.innerHTML = "";
  const d = state.data;
  if (state.mode === "library") {
    const st = d.stats || {};
    status.append(el("span", { class: "chip" }, `Kütüphane: ${st.products || 0} ürün kayıtlı (internete çıkılmadı)`));
    return;
  }
  for (const s of d.stores) {
    let txt;
    if (!s.ok) txt = "erişilemedi";
    else txt = `${s.count} sonuç` + (s.cached ? " · önbellekten" : ` · ${(s.ms / 1000).toFixed(1)} sn`);
    const chip = el("span", { class: "chip" + (s.ok ? "" : " err"), title: s.error || (s.fetched_at ? "Güncelleme: " + new Date(s.fetched_at * 1000).toLocaleString("tr-TR") : "") }, badge(s.id, s.name), txt);
    status.append(chip);
  }
}

function render() {
  const d = state.data;
  if (!d) return;
  const qv = d.query.volume_l;
  $("#controls").classList.remove("hidden");
  $("#help").classList.add("hidden");
  const volLbl = $("#optVolume").parentElement;
  volLbl.classList.toggle("hidden", qv == null);
  $("#volLabel").textContent = qv != null ? `${String(qv).replace(".", ",")} L` : "";

  let rows = d.results.map((r) => ({ ...r, eff: effPrice(r) }));
  if (qv != null && $("#optVolume").checked) rows = rows.filter((r) => r.volume_match !== false);
  rows = rows.filter((r) => r.eff != null);

  const sort = $("#optSort").value;
  const key = {
    eff: (r) => r.eff,
    price: (r) => (r.price ?? r.eff),
    liter: (r) => (r.volume_l ? r.eff / r.volume_l : Infinity),
  }[sort];
  rows.sort((a, b) => key(a) - key(b));

  const tbody = $("#results tbody");
  tbody.innerHTML = "";
  $("#results").classList.toggle("hidden", !rows.length);
  $("#empty").classList.toggle("hidden", !!rows.length);

  const vals = rows.map(key).filter((v) => isFinite(v));
  const min = Math.min(...vals), max = Math.max(...vals);

  rows.forEach((r, i) => {
    const k = key(r);
    let cls = "";
    if (rows.length > 1 && isFinite(k)) {
      if (k === min) cls = "cheapest";
      else if (k === max) cls = "priciest";
    }
    const warns = [];
    if (r.volume_match === null && qv != null) warns.push(el("span", { class: "warn" }, "hacim belirtilmemiş"));
    if (d.query.age != null && r.age_match == null) warns.push(el("span", { class: "warn" }, "yaş belirtilmemiş"));
    if (r.volume_match === false) warns.push(el("span", { class: "warn" }, "farklı hacim"));

    const sub = [r.promo_text, r.valid_text].filter(Boolean).join(" · ");
    const multi = (r.multi_buy || []).map((m) => el("div", { class: "multi" }, `${m.qty} adet: ${fmt(m.unit_price)}/adet`, m.label && !m.label.includes("adet") ? ` (${m.label})` : ""));
    const perL = r.volume_l ? r.eff / r.volume_l : null;

    const histBtn = el("button", { class: "hist", title: "Fiyat geçmişi", onclick: (ev) => { ev.stopPropagation(); showHistory(r); } }, "📈");
    const tr = el("tr", { class: cls, title: "Ürün sayfasını aç" },
      el("td", {}, i + 1),
      el("td", {}, badge(r.store, r.store_name)),
      el("td", {}, el("div", { class: "prod" },
        r.image ? el("img", { src: r.image, loading: "lazy", alt: "", onerror: (e) => (e.target.style.visibility = "hidden") }) : null,
        el("div", {}, el("div", { class: "name" }, r.name, ...warns), sub ? el("div", { class: "sub" }, sub) : null))),
      el("td", { class: "num" }, r.old_price ? el("span", { class: "old" }, fmt(r.old_price)) : null, r.price != null ? fmt(r.price) : "—"),
      el("td", { class: "num" }, r.card_price != null ? el("span", { class: "card", title: r.card_label }, fmt(r.card_price)) : "", r.card_price != null ? el("div", { class: "sub" }, r.card_label) : null),
      el("td", {}, ...multi),
      el("td", { class: "num eff" }, fmt(r.eff)),
      el("td", { class: "num" }, perL ? fmt(perL) : ""),
      el("td", {}, histBtn),
    );
    tr.addEventListener("click", () => window.open(r.url, "_blank", "noopener"));
    tbody.append(tr);
  });

  const sum = $("#summary");
  if (rows.length > 1) {
    const cheap = rows[0], exp = rows[rows.length - 1];
    sum.classList.remove("hidden");
    sum.innerHTML = "";
    sum.append(
      el("b", {}, "En ucuz: "), badge(cheap.store, cheap.store_name), ` ${cheap.name} — `, el("b", {}, fmt(cheap.eff)),
      el("br"),
      el("b", {}, "En pahalı: "), badge(exp.store, exp.store_name), ` ${exp.name} — ${fmt(exp.eff)}`,
      sort !== "liter" ? el("div", { class: "sub" }, `Fark: ${fmt(exp.eff - cheap.eff)}`) : null,
    );
  } else sum.classList.add("hidden");
}

async function showHistory(r) {
  const p = new URLSearchParams({ store: r.store, url: r.url, name: r.name });
  const h = await (await fetch("/api/history?" + p)).json();
  const body = $("#modalBody");
  body.innerHTML = "";
  body.append(el("h3", {}, r.name), el("p", { class: "sub" }, storeInfo(r.store).name));
  if (!h.length) body.append(el("p", {}, "Henüz geçmiş yok."));
  else {
    const t = el("table", {}, el("tr", {}, el("th", {}, "Tarih"), el("th", { class: "num" }, "Normal"), el("th", { class: "num" }, "Kart"), el("th", { class: "num" }, "En iyi")));
    for (const x of h) t.append(el("tr", {}, el("td", {}, x.day), el("td", { class: "num" }, fmt(x.price)), el("td", { class: "num" }, fmt(x.card_price)), el("td", { class: "num" }, fmt(x.best_price))));
    body.append(t);
  }
  $("#modal").classList.remove("hidden");
}

$("#searchForm").addEventListener("submit", (e) => { e.preventDefault(); doSearch(); });
$("#btnRefresh").addEventListener("click", () => doSearch({ refresh: true }));
$("#btnLibrary").addEventListener("click", () => doSearch({ library: true }));
for (const id of ["#optVolume", "#optCard", "#optMulti", "#optSort"]) $(id).addEventListener("change", render);
$("#modalClose").addEventListener("click", () => $("#modal").classList.add("hidden"));
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") $("#modal").classList.add("hidden"); });

loadStores();
