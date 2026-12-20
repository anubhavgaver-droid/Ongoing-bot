const tg = Telegram.WebApp; tg.ready(); tg.expand();
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const api = async (p, o = {}) => {
  const r = await fetch("/api/" + p, { ...o, headers: { "X-Init": tg.initData, "Content-Type": "application/json" } });
  const j = await r.json().catch(() => ({}));
  if (!r.ok && r.status !== 401) throw new Error(j.error || "Server error " + r.status);
  return j;
};
const img = id => `/photo/${id}`;

const T = {
  en: { hi: "Hello", sub: "What do you want to listen to today?", latest: "Latest", trend: "Trending", fresh: "New & Ongoing",
    none: "No stories yet", search: "Search stories…", nf: "Nothing found", ongoing: "Ongoing", done: "Completed", ep: "ep",
    home: "Home", explore: "Explore", profile: "Profile", theme: "Theme", lang: "Language", joined: "Joined",
    share: "Share this Mini App", shareS: "Share story", listen: "Click here to listen complete story",
    more: "Load more", getEp: "Get Episodes", err: "Something went wrong", retry: "Retry", views: "views", dark: "Dark", light: "Light", pink: "Pink",
    all: "All Stories", seeAll: "See all", ongoingS: "Ongoing", doneS: "Completed", filter: "Showing", clear: "Clear",
    tgLatest: "Latest", tgTrending: "Trending", tgOngoing: "Ongoing", tgCompleted: "Completed",
    pTitle: "Premium", pOn: "Premium Active", pLeft: "days left", pValid: "Valid till", pOff: "Go Premium",
    pDesc: "No verification, streaming player, forwarding allowed and more.", pBtn: "Get Premium",
    opened: "Stories opened", follow: "Follow", following: "Following", fnote: "Get a Telegram alert for every new episode", member: "Member since", days: "Days with us", appear: "Appearance", openBot: "Open Bot", free: "Free member" },
  hi: { hi: "नमस्ते", sub: "आज क्या सुनना है?", latest: "नई कहानी", trend: "ट्रेंडिंग", fresh: "नई और जारी कहानियाँ",
    none: "अभी कोई कहानी नहीं है", search: "कहानी खोजें…", nf: "कुछ नहीं मिला", ongoing: "जारी", done: "पूरी", ep: "एपिसोड",
    home: "होम", explore: "खोजें", profile: "प्रोफ़ाइल", theme: "थीम", lang: "भाषा", joined: "जुड़े",
    share: "Mini App शेयर करें", shareS: "कहानी शेयर करें", listen: "पूरी कहानी सुनने के लिए यहाँ क्लिक करें",
    more: "और दिखाएँ", getEp: "एपिसोड पाएँ", err: "कुछ गड़बड़ हो गई", retry: "फिर कोशिश करें", views: "व्यूज़", dark: "डार्क", light: "लाइट", pink: "पिंक",
    all: "सभी कहानियाँ", seeAll: "सब देखें", ongoingS: "जारी", doneS: "पूरी", filter: "फ़िल्टर", clear: "हटाएँ",
    tgLatest: "नई", tgTrending: "ट्रेंडिंग", tgOngoing: "जारी", tgCompleted: "पूरी",
    pTitle: "प्रीमियम", pOn: "प्रीमियम चालू", pLeft: "दिन बाकी", pValid: "वैधता", pOff: "प्रीमियम लें",
    pDesc: "वेरिफिकेशन नहीं, स्ट्रीमिंग प्लेयर, फ़ॉरवर्डिंग की अनुमति और बहुत कुछ।", pBtn: "प्रीमियम लें",
    opened: "सुनी कहानियाँ", follow: "फ़ॉलो करें", following: "फ़ॉलो किया ✓", fnote: "हर नए एपिसोड पर Telegram अलर्ट पाएँ", member: "सदस्य बने", days: "साथ के दिन", appear: "रूप-रंग", openBot: "बोट खोलें", free: "फ्री सदस्य" }
};
let L = "en", me = {}, tab = "home", timer;
try { L = localStorage.getItem("lang") || "en"; } catch (e) {}
const t = k => T[L][k];

const status = s => s.status === "completed" ? `<span class=done>${t("done")}</span>` : `<span class=on>${t("ongoing")}</span>`;
const row = s => `<div class=row onclick="openStory('${s.id}')"><img loading=lazy src="${img(s.id)}">
  <div><b>${esc(s.name)}</b><small>${esc(s.platform)} · ${esc(s.lang)}</small><br>${status(s)} <small>${s.released}/${s.total} ${t("ep")}</small></div></div>`;
const skeleton = `<div class=sk></div>`.repeat(5);
const setTheme = x => { document.documentElement.dataset.t = x; };
// decorative symbols around a Telegram name are removed (letters, marks and digits of every language are kept)
const cleanName = n => (String(n || "").replace(/[^\p{L}\p{M}\p{N}\s]/gu, "").replace(/\s+/g, " ").trim()) || String(n || "");
const head = () => `<div class=top><div><h1>${t("hi")} ${esc(cleanName(me.name))}</h1><p>${t("sub")}</p></div>
  <button class=lg onclick="setLang(L==='en'?'hi':'en')">${L === "en" ? "हिंदी" : "EN"}</button></div>`;
const pct = s => s.total > 0 ? Math.min(100, Math.round(s.released / s.total * 100)) : 0;

function applyNav() { document.querySelectorAll("nav button").forEach(b => b.lastChild.textContent = t(b.dataset.tab)); }
function setLang(x) {
  L = x; try { localStorage.setItem("lang", x); } catch (e) {}
  applyNav();
  if (tab === "explore") $("#view").innerHTML = "";
  ({ home, explore: () => explore(), profile })[tab]();
}

/* ---------------- Home ---------------- */
let HD = null, heroTimer = null, heroI = 0, touching = false, F = {};
const TAGS = { latest: "tgLatest", trending: "tgTrending", ongoing: "tgOngoing", completed: "tgCompleted" };

const slide = s => `<div class=slide onclick="openStory('${s.id}')"><img src="${img(s.id)}"><div><span class=tag>${t(TAGS[s.tag] || "tgLatest")}</span><br><b>${esc(s.name)}</b>
  <small>${s.released}/${s.total} ${t("ep")}</small></div></div>`;
const dots = n => Array.from({ length: n }, (_, i) => `<i class="${i === 0 ? "a" : ""}"></i>`).join("");
const hero = list => `<div class=hero><div id=slider class=slider>${list.map(slide).join("")}</div><div id=dots class=dots>${dots(list.length)}</div></div>`;
const rail = (list, rank) => `<div class=rail>${list.map((s, i) => rank
  ? `<div class=tr onclick="openStory('${s.id}')"><span class=rk>${i + 1}</span><img loading=lazy src="${img(s.id)}"></div>`
  : `<div class=pc onclick="openStory('${s.id}')"><img loading=lazy src="${img(s.id)}"><b>${esc(s.name)}</b><div class=bar><i style="width:${pct(s)}%"></i></div><small>${s.released}/${s.total} ${t("ep")}</small></div>`).join("")}</div>`;
const section = (title, body, type, val) => `<div class=sh><h2>${title}</h2><a class=cat data-k="${type}" data-v="${val}">${t("seeAll")} ›</a></div>${body}`;
const chips = c => {
  const all = [["sort", "trending", "🔥 " + t("trend")], ["status", "ongoing", `🔄 ${t("ongoingS")} · ${c.ongoing}`], ["status", "completed", `✅ ${t("doneS")} · ${c.completed}`],
    ...c.platform.map(([n, k]) => ["platform", n, `📺 ${n} · ${k}`]), ...c.lang.map(([n, k]) => ["lang", n, `🌐 ${n} · ${k}`])];
  return `<div class=cats>${all.map(([k, v, l]) => `<button class=cat data-k="${k}" data-v="${esc(v)}">${esc(l)}</button>`).join("")}</div>`;
};

function startHero() {
  clearInterval(heroTimer);
  const sl = $("#slider"); if (!sl) return;
  heroI = 0;
  sl.onscroll = () => { heroI = Math.round(sl.scrollLeft / sl.clientWidth); document.querySelectorAll("#dots i").forEach((d, i) => d.classList.toggle("a", i === heroI)); };
  sl.ontouchstart = () => touching = true; sl.ontouchend = () => setTimeout(() => touching = false, 3500);
  if (sl.children.length < 2) return;
  heroTimer = setInterval(() => {                                   // the cards slide on their own
    if (tab !== "home" || touching || $("#sheet").classList.contains("o")) return;
    heroI = (heroI + 1) % sl.children.length; sl.scrollTo({ left: heroI * sl.clientWidth, behavior: "smooth" });
  }, 4000);
}
async function refreshHero() {                                      // new / exchanged cards without redrawing the page
  if (tab !== "home" || $("#sheet").classList.contains("o") || !$("#slider")) return;
  try {
    const d = await api("home"); if (!d.featured || !d.featured.length) return;
    const ids = x => x.map(s => s.id).join(); if (ids(d.featured) === ids(HD.featured)) return;
    HD = d; $("#slider").innerHTML = d.featured.map(slide).join(""); $("#dots").innerHTML = dots(d.featured.length); $("#slider").scrollTo({ left: 0 }); startHero();
  } catch (e) {}
}
setInterval(refreshHero, 45000);

async function home() {
  $("#view").innerHTML = head() + skeleton;
  const d = HD = await api("home");
  if (!d.all.length) return $("#view").innerHTML = head() + `<h2>${t("none")}</h2>`;
  $("#view").innerHTML = head() + hero(d.featured) + chips(d.cats)
    + section(t("trend"), rail(d.trending, true), "sort", "trending")
    + (d.ongoing.length ? section(t("ongoingS"), rail(d.ongoing), "status", "ongoing") : "")
    + (d.completed.length ? section(t("doneS"), rail(d.completed), "status", "completed") : "")
    + `<div class=sh><h2>${t("all")}</h2></div><div id=allx>${d.all.map(row).join("")}</div>`
    + (d.all.length === 50 ? `<button class="go more" style="width:calc(100% - 32px);margin:8px 16px" onclick="moreAll(50,this)">${t("more")}</button>` : "");
  startHero();
}
async function moreAll(skip, btn) {
  const l = await api(`stories?sort=new&skip=${skip}`);
  $("#allx").insertAdjacentHTML("beforeend", l.map(row).join(""));
  if (l.length === 50) btn.setAttribute("onclick", `moreAll(${skip + 50},this)`); else btn.remove();
}

/* ---------------- Explore (search + category filters) ---------------- */
function openCat(k, v) {
  F = k === "sort" ? { sort: v } : { [k]: v };
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("a", x.dataset.tab === "explore"));
  closeStory(); tab = "explore"; $("#view").innerHTML = ""; explore();
}
const clearF = () => { F = {}; explore($("#q") ? $("#q").value : ""); };
document.addEventListener("click", e => { const c = e.target.closest(".cat"); if (c) openCat(c.dataset.k, c.dataset.v); });

async function explore(q = "", skip = 0) {
  if (!$("#q")) $("#view").innerHTML = `<input class=s id=q placeholder="${t("search")}" oninput="clearTimeout(timer);timer=setTimeout(()=>explore(this.value),300)"><div id=fb></div><div id=res></div>`;
  const key = F.status || F.platform || F.lang || (F.sort ? t("trend") : "");
  $("#fb").innerHTML = key ? `<div class=fb>${t("filter")}: <b>${esc(F.status ? t(F.status === "ongoing" ? "ongoingS" : "doneS") : key)}</b><button onclick="clearF()">✕ ${t("clear")}</button></div>` : "";
  const res = $("#res");
  if (!skip) res.innerHTML = skeleton;
  const qs = new URLSearchParams({ sort: F.sort || "new", skip, q, ...(F.status && { status: F.status }), ...(F.platform && { platform: F.platform }), ...(F.lang && { lang: F.lang }) });
  const l = await api("stories?" + qs);
  const html = l.map(row).join("");
  if (!skip) res.innerHTML = l.length ? html : `<h2>${t("nf")}</h2>`;
  else { const old = res.querySelector(".more"); if (old) old.remove(); res.insertAdjacentHTML("beforeend", html); }
  if (!q && l.length === 50) res.insertAdjacentHTML("beforeend", `<button class="go more" style="width:calc(100% - 32px);margin:8px 16px" onclick="explore('', ${skip + 50})">${t("more")}</button>`);
}

/* ---------------- Profile ---------------- */
function profile() {
  const name = cleanName(me.name) || "U", now = Date.now() / 1000;
  const fmtD = ts => new Date(ts * 1000).toLocaleDateString(L === "hi" ? "hi-IN" : "en-IN", { day: "numeric", month: "short", year: "numeric" });
  const active = me.pu > now, left = Math.max(0, Math.ceil((me.pu - now) / 86400));
  const av = me.photo ? `<img src="${esc(me.photo)}">` : `<div class=av>${esc([...name][0])}</div>`;
  const sw = (k, a, b) => `<button class="sw ${document.documentElement.dataset.t === k ? "a" : ""}" style="background:linear-gradient(135deg,${a},${b})" onclick="pick('${k}')"><span>${t(k)}</span></button>`;
  const seg = (k, label) => `<button class="${L === k ? "a" : ""}" onclick="setLang('${k}')">${label}</button>`;
  const prem = !me.prem ? "" : active
    ? `<div class="prem on"><div class=ph><b>💎 ${t("pOn")}</b><span>${left} ${t("pLeft")}</span></div><div class=bar><i style="width:${Math.min(100, left / 30 * 100)}%"></i></div><small>${t("pValid")} ${fmtD(me.pu)}</small></div>`
    : `<div class=prem><b>💎 ${t("pOff")}</b><p>${t("pDesc")}</p><button class=go onclick="getPremium()">${t("pBtn")}</button></div>`;
  $("#view").innerHTML = `<div class=pban></div><div class=pf>
    <div class="ring ${active ? "gold" : ""}">${av}${active ? "<em>👑</em>" : ""}</div>
    <h1>${esc(name)}</h1>
    <div class=pid>${me.username ? "@" + esc(me.username) + " · " : ""}ID ${me.id ?? "-"}</div>
    <span class="badge ${active ? "gold" : ""}">${active ? "💎 " + t("pTitle") : t("free")}</span>
    <div class=stats><div><b>${me.views ?? 0}</b><small>${t("opened")}</small></div><div><b>${me.joined ? fmtD(me.joined) : "-"}</b><small>${t("member")}</small></div>
      <div><b>${me.joined ? Math.floor((now - me.joined) / 86400) + 1 : 1}</b><small>${t("days")}</small></div></div>
    ${prem}
    <div class=box><h3>${t("appear")}</h3><div class=sws>${sw("dark", "#1a1440", "#ff3d81")}${sw("light", "#ffffff", "#6a3df0")}${sw("pink", "#401733", "#ff5ea8")}</div>
      <h3>${t("lang")}</h3><div class=seg>${seg("en", "English")}${seg("hi", "हिंदी")}</div></div>
    <button class=go onclick="share()">${t("share")}</button>
    <button class="go alt" onclick="tg.openTelegramLink(me.bot)">🤖 ${t("openBot")}</button></div>`;
}
const getPremium = () => { tg.openTelegramLink(me.bot + "?start=premium"); setTimeout(() => tg.close(), 250); };

async function pick(x) { setTheme(x); me.theme = x; profile(); api("theme", { method: "POST", body: JSON.stringify({ theme: x }) }); }
const share = (code = "") => tg.openTelegramLink("https://t.me/share/url?url=" + encodeURIComponent((me.base || "") + (code ? "?startapp=" + code : "")));

async function openStory(id) {
  const sh = $("#sheet"); sh.innerHTML = `<div class=sk style="margin-top:80px"></div>`; sh.classList.add("o");
  tg.BackButton.show(); tg.BackButton.onClick(closeStory);
  const s = await api("story/" + id);
  const eps = s.buttons.map(b => b.file
    ? `<button class=ep onclick="tg.openTelegramLink('${me.bot}?start=f_${id}_${b.i}')">▶ ${esc(b.t)}</button>`
    : `<button class=ep onclick="tg.openLink('${esc(b.u)}')">▶ ${esc(b.t)}</button>`).join("");
  sh.innerHTML = `<img class=po src="${img(id)}"><div class=pad><h1>${esc(s.name)}</h1>
    <p class=meta>${esc(s.platform)} · ${esc(s.lang)} · ${status(s)} · ${s.released}/${s.total} ${t("ep")} · ${s.views} ${t("views")}</p>
    <p>${esc(s.desc)}</p>
    <button id=fol class="fol ${s.following ? "a" : ""}" data-on="${s.following ? 1 : 0}" onclick="toggleFollow('${id}')"></button><small class=fnote>${t("fnote")}</small>
    ${eps}<button class=go onclick="share('${id}')">${t("shareS")}</button></div>
    ${s.buttons.length ? `<div class=getbar><button class="getep" onclick="getEpisodes('${id}')">📥 ${t("getEp")}</button></div>` : ""}`;
  $("#fol").textContent = folLabel(s.following, s.followers);
}
const folLabel = (on, n) => (on ? "🔔 " + t("following") : "🔕 " + t("follow")) + (n ? ` · ${n}` : "");
async function toggleFollow(id) {
  const b = $("#fol"), on = b.dataset.on !== "1";
  b.dataset.on = on ? 1 : 0; b.classList.toggle("a", on); b.textContent = folLabel(on, 0);            // instant feedback
  try { const r = await api("follow", { method: "POST", body: JSON.stringify({ code: id, on }) }); b.textContent = folLabel(r.following, r.followers); tg.HapticFeedback && tg.HapticFeedback.impactOccurred("light"); }
  catch (e) { b.dataset.on = on ? 0 : 1; b.classList.toggle("a", !on); b.textContent = folLabel(!on, 0); }
}
// opens the bot chat; the episode keyboard appears there only after this tap
function getEpisodes(id) { tg.openTelegramLink(`${me.bot}?start=ep_${id}`); setTimeout(() => tg.close(), 250); }
function closeStory() { $("#sheet").classList.remove("o"); tg.BackButton.hide(); tg.BackButton.offClick(closeStory); }

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("a", x === b));
  closeStory(); tab = b.dataset.tab; if (tab === "explore") F = {};
  ({ home, explore: () => explore(), profile })[tab]();
});

(async () => {
  const t0 = Date.now();
  try {
    applyNav();
    me = await api("me");
    if (me.theme) setTheme(me.theme);
    await home();
    const deep = tg.initDataUnsafe.start_param || new URLSearchParams(location.search).get("s");
    if (deep) openStory(deep);
  } catch (e) {
    $("#view").innerHTML = `<div class=pad><h2 style="margin-left:0">${t("err")}</h2><p class=meta>${esc(e.message)}</p><button class=go onclick="location.reload()">${t("retry")}</button></div>`;
  } finally {
    setTimeout(() => $("#splash").classList.add("h"), Math.max(0, 900 - (Date.now() - t0)));
  }
})();
