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
    more: "Load more", getEp: "Get Episodes", err: "Something went wrong", retry: "Retry", views: "views", dark: "Dark", light: "Light", pink: "Pink" },
  hi: { hi: "नमस्ते", sub: "आज क्या सुनना है?", latest: "नई कहानी", trend: "ट्रेंडिंग", fresh: "नई और जारी कहानियाँ",
    none: "अभी कोई कहानी नहीं है", search: "कहानी खोजें…", nf: "कुछ नहीं मिला", ongoing: "जारी", done: "पूरी", ep: "एपिसोड",
    home: "होम", explore: "खोजें", profile: "प्रोफ़ाइल", theme: "थीम", lang: "भाषा", joined: "जुड़े",
    share: "Mini App शेयर करें", shareS: "कहानी शेयर करें", listen: "पूरी कहानी सुनने के लिए यहाँ क्लिक करें",
    more: "और दिखाएँ", getEp: "एपिसोड पाएँ", err: "कुछ गड़बड़ हो गई", retry: "फिर कोशिश करें", views: "व्यूज़", dark: "डार्क", light: "लाइट", pink: "पिंक" }
};
let L = "en", me = {}, tab = "home", timer;
try { L = localStorage.getItem("lang") || "en"; } catch (e) {}
const t = k => T[L][k];

const status = s => s.status === "completed" ? `<span class=done>${t("done")}</span>` : `<span class=on>${t("ongoing")}</span>`;
const row = s => `<div class=row onclick="openStory('${s.id}')"><img loading=lazy src="${img(s.id)}">
  <div><b>${esc(s.name)}</b><small>${esc(s.platform)} · ${esc(s.lang)}</small><br>${status(s)} <small>${s.released}/${s.total} ${t("ep")}</small></div></div>`;
const skeleton = `<div class=sk></div>`.repeat(5);
const setTheme = x => { document.documentElement.dataset.t = x; };
const head = () => `<div class=top><div><h1>${t("hi")} ${esc(me.name)}</h1><p>${t("sub")}</p></div>
  <button class=lg onclick="setLang(L==='en'?'hi':'en')">${L === "en" ? "हिंदी" : "EN"}</button></div>`;

function applyNav() {
  document.querySelectorAll("nav button").forEach(b => b.lastChild.textContent = t(b.dataset.tab));
}
function setLang(x) {
  L = x; try { localStorage.setItem("lang", x); } catch (e) {}
  applyNav();
  if (tab === "explore") $("#view").innerHTML = "";
  ({ home, explore: () => explore(), profile })[tab]();
}

async function home() {
  $("#view").innerHTML = head() + skeleton;
  const [latest, trend] = await Promise.all([api("stories?sort=new"), api("stories?sort=trending")]);
  if (!latest.length) return $("#view").innerHTML = head() + `<h2>${t("none")}</h2>`;
  const h = latest[0];
  $("#view").innerHTML = head() +
    `<div class=hero onclick="openStory('${h.id}')"><img src="${img(h.id)}"><div><span class=tag>${t("latest")}</span><br><b>${esc(h.name)}</b></div></div>
    <h2>${t("trend")}</h2>
    <div class=rail>${trend.slice(0, 10).map((s, i) => `<div class=tr onclick="openStory('${s.id}')"><span class=rk>${i + 1}</span><img loading=lazy src="${img(s.id)}"></div>`).join("")}</div>
    <h2>${t("fresh")}</h2>${latest.map(row).join("")}`;
}

async function explore(q = "", skip = 0) {
  if (!$("#q")) $("#view").innerHTML = `<input class=s id=q placeholder="${t("search")}" oninput="clearTimeout(timer);timer=setTimeout(()=>explore(this.value),300)"><div id=res></div>`;
  const res = $("#res");
  if (!skip) res.innerHTML = skeleton;
  const l = await api(`stories?sort=new&skip=${skip}&q=` + encodeURIComponent(q));
  const html = l.map(row).join("");
  if (!skip) res.innerHTML = l.length ? html : `<h2>${t("nf")}</h2>`;
  else { const old = res.querySelector(".more"); if (old) old.remove(); res.insertAdjacentHTML("beforeend", html); }
  if (!q && l.length === 50) res.insertAdjacentHTML("beforeend", `<button class="go more" style="width:calc(100% - 32px);margin:8px 16px" onclick="explore('', ${skip + 50})">${t("more")}</button>`);
}

function profile() {
  const name = me.name || "U";
  const av = me.photo ? `<img src="${esc(me.photo)}">` : `<div class=av>${esc(name[0])}</div>`;
  const chips = (list, cur, fn) => list.map(([k, label]) => `<button class="chip ${cur === k ? "a" : ""}" onclick="${fn}('${k}')">${label}</button>`).join("");
  $("#view").innerHTML = `<div class=pf>${av}<h1 style="margin-top:12px">${esc(name)}</h1>
    <p style="color:var(--mut)">${me.username ? "@" + esc(me.username) + " · " : ""}ID ${me.id ?? "-"}</p>
    <p style="color:var(--mut)">${t("joined")} ${me.joined ? new Date(me.joined * 1000).toLocaleDateString() : "-"}</p>
    <h2 style="margin-left:0">${t("theme")}</h2>
    <div class=chips>${chips([["dark", t("dark")], ["light", t("light")], ["pink", t("pink")]], document.documentElement.dataset.t, "pick")}</div>
    <h2 style="margin-left:0">${t("lang")}</h2>
    <div class=chips>${chips([["en", "English"], ["hi", "हिंदी"]], L, "setLang")}</div>
    <button class=go onclick="share()">${t("share")}</button></div>`;
}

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
    <p>${esc(s.desc)}</p>${eps}<button class=go onclick="share('${id}')">${t("shareS")}</button></div>
    ${s.buttons.length ? `<div class=getbar><button class="getep" onclick="getEpisodes('${id}')">📥 ${t("getEp")}</button></div>` : ""}`;
}
// opens the bot chat; the episode keyboard appears there only after this tap
function getEpisodes(id) { tg.openTelegramLink(`${me.bot}?start=ep_${id}`); setTimeout(() => tg.close(), 250); }
function closeStory() { $("#sheet").classList.remove("o"); tg.BackButton.hide(); tg.BackButton.offClick(closeStory); }

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("a", x === b));
  closeStory(); tab = b.dataset.tab;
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
