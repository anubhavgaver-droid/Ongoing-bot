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
let me = {}, tab = "home", timer;

const status = s => s.status === "completed" ? `<span class=done>Completed</span>` : `<span class=on>Ongoing</span>`;
const row = s => `<div class=row onclick="openStory('${s.id}')"><img loading=lazy src="${img(s.id)}">
  <div><b>${esc(s.name)}</b><small>${esc(s.platform)} · ${esc(s.lang)}</small><br>${status(s)} <small>${s.released}/${s.total} ep</small></div></div>`;
const skeleton = `<div class=sk></div>`.repeat(5);

function setTheme(t) { document.documentElement.dataset.t = t; }

async function home() {
  $("#view").innerHTML = `<div class=top><h1>नमस्ते ${esc(me.name)}</h1><p>आज क्या सुनना है?</p></div>${skeleton}`;
  const [latest, trend] = await Promise.all([api("stories?sort=new"), api("stories?sort=trending")]);
  if (!latest.length) return $("#view").innerHTML += `<h2>अभी कोई story नहीं है</h2>`;
  const h = latest[0];
  $("#view").innerHTML = `<div class=top><h1>नमस्ते ${esc(me.name)}</h1><p>आज क्या सुनना है?</p></div>
    <div class=hero onclick="openStory('${h.id}')"><img src="${img(h.id)}"><div><span class=tag>Latest</span><br><b>${esc(h.name)}</b></div></div>
    <h2>Trending</h2>
    <div class=rail>${trend.slice(0, 10).map((s, i) => `<div class=tr onclick="openStory('${s.id}')"><span class=rk>${i + 1}</span><img loading=lazy src="${img(s.id)}"></div>`).join("")}</div>
    <h2>New & Ongoing</h2>${latest.map(row).join("")}`;
}

async function explore(q = "") {
  if (!$("#q")) $("#view").innerHTML = `<input class=s id=q placeholder="Story search karo…" oninput="clearTimeout(timer);timer=setTimeout(()=>explore(this.value),300)"><div id=res></div>`;
  $("#res").innerHTML = skeleton;
  const l = await api("stories?sort=new&q=" + encodeURIComponent(q));
  $("#res").innerHTML = l.length ? l.map(row).join("") : `<h2>Kuch nahi mila</h2>`;
}

function profile() {
  const av = me.photo ? `<img src="${esc(me.photo)}">` : `<div class=av>${esc((me.name || "U")[0])}</div>`;
  $("#view").innerHTML = `<div class=pf>${av}<h1 style="margin-top:12px">${esc(me.name)}</h1>
    <p style="color:var(--mut)">${me.username ? "@" + esc(me.username) + " · " : ""}ID ${me.id}</p>
    <p style="color:var(--mut)">Joined ${new Date(me.joined * 1000).toLocaleDateString()}</p>
    <h2 style="margin-left:0">Theme</h2>
    <div class=chips>${["dark", "light", "pink"].map(t => `<button class="chip ${document.documentElement.dataset.t === t ? "a" : ""}" onclick="pick('${t}')">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}</div>
    <button class=go onclick="share()">Share this Mini App</button></div>`;
}

async function pick(t) { setTheme(t); me.theme = t; profile(); api("theme", { method: "POST", body: JSON.stringify({ theme: t }) }); }
const share = (code = "") => tg.openTelegramLink("https://t.me/share/url?url=" + encodeURIComponent(me.base + (code ? "?startapp=" + code : "")));

async function openStory(id) {
  const sh = $("#sheet"); sh.innerHTML = `<div class=sk style="margin-top:80px"></div>`; sh.classList.add("o");
  tg.BackButton.show(); tg.BackButton.onClick(closeStory);
  const s = await api("story/" + id);
  const eps = s.status === "completed" && s.complete_url
    ? `<button class="ep big" onclick="tg.openLink('${esc(s.complete_url)}')">🎧 Click here to listen complete story</button>`
    : s.buttons.map(b => `<button class=ep onclick="tg.openLink('${esc(b.u)}')">▶ ${esc(b.t)}</button>`).join("");
  sh.innerHTML = `<img class=po src="${img(id)}"><div class=pad><h1>${esc(s.name)}</h1>
    <p class=meta>${esc(s.platform)} · ${esc(s.lang)} · ${status(s)} · ${s.released}/${s.total} ep · 👁 ${s.views}</p>
    <p>${esc(s.desc)}</p>${eps}<button class=go onclick="share('${id}')">Share story</button></div>`;
}
function closeStory() { $("#sheet").classList.remove("o"); tg.BackButton.hide(); tg.BackButton.offClick(closeStory); }

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("a", x === b));
  closeStory(); tab = b.dataset.tab;
  ({ home, explore: () => explore(), profile })[tab]();
});

(async () => {
  const t0 = Date.now();
  try {
    me = await api("me");
    if (me.theme) setTheme(me.theme);
    await home();
    const deep = tg.initDataUnsafe.start_param || new URLSearchParams(location.search).get("s");
    if (deep) openStory(deep);
  } catch (e) {
    $("#view").innerHTML = `<div class=pad><h2 style="margin-left:0">Kuch gadbad ho gayi</h2><p class=meta>${esc(e.message)}</p><button class=go onclick="location.reload()">Retry</button></div>`;
  } finally {
    setTimeout(() => $("#splash").classList.add("h"), Math.max(0, 900 - (Date.now() - t0)));
  }
})();
