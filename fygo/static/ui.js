// Fonctions communes des pages de fygo-ui (V0.9) : construction DOM sans innerHTML, appels d'API, navigation, session.
"use strict";
const FYGO = (() => {
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const k of kids.flat()) if (k != null && k !== false) n.append(k instanceof Node ? k : document.createTextNode(String(k)));
    return n;
  }
  let session = {mode: "off", connecte: false, permissions: [], csrf: null, actions: false};
  async function api(path, opts) {
    const o = Object.assign({headers: {}}, opts || {});
    if (o.body !== undefined) { o.method = o.method || "POST"; o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(o.body); }
    if (session.csrf) o.headers["X-FYGO-CSRF"] = session.csrf;
    o.credentials = "same-origin";
    const r = await fetch(path, o);
    let data = null; try { data = await r.json(); } catch (e) { data = null; }
    if (r.status === 401 && session.mode === "session" && location.pathname !== "/connexion") location.href = "/connexion";
    return {ok: r.ok, status: r.status, data};
  }
  const LINKS = [["/", "Portail"], ["/missions", "Missions"], ["/import", "Documents"], ["/dashboard", "Tableau de bord"], ["/observatoire", "Observatoire IA"],
                 ["/surveillance", "Surveillance"], ["/supervision", "Supervision"], ["/labo", "Labo modèles"], ["http://127.0.0.1:8092/", "Chat"], ["/a-propos", "À propos"]];
  async function nav() {
    // V0.12 : le retour au portail s'affiche même si /api/session ne répond pas (réseau coupé, serveur en redémarrage)
    try { const r = await api("/api/session"); if (r.ok) session = r.data; } catch (e) { /* session inconnue : lecture seule */ }
    const who = session.mode === "off" ? "identité web non activée — lecture seule"
      : session.connecte ? `connecté : ${session.label} (${session.role})` : "non connecté";
    const h = el("header", {class: "nav"}, el("div", {class: "wrap"},
      el("a", {class: "brand", href: "/"}, "← FYGO OS"),
      el("nav", {"aria-label": "Navigation FYGO"}, LINKS.map(([href, t]) =>
        el("a", {href, "aria-current": location.pathname === href ? "page" : null}, t))),
      el("span", {class: "who"}, who,
        session.connecte ? el("button", {class: "sec", style: "margin-left:8px;padding:3px 9px", onclick: async () => {
          await api("/api/session/fin", {body: {}}); location.href = "/connexion"; }}, "Se déconnecter") : null)));
    document.body.prepend(h);
    return session;
  }
  const can = p => session.mode === "session" && session.actions && session.connecte && session.permissions.includes(p);
  const date = ts => ts ? new Date(ts * 1000).toLocaleString("fr-FR") : "—";
  const dur = s => s == null ? "—" : s < 90 ? `${s} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  return {el, api, nav, can, date, dur, get session() { return session; }};
})();
