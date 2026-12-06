/* RAMI : interface de l'atelier de livres.
 *
 * Une seule page, sans bibliothèque ni compilation : du JavaScript lisible, que
 * l'on peut corriger avec un simple éditeur de texte. Le serveur local (rami.py)
 * fait tout le travail lourd ; ici on affiche, on saisit, on enregistre.
 *
 * Règle de la maison : jamais de fenêtre du navigateur (alert, confirm, prompt),
 * toujours nos propres boîtes de dialogue, voir `boite()`.
 */
"use strict";

// --- Outils -------------------------------------------------------------------

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nb = (n, d = 0) => Number(n ?? 0).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const mm = (n) => nb(n, 1) + " mm";
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

function retarder(fn, ms) {
  let t = null;
  const f = (...a) => { clearTimeout(t); t = setTimeout(() => { t = null; fn(...a); }, ms); };
  f.maintenant = (...a) => { clearTimeout(t); t = null; return fn(...a); };
  f.enAttente = () => t !== null;
  return f;
}

const API = {
  async appel(methode, url, corps, entetes) {
    const opts = { method: methode, headers: entetes || {} };
    if (corps !== undefined) {
      if (corps instanceof Blob || corps instanceof ArrayBuffer) opts.body = corps;
      else { opts.body = JSON.stringify(corps); opts.headers["Content-Type"] = "application/json"; }
    }
    let rep;
    try { rep = await fetch(url, opts); }
    catch (e) { throw new Error("RAMI ne répond plus. Est-il fermé ? Relancez-le avec « Lancer RAMI »."); }
    let donnees = {};
    try { donnees = await rep.json(); } catch (e) { /* réponse vide */ }
    if (!rep.ok) throw new Error(donnees.erreur || `Erreur ${rep.status}`);
    return donnees;
  },
  get(url) { return this.appel("GET", url); },
  post(url, corps = {}) { return this.appel("POST", url, corps); },
  envoyer(url, fichier) { return this.appel("POST", url, fichier, { "X-Nom": encodeURIComponent(fichier.name) }); },
};

function toast(message, type = "", action = null, duree = 4200) {
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.textContent = message;
  if (action) {
    const b = document.createElement("button");
    b.className = "btn petit";
    b.style.marginLeft = "10px";
    b.textContent = action.texte;
    b.onclick = () => { action.faire(); el.remove(); };
    el.appendChild(b);
    duree = Math.max(duree, 9000);
  }
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), duree);
}

function erreur(e) {
  console.error(e);
  toast(e.message || String(e), "erreur", null, 7000);
}

/** Boîte de dialogue maison. Renvoie une promesse résolue par la valeur du bouton cliqué. */
function boite({ titre, html, boutons = [{ texte: "Fermer", valeur: null }], large = false, apres = null }) {
  return new Promise((resoudre) => {
    const voile = $("#voile");
    voile.innerHTML = `<div class="boite ${large ? "large" : ""}" role="dialog" aria-modal="true">
      <div class="b-tete"><h2>${esc(titre)}</h2></div>
      <div class="b-corps">${html || ""}</div>
      <div class="b-pied"></div></div>`;
    const pied = $(".b-pied", voile);
    const fermer = (v) => { voile.hidden = true; voile.innerHTML = ""; document.removeEventListener("keydown", clavier); resoudre(v); };
    for (const b of boutons) {
      const el = document.createElement("button");
      el.type = "button";
      el.className = "btn " + (b.classe || "");
      el.textContent = b.texte;
      el.onclick = async () => {
        if (b.avant) {
          const ok = await b.avant($(".boite", voile));
          if (ok === false) return;
        }
        fermer(b.valeur);
      };
      pied.appendChild(el);
    }
    function clavier(e) { if (e.key === "Escape") fermer(null); }
    document.addEventListener("keydown", clavier);
    voile.hidden = false;
    voile.onclick = (e) => { if (e.target === voile) fermer(null); };
    if (apres) apres($(".boite", voile), fermer);
    const premier = $("input, textarea, select", voile);
    if (premier) premier.focus();
  });
}

const confirmer = (titre, html, texteOui = "Confirmer", classe = "principal") =>
  boite({ titre, html, boutons: [{ texte: "Annuler", valeur: false }, { texte: texteOui, classe, valeur: true }] });

function choisirFichiers(multiple = false, accepte = "image/*") {
  return new Promise((r) => {
    const i = document.createElement("input");
    i.type = "file";
    i.accept = accepte;
    i.multiple = multiple;
    i.onchange = () => r(Array.from(i.files || []));
    i.click();
  });
}

function zoneDepot(el, surFichiers) {
  el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("survol"); });
  el.addEventListener("dragleave", () => el.classList.remove("survol"));
  el.addEventListener("drop", (e) => {
    e.preventDefault();
    el.classList.remove("survol");
    const f = Array.from(e.dataTransfer.files || []).filter((x) => x.type.startsWith("image/") || /\.(tif|tiff)$/i.test(x.name));
    if (f.length) surFichiers(f);
  });
}

const pastilleDpi = (dpi) => {
  const c = dpi >= 290 ? "ok" : dpi >= 200 ? "orange" : "rouge";
  return `<span class="pastille ${c}">${dpi} dpi</span>`;
};

// --- État -----------------------------------------------------------------------

const E = {
  reglages: { ia: false },
  livre: null,          // { id, fiche, texte, plan }
  versionTexte: 0,      // augmente à chaque frappe
  apercu: null,         // dernier aperçu intérieur
  apercuVersionTexte: -1,
  pageApercu: 1,
  modeApercu: "double",
  couvVersion: 0,
};

const ONGLETS = [
  ["fiche", "Fiche"], ["texte", "Texte"], ["images", "Illustrations"], ["apercu", "Aperçu"],
  ["couverture", "Couverture"], ["fichiers", "Fichiers"], ["kdp", "Formulaire KDP"], ["guide", "Guide"], ["prompts", "Prompts IA"],
];
const ETATS = { brouillon: "Brouillon", relecture: "En relecture", maquette: "Mise en page", couverture: "Couverture", pret: "Prêt pour KDP", publie: "Publié" };
const FORMATS = { "6x9": "6 × 9 pouces", "170x244": "17 × 24,4 cm" };

// --- Enregistrement automatique -----------------------------------------------------

function marquer(etat) {
  const el = $("#etat-sauvegarde");
  if (!el) return;
  el.className = "etat-sauvegarde " + (etat === "encours" ? "encours" : "");
  el.textContent = etat === "encours" ? "Enregistrement…" : etat === "ok" ? "Tout est enregistré" : etat;
}

let ficheEnAttente = {};
const envoyerFiche = retarder(async () => {
  const partiel = ficheEnAttente;
  ficheEnAttente = {};
  if (!E.livre || !Object.keys(partiel).length) return;
  try {
    marquer("encours");
    const r = await API.post(`/api/livres/${E.livre.id}/fiche`, partiel);
    E.livre.fiche = r.fiche;
    marquer("ok");
  } catch (e) { erreur(e); marquer("Non enregistré"); }
}, 600);

function sauverFiche(partiel) {
  for (const [k, v] of Object.entries(partiel)) {
    if ((k === "options" || k === "couverture" || k === "kdp") && typeof v === "object") {
      E.livre.fiche[k] = E.livre.fiche[k] || {};
      ficheEnAttente[k] = Object.assign(ficheEnAttente[k] || {}, v);
      Object.assign(E.livre.fiche[k], v);
    } else {
      ficheEnAttente[k] = v;
      E.livre.fiche[k] = v;
    }
  }
  marquer("encours");
  envoyerFiche();
}

const envoyerTexte = retarder(async (forcer = false) => {
  if (!E.livre) return;
  try {
    marquer("encours");
    const r = await API.post(`/api/livres/${E.livre.id}/texte`, { texte: E.livre.texte, forcer_copie: forcer });
    E.livre.plan = r.plan;
    if ($("#plan")) dessinerPlan();
    marquer("ok");
  } catch (e) { erreur(e); marquer("Non enregistré"); }
}, 1200);

async function toutEnregistrer() {
  if (envoyerTexte.enAttente()) await envoyerTexte.maintenant();
  if (envoyerFiche.enAttente()) await envoyerFiche.maintenant();
}

window.addEventListener("beforeunload", () => {
  if (!E.livre) return;
  if (envoyerTexte.enAttente()) {
    fetch(`/api/livres/${E.livre.id}/texte`, { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texte: E.livre.texte }) });
  }
  if (Object.keys(ficheEnAttente).length) {
    fetch(`/api/livres/${E.livre.id}/fiche`, { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify(ficheEnAttente) });
  }
});

// --- Navigation -----------------------------------------------------------------------

async function router() {
  await toutEnregistrer();
  const parties = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  try {
    if (parties[0] === "auteur") {
      E.livre = null;
      await afficherAuteur();
    } else if (parties[0] === "livre" && parties[1]) {
      await afficherLivre(parties[1], parties[2] || "fiche", parties.slice(3));
    } else {
      E.livre = null;
      await afficherBibliotheque();
    }
  } catch (e) {
    erreur(e);
    if (parties[0] === "livre") location.hash = "#/";
  }
}

function aller(hash) {
  if (location.hash === hash) router();
  else location.hash = hash;
}

// --- Bibliothèque ---------------------------------------------------------------------

async function afficherBibliotheque() {
  $("#fil").innerHTML = "";
  document.title = "RAMI, atelier de livres";
  const { livres } = await API.get("/api/livres");
  const v = $("#vue");
  v.innerHTML = `
    <div class="entete">
      <div><h1>Mes livres</h1><p>${livres.length ? `${livres.length} livre${livres.length > 1 ? "s" : ""} dans l'atelier.` : "L'atelier est prêt."}</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn" href="#/auteur">Ma biographie</a>
        <button class="btn" id="b-archives" type="button">Livres archivés</button>
        <button class="btn" id="b-dossier" type="button">Ouvrir le dossier des livres</button>
        <button class="btn principal grand" id="b-nouveau" type="button">+ Nouveau livre</button>
      </div>
    </div>
    ${bandeauSauvegarde(livres.length)}
    ${livres.length ? `<div class="rayon">${livres.map(carteLivre).join("")}</div>` : `
      <div class="vide-rayon carte"><h2>Bienvenue dans RAMI</h2>
      <p>Créez votre premier livre : vous collerez votre texte, RAMI le mettra en page.<br>
      Tout reste sur votre ordinateur.</p>
      <p><button class="btn principal grand" id="b-nouveau2" type="button">+ Créer mon premier livre</button></p></div>`}`;
  $("#b-nouveau").onclick = nouveauLivre;
  if ($("#b-nouveau2")) $("#b-nouveau2").onclick = nouveauLivre;
  $("#b-dossier").onclick = () => API.post("/api/ouvrir-bibliotheque").catch(erreur);
  $("#b-archives").onclick = voirArchives;
  if ($("#b-sauver-bandeau")) $("#b-sauver-bandeau").onclick = () => sauvegarder().then(afficherBibliotheque);
  for (const c of $$(".livre-carte")) {
    const id = c.dataset.id;
    c.onclick = (e) => { if (!e.target.closest("button")) aller(`#/livre/${encodeURIComponent(id)}/fiche`); };
    $(".b-dupliquer", c).onclick = async () => {
      try { const r = await API.post(`/api/livres/${id}/dupliquer`); toast("Copie créée.", "ok"); aller(`#/livre/${r.id}/fiche`); } catch (e) { erreur(e); }
    };
    $(".b-archiver", c).onclick = async () => {
      const ok = await confirmer("Archiver ce livre ?", `<p>« ${esc(c.dataset.titre)} » quittera la bibliothèque et rejoindra les livres archivés.</p><p>Rien n'est effacé : vous pourrez le restaurer à tout moment.</p>`, "Archiver");
      if (!ok) return;
      try { await API.post(`/api/livres/${id}/archiver`); toast("Livre archivé."); afficherBibliotheque(); } catch (e) { erreur(e); }
    };
  }
}

function carteLivre(l) {
  const couv = l.miniature
    ? `<img src="${esc(l.miniature)}" alt="" loading="lazy">`
    : `<div><div class="t">${esc(l.titre || "Sans titre")}</div><div class="a">${esc(l.auteur || "")}</div></div>`;
  return `<article class="livre-carte" data-id="${esc(l.id)}" data-titre="${esc(l.titre)}">
    <div class="livre-couv">${couv}</div>
    <div class="livre-infos">
      <div class="titre">${esc(l.titre || "Sans titre")}</div>
      <div class="meta">${esc(FORMATS[l.format] || l.format)} · ${l.langue === "en" ? "anglais" : "français"}<br>
      ${nb(l.mots)} mots · ${l.chapitres} chapitre${l.chapitres > 1 ? "s" : ""}${l.pages ? ` · ${l.pages} pages` : ""}</div>
      <div style="margin-top:6px"><span class="pastille ${l.etat === "pret" || l.etat === "publie" ? "ok" : "bleu"}">${esc(ETATS[l.etat] || l.etat)}</span></div>
    </div>
    <div class="livre-actions">
      <button class="btn petit b-dupliquer" type="button">Dupliquer</button>
      <button class="btn petit b-archiver" type="button">Archiver</button>
    </div></article>`;
}

async function nouveauLivre() {
  const html = `
    <label class="champ"><span>Titre du livre</span><input type="text" id="n-titre" placeholder="Le titre, vous pourrez le changer ensuite"></label>
    <label class="champ"><span>Auteur (nom imprimé sur le livre)</span><input type="text" id="n-auteur"></label>
    <span class="aide" style="margin-bottom:6px">Format du livre</span>
    <div class="choix">
      <label><input type="radio" name="n-format" value="6x9" checked><b>6 × 9 pouces</b><small>15,24 × 22,86 cm : le format roman le plus courant sur Amazon.</small></label>
      <label><input type="radio" name="n-format" value="170x244"><b>17 × 24,4 cm</b><small>Plus grand : essais, livres illustrés, beaux livres.</small></label>
    </div>
    <div class="grille2">
      <label class="champ"><span>Langue du livre</span><select id="n-langue"><option value="fr">Français</option><option value="en">Anglais</option></select></label>
      <label class="champ"><span>Papier (intérieur noir et blanc)</span><select id="n-papier"><option value="creme">Crème (roman)</option><option value="blanc">Blanc (illustrations)</option></select></label>
    </div>`;
  const v = await boite({
    titre: "Nouveau livre", html,
    boutons: [{ texte: "Annuler", valeur: null }, {
      texte: "Créer le livre", classe: "principal", valeur: "ok",
      avant: async (b) => {
        const titre = $("#n-titre", b).value.trim();
        if (!titre) { $("#n-titre", b).focus(); toast("Donnez au moins un titre.", "erreur"); return false; }
        try {
          const r = await API.post("/api/livres", {
            titre, auteur: $("#n-auteur", b).value.trim(), langue: $("#n-langue", b).value,
            papier: $("#n-papier", b).value, format: $("input[name=n-format]:checked", b).value,
          });
          nouveauLivre.id = r.id;
        } catch (e) { erreur(e); return false; }
      },
    }],
  });
  if (v === "ok" && nouveauLivre.id) aller(`#/livre/${nouveauLivre.id}/texte`);
}

async function voirArchives() {
  const { archives } = await API.get("/api/archives");
  const html = archives.length
    ? `<p>Ces livres ne sont plus dans la bibliothèque, mais rien n'a été effacé.</p>
       ${archives.map((a) => `<div class="sortie"><div class="tete"><span><b>${esc(a.titre)}</b><br><small class="aide">${esc(a.nom)}</small></span>
       <button class="btn petit b-restaurer" data-nom="${esc(a.nom)}" type="button">Restaurer</button></div></div>`).join("")}`
    : "<p>Aucun livre archivé.</p>";
  boite({
    titre: "Livres archivés", html,
    apres: (b, fermer) => {
      for (const el of $$(".b-restaurer", b)) {
        el.onclick = async () => {
          try { const r = await API.post(`/api/archives/${encodeURIComponent(el.dataset.nom)}/restaurer`); fermer(); toast("Livre restauré.", "ok"); aller(`#/livre/${r.id}/fiche`); } catch (e) { erreur(e); }
        };
      }
    },
  });
}

// --- Livre ----------------------------------------------------------------------------

async function chargerLivre(id) {
  const r = await API.get(`/api/livres/${encodeURIComponent(id)}`);
  E.livre = { id, fiche: r.fiche, texte: r.texte, plan: r.plan };
  E.apercu = null;
  E.apercuVersionTexte = -1;
  E.pageApercu = 1;
  E.sections = null;
  E.sectionCourante = 0;
}

async function afficherLivre(id, onglet, reste) {
  if (!E.livre || E.livre.id !== id) await chargerLivre(id);
  const f = E.livre.fiche;
  document.title = `${f.titre} · RAMI`;
  $("#fil").innerHTML = `<a href="#/">Mes livres</a> › ${esc(f.titre)}`;
  const v = $("#vue");
  v.innerHTML = `
    <div class="tete-livre">
      <h1 id="titre-livre">${esc(f.titre || "Sans titre")}</h1>
      <select id="etat-livre" style="width:auto">${Object.entries(ETATS).map(([k, t]) => `<option value="${k}" ${f.etat === k ? "selected" : ""}>${t}</option>`).join("")}</select>
      <span id="etat-sauvegarde" class="etat-sauvegarde">Tout est enregistré</span>
    </div>
    <nav class="onglets">${ONGLETS.map(([k, t], i) => `<a href="#/livre/${encodeURIComponent(id)}/${k}" class="${k === onglet ? "actif" : ""}"><span class="num">${i + 1}</span>${t}</a>`).join("")}</nav>
    <section id="contenu"></section>`;
  $("#etat-livre").onchange = (e) => sauverFiche({ etat: e.target.value });
  const vues = { fiche: ongletFiche, texte: ongletTexte, images: ongletImages, apercu: ongletApercu, couverture: ongletCouverture, fichiers: ongletFichiers, kdp: ongletKdp, guide: ongletGuide, prompts: ongletPrompts };
  await (vues[onglet] || ongletFiche)($("#contenu"), reste);
}

// --- Onglet Fiche ---------------------------------------------------------------------

function ongletFiche(el) {
  const f = E.livre.fiche;
  const o = f.options || {};
  el.innerHTML = `
  <div class="grille2">
    <div>
      <div class="carte"><h3>Le livre</h3>
        <label class="champ"><span>Titre</span><input type="text" data-c="titre" value="${esc(f.titre)}"></label>
        <label class="champ"><span>Sous-titre</span><input type="text" data-c="sous_titre" value="${esc(f.sous_titre)}" placeholder="Facultatif, par exemple « Roman »"></label>
        <label class="champ"><span>Auteur</span><input type="text" data-c="auteur" value="${esc(f.auteur)}"></label>
        <div class="grille2">
          <label class="champ"><span>Langue</span><select data-c="langue"><option value="fr" ${f.langue === "fr" ? "selected" : ""}>Français</option><option value="en" ${f.langue === "en" ? "selected" : ""}>Anglais</option></select>
            <small>Décide de la typographie (guillemets, espaces) et des mots imprimés (« Chapitre », « Table des matières »…).</small></label>
          <label class="champ"><span>Année</span><input type="number" data-c="annee" value="${esc(f.annee)}"></label>
        </div>
      </div>
      <div class="carte"><h3>Format et papier</h3>
        <div class="choix">
          <label><input type="radio" name="format" value="6x9" ${f.format === "6x9" ? "checked" : ""}><b>6 × 9 pouces</b><small>15,24 × 22,86 cm, le format roman.</small></label>
          <label><input type="radio" name="format" value="170x244" ${f.format === "170x244" ? "checked" : ""}><b>17 × 24,4 cm</b><small>Plus grand, pour essais et livres illustrés.</small></label>
        </div>
        <div class="choix">
          <label><input type="radio" name="papier" value="creme" ${f.papier === "creme" ? "checked" : ""}><b>Papier crème</b><small>Plus doux à lire, idéal pour un roman.</small></label>
          <label><input type="radio" name="papier" value="blanc" ${f.papier === "blanc" ? "checked" : ""}><b>Papier blanc</b><small>Meilleur pour les illustrations.</small></label>
        </div>
        <p class="aide">Intérieur toujours imprimé en noir et blanc : les illustrations en couleur sont converties en niveaux de gris.</p>
      </div>
      <div class="carte"><h3>Mise en page</h3>
        <div class="grille2">
          <label class="champ"><span>Table des matières</span><select data-o="sommaire">
            <option value="debut" ${o.sommaire === "debut" ? "selected" : ""}>Au début du livre</option>
            <option value="fin" ${o.sommaire === "fin" ? "selected" : ""}>À la fin du livre</option>
            <option value="aucun" ${o.sommaire === "aucun" ? "selected" : ""}>Pas de table</option></select></label>
          <label class="champ"><span>Détail de la table des matières</span><select data-o="sommaire_detail">
            <option value="chapitres" ${o.sommaire_detail !== "intertitres" ? "selected" : ""}>Parties et chapitres</option>
            <option value="intertitres" ${o.sommaire_detail === "intertitres" ? "selected" : ""}>Avec les intertitres (##)</option></select>
            <small>La table se fabrique toute seule, avec les vrais numéros de page.</small></label>
          <label class="champ"><span>Lignes qui commencent par « - »</span><select data-o="tirets">
            <option value="auto" ${!o.tirets || o.tirets === "auto" ? "selected" : ""}>Deviner (conseillé)</option>
            <option value="dialogue" ${o.tirets === "dialogue" ? "selected" : ""}>Toujours du dialogue (roman)</option>
            <option value="liste" ${o.tirets === "liste" ? "selected" : ""}>Toujours une liste à puces</option></select></label>
          <label class="champ"><span>Taille du texte</span><select data-o="taille_corps">
            <option value="">Automatique (conseillé)</option>
            ${[10, 10.5, 11, 11.5, 12, 12.5].map((t) => `<option value="${t}" ${Number(o.taille_corps) === t ? "selected" : ""}>${nb(t, 1)} pt</option>`).join("")}</select></label>
        </div>
        <div class="cases">
          <label><input type="checkbox" data-o="chapitre_recto" ${o.chapitre_recto !== false ? "checked" : ""}> Chaque chapitre commence sur une page de droite</label>
          <label><input type="checkbox" data-o="titres_courants" ${o.titres_courants !== false ? "checked" : ""}> Nom de l'auteur et titre en haut des pages</label>
          <label><input type="checkbox" data-o="cesure" ${o.cesure !== false ? "checked" : ""}> Couper les mots longs en fin de ligne (césure)</label>
        </div>
      </div>
    </div>
    <div>
      <div class="carte"><h3>Pages du début et de la fin</h3>
        <label class="champ"><span>Dédicace</span><textarea data-c="dedicace" rows="2" placeholder="Facultatif. Une page à part, en italique.">${esc(f.dedicace)}</textarea></label>
        <label class="champ"><span>ISBN</span><input type="text" data-c="isbn" value="${esc(f.isbn)}" placeholder="Facultatif : KDP en donne un gratuit"></label>
        <label class="champ"><span>Mentions de la page de copyright</span><textarea data-c="mentions" rows="2" placeholder="Facultatif, par exemple : Couverture : illustration de l'auteur.">${esc(f.mentions)}</textarea>
          <small>La page de copyright imprime déjà « © ${esc(f.annee)} ${esc(f.auteur)} », « Tous droits réservés » et l'ISBN.</small></label>
        <span class="aide">Page « À propos de l'auteur », à la fin du livre</span>
        <div class="choix" style="grid-template-columns:repeat(3,1fr)">
          <label><input type="radio" name="bio_source" value="commune" ${(o.bio_source || "commune") === "commune" ? "checked" : ""}><b>Ma biographie</b><small>La bio commune, en ${f.langue === "en" ? "anglais" : "français"} (<a href="#/auteur">la modifier</a>).</small></label>
          <label><input type="radio" name="bio_source" value="livre" ${o.bio_source === "livre" ? "checked" : ""}><b>Propre à ce livre</b><small>Un texte écrit ci-dessous.</small></label>
          <label><input type="radio" name="bio_source" value="aucune" ${o.bio_source === "aucune" ? "checked" : ""}><b>Aucune</b><small>Pas de page.</small></label>
        </div>
        <label class="champ" id="bio-propre" ${o.bio_source === "livre" ? "" : "hidden"}><span>Biographie pour ce livre</span><textarea data-c="bio" rows="4">${esc(f.bio)}</textarea></label>
        <label class="champ"><span>Du même auteur</span><textarea data-c="autres_titres" rows="3" placeholder="Facultatif. Un titre par ligne.">${esc(f.autres_titres)}</textarea></label>
      </div>
      <div class="carte"><h3>Pour la fiche Amazon</h3>
        <label class="champ"><span>Description du livre</span><textarea data-c="description" rows="6" placeholder="Le texte qui apparaîtra sur la page Amazon du livre.">${esc(f.description)}</textarea></label>
        <label class="champ"><span>Mots-clés (7 au plus, un par ligne)</span><textarea data-c="mots_cles" rows="4">${esc(f.mots_cles)}</textarea></label>
        <label class="champ"><span>Notes pour moi</span><textarea data-c="notes" rows="3" placeholder="Idées, choses à vérifier… jamais imprimé.">${esc(f.notes)}</textarea></label>
        ${E.reglages.ia ? `<button class="btn ia" id="b-ia-amazon" type="button">✦ Proposer description et mots-clés (DeepSeek)</button>` : `<p class="aide">Avec une clé DeepSeek (Réglages), RAMI peut proposer une description et des mots-clés.</p>`}
      </div>
    </div>
  </div>`;
  for (const i of $$("[data-c]", el)) {
    i.addEventListener("input", () => {
      const k = i.dataset.c;
      sauverFiche({ [k]: k === "annee" ? Number(i.value) || "" : i.value });
      if (k === "titre") { $("#titre-livre").textContent = i.value || "Sans titre"; }
    });
  }
  for (const i of $$("[data-o]", el)) {
    i.addEventListener("change", () => {
      const k = i.dataset.o;
      let val = i.type === "checkbox" ? i.checked : i.value;
      if (k === "taille_corps") val = val ? Number(val) : null;
      sauverFiche({ options: { [k]: val } });
    });
  }
  for (const r of $$("input[name=bio_source]", el)) r.addEventListener("change", () => { sauverFiche({ options: { bio_source: r.value } }); $("#bio-propre").hidden = r.value !== "livre"; });
  for (const r of $$("input[name=format], input[name=papier]", el)) {
    r.addEventListener("change", () => { sauverFiche({ [r.name]: r.value }); E.apercu = null; });
  }
  const b = $("#b-ia-amazon", el);
  if (b) b.onclick = () => iaAmazon(el);
}

async function iaAmazon(el) {
  await toutEnregistrer();
  const ok = await confirmer("Proposer une description Amazon", `<p>Le début du livre (environ 6 000 mots), le titre et la 4e de couverture seront envoyés à DeepSeek, qui proposera une description, 7 mots-clés et 3 catégories.</p><p>Rien ne sera remplacé sans votre accord.</p>`, "Envoyer à DeepSeek");
  if (!ok) return;
  toast("DeepSeek réfléchit… (environ 30 secondes)");
  try {
    const r = await API.post(`/api/livres/${E.livre.id}/ia/amazon`);
    const html = `<h3>Description</h3><p style="white-space:pre-wrap">${esc(r.description)}</p>
      <h3>Mots-clés</h3><ul>${(r.mots_cles || []).map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      <h3>Catégories suggérées</h3><ul>${(r.categories || []).map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      <p class="aide">Les catégories se choisissent dans KDP, à l'étape « Détails » : elles ne sont qu'une piste.</p>`;
    const v = await boite({ titre: "Proposition de DeepSeek", html, large: true, boutons: [{ texte: "Ne rien garder", valeur: null }, { texte: "Garder les mots-clés", valeur: "mots" }, { texte: "Garder tout", classe: "principal", valeur: "tout" }] });
    if (!v) return;
    const partiel = { mots_cles: (r.mots_cles || []).join("\n") };
    if (v === "tout") partiel.description = r.description;
    sauverFiche(partiel);
    ongletFiche(el);
    toast("Repris dans la fiche.", "ok");
  } catch (e) { erreur(e); }
}

// --- Onglet Texte : classeur à la Scrivener ---------------------------------------------
//
// Le livre reste UN texte (texte.md), seule source du moteur. L'interface le découpe en
// sections (début, parties, chapitres) pour qu'on travaille un chapitre à la fois, qu'on
// les réordonne au glisser-déposer et qu'on leur donne un résumé et un état, comme dans
// Scrivener. Résumé et état vivent dans le texte, en notes jamais imprimées, juste sous
// le titre : `%% résumé : …` et `%% état : …`. Ils suivent donc le chapitre partout.

const RE_J_CHAPITRE = /^#(?!#)\s*(.+?)\s*$/;
const RE_J_PARTIE = /^\[\[\s*partie\s*:\s*(.+?)\s*\]\]$/i;
const RE_J_SCENE = /^(#\s*){3,}$/;
const RE_J_RESUME = /^%%\s*résumé\s*:\s*(.*)$/i;
const RE_J_ETAT = /^%%\s*état\s*:\s*(.*)$/i;
const RE_J_INTER = /^(#{2,6})\s*(.+?)\s*$/;
const ETATS_CHAP = { "": "Sans état", "a ecrire": "À écrire", "premier jet": "Premier jet", "relecture": "En relecture", "definitif": "Définitif" };
const COULEUR_ETAT = { "": "#c9c3b6", "a ecrire": "#b42d2d", "premier jet": "#b4660e", "relecture": "#3b5bdb", "definitif": "#2f7d4f" };
const motsDe = (t) => (t.replace(/^%%.*$/gm, "").replace(/^\s*(#+|>|\[\[.*\]\]|[-*+•]|\d+[.)]|\|)\s*/gm, " ").match(/[\p{L}\p{N}’'-]+/gu) || []).length;

function estTete(ligne) {
  const s = ligne.trim();
  return RE_J_PARTIE.test(s) || (RE_J_CHAPITRE.test(s) && !RE_J_SCENE.test(s));
}

/** Texte complet -> sections { type, tete, etiquette, titre, resume, etat, corps, ligne, lignesCorps } */
function decouper(texte) {
  const lignes = texte.split("\n");
  const sections = [];
  let cur = null;
  const nouvelle = (k, l) => {
    const s = l === null ? "" : l.trim();
    const sec = { type: "debut", tete: null, etiquette: "", titre: "", resume: "", etat: "", corpsL: [], ligne: k + 1, lignesCorps: [] };
    if (l !== null) {
      const p = RE_J_PARTIE.exec(s);
      if (p) { sec.type = "partie"; sec.titre = p[1]; }
      else {
        sec.type = "chapitre";
        const t = RE_J_CHAPITRE.exec(s)[1];
        const i = t.indexOf("|");
        if (i >= 0) { sec.etiquette = t.slice(0, i).trim(); sec.titre = t.slice(i + 1).trim(); } else sec.titre = t;
      }
      sec.tete = l;
    }
    sections.push(sec);
    return sec;
  };
  lignes.forEach((l, k) => {
    if (estTete(l)) { cur = nouvelle(k, l); return; }
    if (!cur) cur = nouvelle(k, null);
    const s = l.trim();
    let m;
    if (cur.tete !== null && (m = RE_J_RESUME.exec(s))) { cur.resume = m[1]; return; }
    if (cur.tete !== null && (m = RE_J_ETAT.exec(s))) { cur.etat = m[1].trim().toLowerCase(); return; }
    cur.corpsL.push(l);
    cur.lignesCorps.push(k + 1);
  });
  for (const s of sections) {
    // la ligne vide qui suit le titre n'appartient pas au corps affiché
    while (s.tete !== null && s.corpsL.length && !s.corpsL[0].trim()) { s.corpsL.shift(); s.lignesCorps.shift(); }
    s.corps = s.corpsL.join("\n");
    delete s.corpsL;
    s.mots = motsDe(s.corps);
  }
  // pas de section « début » vide
  return sections.filter((s) => s.type !== "debut" || s.corps.trim());
}

function teteDe(s) {
  if (s.type === "partie") return `[[partie: ${s.titre || "Partie"}]]`;
  if (s.type === "chapitre") return `# ${s.etiquette ? `${s.etiquette} | ` : ""}${s.titre || "Sans titre"}`;
  return null;
}

function assembler(sections) {
  const blocs = sections.map((s) => {
    const l = [];
    if (s.type !== "debut") {
      l.push(teteDe(s));
      if (s.resume) l.push(`%% résumé : ${s.resume}`);
      if (s.etat) l.push(`%% état : ${s.etat}`);
      l.push("");
    }
    l.push(s.corps.replace(/\s+$/, ""));
    return l.join("\n");
  });
  return blocs.join("\n\n").replace(/\s+$/, "") + "\n";
}

function modeTexte() {
  try { return localStorage.getItem("rami.modeTexte") || "chapitre"; } catch (e) { return "chapitre"; }
}
function choisirModeTexte(m) {
  try { localStorage.setItem("rami.modeTexte", m); } catch (e) { /* stockage indisponible */ }
}

function ongletTexte(el, reste) {
  const mode = modeTexte();
  E.sections = decouper(E.livre.texte);
  if (E.sectionCourante == null || E.sectionCourante >= E.sections.length) E.sectionCourante = 0;
  const outils = `
      <div class="outils">
        <button class="btn principal" data-a="coller" type="button" title="Coller un texte depuis Word, ChatGPT, un mail…">Coller un texte…</button>
        <span class="sep"></span>
        <button class="btn" data-a="intertitre" type="button">## Intertitre</button>
        <button class="btn" data-a="scene" type="button" title="Saut de scène">* * *</button>
        <button class="btn" data-a="saut" type="button">Saut de page</button>
        <button class="btn" data-a="citation" type="button">Citation</button>
        <button class="btn" data-a="image" type="button">Image…</button>
        <span class="sep"></span>
        <button class="btn" data-a="italique" type="button" title="Ctrl+I"><i>I</i></button>
        <button class="btn" data-a="gras" type="button" title="Ctrl+B"><b>G</b></button>
        <span class="sep"></span>
        <button class="btn" data-a="typo" type="button" title="Guillemets, espaces, apostrophes, points de suspension">Typographie</button>
        <button class="btn" data-a="versions" type="button">Versions</button>
        <button class="btn" data-a="memo" type="button">Mémo</button>
        ${E.reglages.ia ? `<button class="btn ia" data-a="relire" type="button" title="Relecture orthographique par DeepSeek">✦ Relire</button>` : ""}
      </div>`;
  el.innerHTML = `
  <div class="vues-texte">
    <button class="btn ${mode === "chapitre" ? "actif" : ""}" data-mode="chapitre" type="button">Ce chapitre</button>
    <button class="btn ${mode === "livre" ? "actif" : ""}" data-mode="livre" type="button">Tout le livre</button>
    <button class="btn ${mode === "liege" ? "actif" : ""}" data-mode="liege" type="button">Tableau de liège</button>
  </div>
  <div class="atelier-texte ${mode === "liege" ? "sans-classeur" : ""}">
    ${mode === "liege" ? "" : `<aside class="plan classeur" id="plan"></aside>`}
    <div id="zone-texte"></div>
  </div>`;
  for (const b of $$("[data-mode]", el)) b.onclick = async () => { await toutEnregistrer(); choisirModeTexte(b.dataset.mode); ongletTexte(el); };
  const zone = $("#zone-texte");
  if (mode === "liege") { tableauLiege(zone, el); return; }
  if (mode === "livre" || !E.sections.length) {
    zone.innerHTML = outils + `<textarea id="editeur" class="editeur" spellcheck="true" lang="${E.livre.fiche.langue === "en" ? "en" : "fr"}" placeholder="Collez ou tapez votre texte ici.

Le plus simple : bouton « Coller un texte… », RAMI repère les chapitres (même ceux écrits par ChatGPT avec # et ##) et corrige la typographie."></textarea>`;
    const ed = $("#editeur");
    ed.value = E.livre.texte;
    ed.addEventListener("input", () => { E.livre.texte = ed.value; E.versionTexte++; envoyerTexte(); });
    brancherEditeur(el, ed);
  } else {
    const s = E.sections[E.sectionCourante];
    const fiche = s.type === "debut" ? `<div class="fiche-chapitre"><b>Début du livre</b> <span class="aide">Texte placé avant le premier chapitre (avant-propos, prologue sans titre…).</span></div>` : `
      <div class="fiche-chapitre">
        <div class="ligne-titre">
          ${s.type === "chapitre" ? `<input type="text" id="s-etiq" class="etiq" value="${esc(s.etiquette)}" placeholder="Étiquette (Chapitre 3)">` : `<span class="pastille bleu">Partie</span>`}
          <input type="text" id="s-titre" class="titre-sec" value="${esc(s.titre)}" placeholder="Titre">
          <select id="s-etat" style="width:auto">${Object.entries(ETATS_CHAP).map(([k, t]) => `<option value="${k}" ${s.etat === k ? "selected" : ""}>${t}</option>`).join("")}</select>
        </div>
        <textarea id="s-resume" rows="2" placeholder="Résumé du chapitre (pour vous, jamais imprimé) : ce qui s'y passe, ce qu'il doit faire comprendre…">${esc(s.resume)}</textarea>
        <div class="actions-sec">
          <button class="btn petit" id="s-scinder" type="button" title="Coupe ce chapitre en deux à l'endroit du curseur">Scinder au curseur</button>
          <button class="btn petit" id="s-fusion" type="button" ${E.sectionCourante >= E.sections.length - 1 ? "disabled" : ""}>Fusionner avec le suivant</button>
          <button class="btn petit danger" id="s-suppr" type="button">Supprimer</button>
          <span class="aide" id="s-mots">${nb(s.mots)} mots</span>
        </div>
      </div>`;
    zone.innerHTML = outils + fiche + `<textarea id="editeur" class="editeur chapitre" spellcheck="true" lang="${E.livre.fiche.langue === "en" ? "en" : "fr"}" placeholder="Le texte de ce chapitre."></textarea>`;
    const ed = $("#editeur");
    ed.value = s.corps;
    ed.addEventListener("input", () => {
      s.corps = ed.value;
      s.mots = motsDe(s.corps);
      if ($("#s-mots")) $("#s-mots").textContent = `${nb(s.mots)} mots`;
      majTexteDepuisSections();
      // Un titre de chapitre tapé ou collé dans le corps crée une nouvelle section.
      if (ed.value.split("\n").some(estTete)) { envoyerTexte.maintenant(); ongletTexte(el); return; }
      dessinerPlan(true);
    });
    brancherEditeur(el, ed);
    if (s.type !== "debut") brancherFicheChapitre(el, s);
  }
  dessinerPlan();
  if (reste && reste[0] === "ligne") setTimeout(() => allerLigne(Number(reste[1])), 60);
  else if (!E.livre.texte.trim()) setTimeout(() => actionTexte("coller"), 150);
}

function majTexteDepuisSections() {
  E.livre.texte = assembler(E.sections);
  E.versionTexte++;
  envoyerTexte();
}

function brancherEditeur(el, ed) {
  ed.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); envoyerTexte.maintenant(); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "i") { e.preventDefault(); entourer("*"); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") { e.preventDefault(); entourer("**"); }
  });
  for (const b of $$("[data-a]", el)) b.onclick = () => actionTexte(b.dataset.a);
}

function brancherFicheChapitre(el, s) {
  const maj = () => { majTexteDepuisSections(); dessinerPlan(true); };
  if ($("#s-etiq")) $("#s-etiq").oninput = (e) => { s.etiquette = e.target.value.replace(/\|/g, ""); maj(); };
  $("#s-titre").oninput = (e) => { s.titre = e.target.value.replace(/\|/g, ""); maj(); };
  $("#s-etat").onchange = (e) => { s.etat = e.target.value; maj(); };
  $("#s-resume").oninput = (e) => { s.resume = e.target.value.replace(/\n/g, " "); maj(); };
  $("#s-scinder").onclick = async () => {
    const ed = $("#editeur");
    const pos = ed.selectionStart;
    const nouveau = { type: "chapitre", tete: "", etiquette: "", titre: "Nouveau chapitre", resume: "", etat: "", corps: ed.value.slice(pos).replace(/^\s+/, ""), mots: 0 };
    s.corps = ed.value.slice(0, pos).replace(/\s+$/, "");
    E.sections.splice(E.sectionCourante + 1, 0, nouveau);
    E.sectionCourante += 1;
    E.livre.texte = assembler(E.sections);
    E.versionTexte++;
    await envoyerTexte.maintenant(true);
    ongletTexte(el);
    setTimeout(() => { $("#s-titre")?.select(); }, 50);
    toast("Chapitre scindé : donnez un titre au nouveau chapitre.", "ok");
  };
  $("#s-fusion").onclick = async () => {
    const suivant = E.sections[E.sectionCourante + 1];
    if (!suivant) return;
    const ok = await confirmer("Fusionner deux chapitres ?", `<p>« ${esc(suivant.titre || "Sans titre")} » sera ajouté à la fin de « ${esc(s.titre || "ce chapitre")} », et son titre disparaîtra.</p><p>Le texte d'avant est gardé dans « Versions ».</p>`, "Fusionner");
    if (!ok) return;
    s.corps = s.corps.replace(/\s+$/, "") + "\n\n" + suivant.corps;
    E.sections.splice(E.sectionCourante + 1, 1);
    E.livre.texte = assembler(E.sections);
    E.versionTexte++;
    await envoyerTexte.maintenant(true);
    ongletTexte(el);
  };
  $("#s-suppr").onclick = async () => {
    const ok = await confirmer("Supprimer ce chapitre ?", `<p>« ${esc(s.titre || "Sans titre")} » (${nb(s.mots)} mots) sera retiré du livre.</p><p>Une copie du livre entier est gardée dans « Versions » : vous pourrez le récupérer.</p>`, "Supprimer", "danger");
    if (!ok) return;
    E.sections.splice(E.sectionCourante, 1);
    E.sectionCourante = Math.max(0, E.sectionCourante - 1);
    E.livre.texte = assembler(E.sections);
    E.versionTexte++;
    await envoyerTexte.maintenant(true);
    ongletTexte(el);
    toast("Chapitre supprimé. Il reste récupérable dans « Versions ».");
  };
}

/** Classeur de gauche. `leger` : seulement les compteurs et les titres, sans tout redessiner. */
function dessinerPlan(leger = false) {
  const el = $("#plan");
  if (!el || !E.livre) return;
  // En mode chapitre, E.sections est la copie vivante qu'on édite : ne pas la recalculer.
  if (modeTexte() !== "chapitre" || !E.sections) E.sections = decouper(E.livre.texte);
  const total = E.sections.reduce((a, s) => a + s.mots, 0);
  const pagesEstimees = Math.round(total / (E.livre.fiche.format === "6x9" ? 280 : 360)) + 8;
  const enChapitre = modeTexte() === "chapitre";
  const items = E.sections.map((s, i) => {
    const libelle = s.type === "debut" ? "Début du livre" : s.type === "chapitre" ? [s.etiquette, s.titre].filter(Boolean).join(" · ") || "Sans titre" : s.titre;
    const actif = enChapitre && i === E.sectionCourante;
    const inters = actif ? decouperIntertitres(s.corps).map((t) => `<a href="#" class="intertitre" data-inter="${t.index}">${esc(t.titre)}${t.niveau === 2 ? ` <button class="mini" data-promo="${t.index}" type="button" title="En faire un chapitre">↑ chapitre</button>` : ""}</a>`).join("") : "";
    return `<div class="item ${s.type} ${actif ? "actif" : ""}" data-i="${i}" draggable="${s.type !== "debut"}">
      <span class="point" style="background:${COULEUR_ETAT[s.etat] || COULEUR_ETAT[""]}" title="${esc(ETATS_CHAP[s.etat] || s.etat)}"></span>
      <span class="lib">${esc(libelle)}</span><span class="mots">${nb(s.mots)}</span></div>${inters}`;
  }).join("");
  el.innerHTML = `<div class="tete-classeur"><h3>Classeur</h3>
      <span><button class="btn petit" id="c-plus-chap" type="button" title="Nouveau chapitre après celui-ci">+ Chapitre</button>
      <button class="btn petit" id="c-plus-partie" type="button" title="Nouvelle partie">+ Partie</button></span></div>
    ${items || `<p class="aide">Pas encore de chapitre : collez un texte, ou « + Chapitre ».</p>`}
    <div class="total">${nb(total)} mots · environ ${nb(pagesEstimees)} pages<br><span class="aide">Glissez un chapitre pour le déplacer.</span></div>`;
  for (const it of $$(".item", el)) {
    it.onclick = async (e) => {
      const i = Number(it.dataset.i);
      if (enChapitre) {
        await toutEnregistrer();
        E.sectionCourante = i;
        ongletTexte($("#contenu"));
      } else {
        allerLigne(E.sections[i].ligne);
      }
    };
    it.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/plain", it.dataset.i); it.classList.add("tire"); });
    it.addEventListener("dragend", () => it.classList.remove("tire"));
    it.addEventListener("dragover", (e) => { e.preventDefault(); it.classList.add("cible"); });
    it.addEventListener("dragleave", () => it.classList.remove("cible"));
    it.addEventListener("drop", (e) => { e.preventDefault(); it.classList.remove("cible"); deplacerSection(Number(e.dataTransfer.getData("text/plain")), Number(it.dataset.i)); });
  }
  for (const a of $$("a[data-inter]", el)) a.onclick = (e) => { e.preventDefault(); if (e.target.closest("[data-promo]")) return; allerIntertitre(Number(a.dataset.inter)); };
  for (const b of $$("[data-promo]", el)) b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); promouvoirIntertitre(Number(b.dataset.promo)); };
  $("#c-plus-chap").onclick = () => ajouterSection("chapitre");
  $("#c-plus-partie").onclick = () => ajouterSection("partie");
}

function decouperIntertitres(corps) {
  return corps.split("\n").map((l, index) => { const m = RE_J_INTER.exec(l.trim()); return m && !RE_J_SCENE.test(l.trim()) ? { index, niveau: Math.min(m[1].length, 3), titre: m[2] } : null; }).filter(Boolean);
}

async function ajouterSection(type) {
  await toutEnregistrer();
  E.sections = modeTexte() === "chapitre" ? E.sections : decouper(E.livre.texte);
  const n = E.sections.filter((s) => s.type === "chapitre").length + 1;
  const sec = { type, tete: "", etiquette: "", titre: type === "partie" ? "Nouvelle partie" : `Chapitre ${n}`, resume: "", etat: type === "chapitre" ? "a ecrire" : "", corps: "", mots: 0 };
  const ou = Math.min(E.sections.length, (E.sectionCourante ?? E.sections.length - 1) + 1);
  E.sections.splice(ou, 0, sec);
  E.sectionCourante = ou;
  E.livre.texte = assembler(E.sections);
  E.versionTexte++;
  await envoyerTexte.maintenant();
  choisirModeTexte("chapitre");
  ongletTexte($("#contenu"));
  setTimeout(() => $("#s-titre")?.select(), 50);
}

async function deplacerSection(de, vers) {
  if (de === vers || isNaN(de)) return;
  await toutEnregistrer();
  const secs = modeTexte() === "chapitre" ? E.sections : decouper(E.livre.texte);
  if (secs[de].type === "debut") return;
  // Une partie emporte ses chapitres jusqu'à la partie suivante.
  let n = 1;
  if (secs[de].type === "partie") while (de + n < secs.length && secs[de + n].type === "chapitre") n++;
  if (vers > de && vers < de + n) return;
  const courante = secs[E.sectionCourante];  // à relire avant de toucher au tableau
  const bloc = secs.splice(de, n);
  const cible = vers > de ? vers - n + 1 : vers;
  if (secs[cible - 1] === undefined && secs[0]?.type === "debut" && cible === 0) secs.splice(1, 0, ...bloc);
  else secs.splice(Math.max(secs[0]?.type === "debut" ? 1 : 0, cible), 0, ...bloc);
  E.sections = secs;
  E.sectionCourante = Math.max(0, secs.indexOf(courante));
  E.livre.texte = assembler(secs);
  E.versionTexte++;
  await envoyerTexte.maintenant(true);
  ongletTexte($("#contenu"));
  toast("Chapitre déplacé.", "ok");
}

async function promouvoirIntertitre(index) {
  const s = E.sections[E.sectionCourante];
  const lignes = s.corps.split("\n");
  lignes[index] = "# " + lignes[index].trim().replace(/^#+\s*/, "");
  s.corps = lignes.join("\n");
  E.livre.texte = assembler(E.sections);
  E.versionTexte++;
  await envoyerTexte.maintenant(true);
  E.sections = decouper(E.livre.texte);
  ongletTexte($("#contenu"));
  toast("L'intertitre est devenu un chapitre.", "ok");
}

function allerIntertitre(index) {
  const ed = $("#editeur");
  if (!ed) return;
  const pos = decalageLigne(ed.value, index + 1);
  defilerVers(ed, pos);
}

function tableauLiege(zone) {
  const secs = decouper(E.livre.texte).map((s, i) => ({ ...s, i }));
  zone.innerHTML = `<p class="aide">Une fiche par chapitre. Glissez les fiches pour réordonner le livre ; écrivez le résumé directement sur la fiche ; cliquez sur un titre pour ouvrir le chapitre.</p>
    <div class="liege">${secs.filter((s) => s.type !== "debut").map((s) => `
      <div class="fiche ${s.type}" draggable="true" data-i="${s.i}" style="border-top-color:${COULEUR_ETAT[s.etat] || COULEUR_ETAT[""]}">
        <a href="#" class="f-titre" data-i="${s.i}">${esc(s.type === "chapitre" ? [s.etiquette, s.titre].filter(Boolean).join(" · ") : "Partie · " + s.titre)}</a>
        <textarea class="f-resume" data-i="${s.i}" rows="5" placeholder="Résumé…">${esc(s.resume)}</textarea>
        <div class="f-pied"><select class="f-etat" data-i="${s.i}">${Object.entries(ETATS_CHAP).map(([k, t]) => `<option value="${k}" ${s.etat === k ? "selected" : ""}>${t}</option>`).join("")}</select><span class="aide">${nb(s.mots)} mots</span></div>
      </div>`).join("") || `<p class="aide">Pas encore de chapitre.</p>`}</div>`;
  E.sections = decouper(E.livre.texte);
  const maj = () => { E.livre.texte = assembler(E.sections); E.versionTexte++; envoyerTexte(); };
  for (const t of $$(".f-resume", zone)) t.oninput = () => { E.sections[Number(t.dataset.i)].resume = t.value.replace(/\n/g, " "); maj(); };
  for (const t of $$(".f-etat", zone)) t.onchange = () => { E.sections[Number(t.dataset.i)].etat = t.value; maj(); t.closest(".fiche").style.borderTopColor = COULEUR_ETAT[t.value]; };
  for (const a of $$(".f-titre", zone)) a.onclick = async (e) => { e.preventDefault(); await toutEnregistrer(); E.sectionCourante = Number(a.dataset.i); choisirModeTexte("chapitre"); ongletTexte($("#contenu")); };
  for (const f of $$(".fiche", zone)) {
    f.addEventListener("dragstart", (e) => { if (e.target.closest("textarea, select")) { e.preventDefault(); return; } e.dataTransfer.setData("text/plain", f.dataset.i); f.classList.add("tire"); });
    f.addEventListener("dragend", () => f.classList.remove("tire"));
    f.addEventListener("dragover", (e) => { e.preventDefault(); f.classList.add("cible"); });
    f.addEventListener("dragleave", () => f.classList.remove("cible"));
    f.addEventListener("drop", (e) => { e.preventDefault(); f.classList.remove("cible"); deplacerSection(Number(e.dataTransfer.getData("text/plain")), Number(f.dataset.i)); });
  }
}

function decalageLigne(texte, ligne) {
  let pos = 0;
  for (let i = 1; i < ligne; i++) {
    const n = texte.indexOf("\n", pos);
    if (n < 0) return texte.length;
    pos = n + 1;
  }
  return pos;
}

/** Fait défiler l'éditeur jusqu'à une position, en mesurant la hauteur réelle du texte qui précède. */
function defilerVers(ed, pos) {
  const fin = ed.value.indexOf("\n", pos);
  const miroir = document.createElement("div");
  const st = getComputedStyle(ed);
  for (const p of ["font", "lineHeight", "paddingLeft", "paddingRight", "paddingTop", "letterSpacing", "wordSpacing", "tabSize"]) miroir.style[p] = st[p];
  Object.assign(miroir.style, { position: "absolute", visibility: "hidden", whiteSpace: "pre-wrap", wordWrap: "break-word", boxSizing: "border-box", width: ed.clientWidth + "px", border: "0" });
  miroir.textContent = ed.value.slice(0, pos);
  document.body.appendChild(miroir);
  const haut = miroir.scrollHeight;
  miroir.remove();
  ed.focus({ preventScroll: true });
  ed.setSelectionRange(pos, fin < 0 ? ed.value.length : fin);
  ed.scrollTo({ top: Math.max(0, haut - 60), behavior: "smooth" });
  ed.scrollIntoView({ block: "nearest" });
}

/** Va à une ligne du texte complet (numéro venu de l'aperçu ou des contrôles). */
function allerLigne(ligne) {
  const ed = $("#editeur");
  if (!ed) return;
  if (modeTexte() !== "chapitre" || !E.sections?.length) { defilerVers(ed, decalageLigne(ed.value, ligne)); return; }
  let k = E.sections.findIndex((s, i) => s.ligne <= ligne && (i === E.sections.length - 1 || E.sections[i + 1].ligne > ligne));
  if (k < 0) k = 0;
  if (k !== E.sectionCourante) {
    E.sectionCourante = k;
    ongletTexte($("#contenu"), ["ligne", String(ligne)]);
    return;
  }
  const s = E.sections[k];
  const idx = (s.lignesCorps || []).findIndex((n) => n >= ligne);
  defilerVers(ed, decalageLigne(ed.value, Math.max(1, idx + 1)));
}

function insererBloc(texte) {
  const ed = $("#editeur");
  const debut = ed.selectionStart;
  const avant = ed.value.slice(0, debut);
  let bloc = texte;
  if (avant && !avant.endsWith("\n")) bloc = "\n" + bloc;
  if (!ed.value.slice(ed.selectionEnd).startsWith("\n")) bloc += "\n";
  ed.setRangeText(bloc, debut, ed.selectionEnd, "end");
  ed.dispatchEvent(new Event("input"));
  ed.focus();
}

function entourer(marque) {
  const ed = $("#editeur");
  const a = ed.selectionStart, b = ed.selectionEnd;
  if (a === b) { toast("Sélectionnez d'abord les mots à mettre en forme."); return; }
  const sel = ed.value.slice(a, b);
  ed.setRangeText(marque + sel + marque, a, b, "select");
  ed.dispatchEvent(new Event("input"));
  ed.focus();
}

async function actionTexte(a) {
  const ed = $("#editeur");
  const sel = ed.value.slice(ed.selectionStart, ed.selectionEnd).trim();
  switch (a) {
    case "chapitre": {
      const v = await boite({
        titre: "Nouveau chapitre",
        html: `<label class="champ"><span>Étiquette (facultatif)</span><input type="text" id="c-etiq" placeholder="Chapitre 3"></label>
               <label class="champ"><span>Titre du chapitre</span><input type="text" id="c-titre" value="${esc(sel)}" placeholder="Le retour"></label>
               <p class="aide">L'étiquette s'imprime en petites capitales au-dessus du titre. Un chapitre commence toujours sur une nouvelle page.</p>`,
        boutons: [{ texte: "Annuler", valeur: null }, { texte: "Insérer", classe: "principal", valeur: "ok", avant: (b) => { actionTexte.v = [$("#c-etiq", b).value.trim(), $("#c-titre", b).value.trim()]; } }],
      });
      if (v !== "ok") return;
      const [etiq, titre] = actionTexte.v;
      if (!etiq && !titre) return;
      insererBloc(`# ${etiq && titre ? `${etiq} | ${titre}` : etiq || titre}`);
      return;
    }
    case "intertitre": return insererBloc(`## ${sel || "Intertitre"}`);
    case "partie": return insererBloc(`[[partie: ${sel || "Première partie : Titre"}]]`);
    case "scene": return insererBloc("***");
    case "saut": return insererBloc("[[saut de page]]");
    case "citation": {
      const lignes = (sel || "Texte de la citation").split("\n").map((l) => "> " + l.replace(/^>\s?/, ""));
      const ed2 = $("#editeur");
      if (sel) { ed2.setRangeText(lignes.join("\n"), ed2.selectionStart, ed2.selectionEnd, "end"); ed2.dispatchEvent(new Event("input")); return; }
      return insererBloc(lignes.join("\n"));
    }
    case "italique": return entourer("*");
    case "gras": return entourer("**");
    case "image": return insererImage();
    case "coller": return collerTexte();
    case "typo": return corrigerTypo();
    case "versions": return voirVersions();
    case "memo": return boite({ titre: "Mémo du balisage", html: MEMO, large: true });
    case "relire": return relireIA();
  }
}

const MEMO = `<div class="memo"><p>Le texte s'écrit comme un texte normal : <b>une ligne = un paragraphe</b>. Quelques signes en début de ligne suffisent pour le reste :</p>
<table>
<tr><td># Le retour</td><td>Nouveau chapitre, toujours sur une nouvelle page.</td></tr>
<tr><td># Chapitre 3 | Le retour</td><td>Chapitre avec une étiquette (« CHAPITRE 3 » en petit) au-dessus du titre.</td></tr>
<tr><td>## La nuit</td><td>Intertitre à l'intérieur d'un chapitre.</td></tr>
<tr><td>[[partie: Première partie]]</td><td>Page de partie, seule sur sa page de droite.</td></tr>
<tr><td>***</td><td>Saut de scène (trois astérisques centrés).</td></tr>
<tr><td>[[saut de page]]</td><td>Le texte reprend en haut de la page suivante.</td></tr>
<tr><td>[[image: carte.jpg | pleine | Légende]]</td><td>Illustration : <code>pleine</code> (largeur du texte), <code>demi</code> (moitié) ou <code>page</code> (page entière). Utilisez plutôt le bouton « Image… ».</td></tr>
<tr><td>&gt; Une citation</td><td>Paragraphe en retrait et en italique (épigraphe, lettre, poème).</td></tr>
<tr><td>*italique*</td><td>Mots en <i>italique</i> (ou sélection + Ctrl+I).</td></tr>
<tr><td>**gras**</td><td>Mots en <b>gras</b> (ou sélection + Ctrl+B).</td></tr>
<tr><td>### Sous-titre</td><td>Sous-titre en italique (troisième niveau).</td></tr>
<tr><td>- un point</td><td>Liste à puces (une ligne par point ; deux espaces devant pour un sous-point). Dans un roman, une suite de répliques « - Bonjour, dit-il. » reste du dialogue.</td></tr>
<tr><td>1. un point</td><td>Liste numérotée.</td></tr>
<tr><td>| a | b |</td><td>Tableau (une ligne par rangée ; la ligne <code>|---|---|</code> sous la première en fait un en-tête).</td></tr>
<tr><td>---</td><td>Saut de scène, comme <code>***</code>.</td></tr>
<tr><td>%% à vérifier</td><td>Note pour vous, jamais imprimée.</td></tr>
</table>
<p class="aide">Tout le Markdown écrit par ChatGPT ou Claude (titres #, ##, gras, italique, listes, tableaux) est compris tel quel ; les liens et le code deviennent du texte simple, les émojis sont retirés. Les lignes vides ne comptent pas. Le titre, la page de copyright, la dédicace et la table des matières sont ajoutés automatiquement à partir de la Fiche.</p></div>`;

async function collerTexte() {
  await toutEnregistrer();
  const vide = !E.livre.texte.trim();
  const html = `
    <label class="champ"><span>Collez votre texte ici (Ctrl+V)</span><textarea id="k-texte" rows="12" style="font:16px/1.5 var(--serif)" placeholder="Copiez votre texte dans Word, LibreOffice ou un mail, puis collez-le ici."></textarea></label>
    <div class="cases">
      <label><input type="checkbox" id="k-chap" checked> <span>Repérer les chapitres <small class="aide">« Chapitre 1 », « CHAPITRE II », « Prologue », « Épilogue », « Partie 1 »… deviennent des titres.</small></span></label>
      <label><input type="checkbox" id="k-typo" checked> <span>Corriger la typographie <small class="aide">${E.livre.fiche.langue === "en" ? "Guillemets “ ”, apostrophes ’, points de suspension…" : "Guillemets « », espaces avant : ; ! ?, apostrophes ’, points de suspension…"}</small></span></label>
      <label><input type="checkbox" id="k-recoller"> <span>Recoller les lignes coupées <small class="aide">À cocher si le texte vient d'un PDF ou d'un mail, où chaque ligne est coupée au milieu des phrases.</small></span></label>
    </div>
    ${vide ? "" : `<div class="choix"><label><input type="radio" name="k-ou" value="fin" checked><b>Ajouter à la fin</b><small>Le texte actuel est gardé.</small></label>
      <label><input type="radio" name="k-ou" value="remplacer"><b>Remplacer tout le texte</b><small>L'ancien reste dans « Versions ».</small></label></div>`}`;
  const v = await boite({
    titre: "Coller un texte", html, large: true,
    boutons: [{ texte: "Annuler", valeur: null }, {
      texte: "Mettre en forme et insérer", classe: "principal", valeur: "ok",
      avant: async (b) => {
        const brut = $("#k-texte", b).value;
        if (!brut.trim()) { toast("Collez d'abord un texte.", "erreur"); return false; }
        try {
          collerTexte.r = await API.post("/api/nettoyer", { texte: brut, langue: E.livre.fiche.langue, chapitres: $("#k-chap", b).checked, typographie: $("#k-typo", b).checked, recoller: $("#k-recoller", b).checked });
          collerTexte.ou = vide ? "remplacer" : $("input[name=k-ou]:checked", b).value;
        } catch (e) { erreur(e); return false; }
      },
    }],
  });
  if (v !== "ok") return;
  const { texte, rapport } = collerTexte.r;
  const avant = decouper(E.livre.texte).length;
  if (collerTexte.ou === "remplacer") {
    E.livre.texte = texte;
    E.sectionCourante = 0;
  } else {
    E.livre.texte = E.livre.texte.replace(/\s*$/, "") + "\n\n" + texte;
    E.sectionCourante = avant;  // le premier chapitre collé
  }
  E.versionTexte++;
  // copie forcée : l'ancien texte reste dans « Versions »
  await envoyerTexte.maintenant(!vide);
  E.sections = null;
  ongletTexte($("#contenu"));
  const ch = rapport.chapitres || [];
  boite({
    titre: "Texte inséré",
    html: `<ul>
      <li><b>${ch.length}</b> titre${ch.length > 1 ? "s" : ""} de chapitre ou de partie repéré${ch.length > 1 ? "s" : ""}${ch.length ? ` : ${ch.slice(0, 8).map(esc).join(", ")}${ch.length > 8 ? "…" : ""}` : ""}.</li>
      <li><b>${rapport.corrections_typo}</b> ligne${rapport.corrections_typo > 1 ? "s" : ""} corrigée${rapport.corrections_typo > 1 ? "s" : ""} en typographie.</li>
      ${rapport.titres_decales ? `<li>Les titres <code>##</code> sont devenus des chapitres ; le titre général « ${esc(rapport.titre_general)} » est gardé en note (non imprimé).</li>` : ""}
      ${rapport.emojis ? `<li><b>${rapport.emojis}</b> émoji(s) retiré(s) : aucune police de livre ne les imprime.</li>` : ""}
      ${rapport.lignes_recollees ? `<li><b>${rapport.lignes_recollees}</b> ligne(s) recollée(s).</li>` : ""}</ul>
      <p>Vérifiez le classeur à gauche : un intertitre qui devrait être un chapitre se transforme avec « ↑ chapitre » ; un chapitre en trop se fusionne avec le précédent.</p>
      <p>Ensuite : onglet <b>Aperçu</b> pour voir le livre.</p>`,
  });
}

async function corrigerTypo() {
  const ed = $("#editeur");
  const avant = ed.value;
  try {
    const r = await API.post("/api/nettoyer", { texte: avant, langue: E.livre.fiche.langue, chapitres: false, typographie: true, recoller: false });
    if (r.texte.trim() === avant.trim()) { toast("Rien à corriger : la typographie est déjà propre.", "ok"); return; }
    ed.value = r.texte;
    ed.dispatchEvent(new Event("input"));
    toast(`${r.rapport.corrections_typo} ligne(s) corrigée(s).`, "ok", { texte: "Annuler", faire: () => { ed.value = avant; ed.dispatchEvent(new Event("input")); } });
  } catch (e) { erreur(e); }
}

async function voirVersions() {
  await toutEnregistrer();
  const { versions } = await API.get(`/api/livres/${E.livre.id}/historique`);
  const html = versions.length
    ? `<p>RAMI garde une copie du texte toutes les 10 minutes de travail. Restaurer une version garde aussi le texte actuel parmi les versions.</p>
       ${versions.map((v) => `<div class="sortie"><div class="tete"><span><b>${esc(v.date)}</b> <small class="aide">${nb(v.taille / 1024, 0)} Ko</small></span>
       <span><button class="btn petit b-voir" data-n="${esc(v.nom)}" type="button">Lire</button> <button class="btn petit b-rest" data-n="${esc(v.nom)}" type="button">Restaurer</button></span></div></div>`).join("")}`
    : "<p>Pas encore de version enregistrée : la première copie est faite après quelques minutes de travail.</p>";
  boite({
    titre: "Versions du texte", html, large: true,
    apres: (b, fermer) => {
      for (const el of $$(".b-voir", b)) el.onclick = async () => {
        const r = await API.get(`/api/livres/${E.livre.id}/historique/${encodeURIComponent(el.dataset.n)}`);
        fermer();
        boite({ titre: "Version du " + el.closest(".sortie").querySelector("b").textContent, html: `<pre style="white-space:pre-wrap;font:15px/1.5 var(--serif);max-height:60vh;overflow:auto">${esc(r.texte)}</pre>`, large: true });
      };
      for (const el of $$(".b-rest", b)) el.onclick = async () => {
        try {
          const r = await API.get(`/api/livres/${E.livre.id}/historique/${encodeURIComponent(el.dataset.n)}`);
          await API.post(`/api/livres/${E.livre.id}/texte`, { texte: E.livre.texte, forcer_copie: true });
          E.livre.texte = r.texte;
          const p = await API.post(`/api/livres/${E.livre.id}/texte`, { texte: r.texte, forcer_copie: true });
          E.livre.plan = p.plan;
          E.versionTexte++;
          fermer();
          E.sections = null;
          E.sectionCourante = 0;
          if ($("#editeur")) ongletTexte($("#contenu"));
          toast("Version restaurée. Le texte précédent est gardé dans les versions.", "ok");
        } catch (e) { erreur(e); }
      };
    },
  });
}

async function insererImage(preselection) {
  let { images } = await API.get(`/api/livres/${E.livre.id}/images`);
  const rendre = (b) => {
    $(".choix-images", b).innerHTML = images.length
      ? images.map((i) => `<label><input type="radio" name="i-nom" value="${esc(i.nom)}" ${i.nom === preselection ? "checked" : ""}><div class="img" style="background-image:url('${esc(i.url)}')"></div>${esc(i.nom)}</label>`).join("")
      : `<p class="aide">Aucune image pour l'instant : ajoutez-en une.</p>`;
    for (const r of $$("input[name=i-nom]", b)) r.onchange = () => majDpi(b);
    majDpi(b);
  };
  const majDpi = (b) => {
    const nom = $("input[name=i-nom]:checked", b)?.value;
    const img = images.find((i) => i.nom === nom);
    for (const t of ["pleine", "demi", "page"]) {
      const s = $(`[data-dpi=${t}]`, b);
      s.innerHTML = img ? pastilleDpi(img.dpi[t]) : "";
    }
  };
  const v = await boite({
    titre: "Insérer une illustration", large: true,
    html: `<div class="choix-images"></div>
      <p><button class="btn" id="i-ajout" type="button">+ Ajouter une image depuis l'ordinateur</button></p>
      <span class="aide">Taille dans la page</span>
      <div class="choix" style="grid-template-columns:repeat(3,1fr)">
        <label><input type="radio" name="i-taille" value="pleine" checked><b>Pleine largeur</b> <span data-dpi="pleine"></span><small>Toute la largeur du texte.</small></label>
        <label><input type="radio" name="i-taille" value="demi"><b>Demi-largeur</b> <span data-dpi="demi"></span><small>Centrée, la moitié de la largeur.</small></label>
        <label><input type="radio" name="i-taille" value="page"><b>Page entière</b> <span data-dpi="page"></span><small>Seule sur sa page.</small></label>
      </div>
      <label class="champ"><span>Légende (facultatif)</span><input type="text" id="i-legende" placeholder="S'imprime en italique sous l'image"></label>
      <p class="aide">Vert : net. Orange : correct. Rouge : l'image sera floue à cette taille, choisissez plus petit ou une image plus grande.</p>`,
    apres: (b) => {
      rendre(b);
      $("#i-ajout", b).onclick = async () => {
        const fichiers = await choisirFichiers(true);
        for (const f of fichiers) {
          try { const r = await API.envoyer(`/api/livres/${E.livre.id}/images`, f); images = r.images; preselection = r.nom; } catch (e) { erreur(e); }
        }
        rendre(b);
      };
    },
    boutons: [{ texte: "Annuler", valeur: null }, {
      texte: "Insérer", classe: "principal", valeur: "ok",
      avant: (b) => {
        const nom = $("input[name=i-nom]:checked", b)?.value;
        if (!nom) { toast("Choisissez une image.", "erreur"); return false; }
        insererImage.v = { nom, taille: $("input[name=i-taille]:checked", b).value, legende: $("#i-legende", b).value.trim() };
      },
    }],
  });
  if (v !== "ok") return;
  const { nom, taille, legende } = insererImage.v;
  if (!$("#editeur")) { aller(`#/livre/${E.livre.id}/texte`); await pause(300); }
  insererBloc(`[[image: ${nom} | ${taille}${legende ? " | " + legende : ""}]]`);
}

async function relireIA() {
  const ed = $("#editeur");
  await toutEnregistrer();
  let debut = ed.selectionStart, fin = ed.selectionEnd;
  let quoi = "la sélection";
  if (fin - debut < 20) {
    // Chapitre où se trouve le curseur
    const texte = ed.value;
    const avant = texte.lastIndexOf("\n# ", debut);
    debut = texte.startsWith("# ") && avant < 0 ? 0 : avant < 0 ? 0 : avant + 1;
    const apres = texte.indexOf("\n# ", debut + 2);
    fin = apres < 0 ? texte.length : apres;
    quoi = "le chapitre où se trouve le curseur";
  }
  const morceau = ed.value.slice(debut, fin);
  const mots = morceau.split(/\s+/).filter(Boolean).length;
  const ok = await confirmer("Relecture par DeepSeek", `<p>DeepSeek va relire ${quoi} (${nb(mots)} mots) : orthographe, grammaire, accords, ponctuation. Il ne touche pas au style.</p><p>Ce texte sera envoyé à DeepSeek. Vous choisirez ensuite chaque correction une par une.</p>`, "Envoyer à DeepSeek");
  if (!ok) return;
  toast("Relecture en cours… (une minute environ pour un chapitre)");
  try {
    const { corrections } = await API.post("/api/ia/relire", { texte: morceau, langue: E.livre.fiche.langue });
    if (!corrections.length) { toast("Aucune faute trouvée.", "ok"); return; }
    const html = `<p>${corrections.length} correction(s) proposée(s). Décochez celles que vous refusez.</p>
      ${corrections.map((c, i) => `<label class="correction"><input type="checkbox" data-i="${i}" checked><span><del>${esc(c.avant)}</del> → <ins>${esc(c.apres)}</ins><br><span class="raison">${esc(c.raison)}</span></span></label>`).join("")}`;
    const v = await boite({ titre: "Corrections proposées", html, large: true, boutons: [{ texte: "Annuler", valeur: null }, { texte: "Appliquer les corrections cochées", classe: "principal", valeur: "ok", avant: (b) => { relireIA.choix = $$("input[data-i]:checked", b).map((x) => corrections[Number(x.dataset.i)]); } }] });
    if (v !== "ok") return;
    let nouveau = ed.value.slice(debut, fin);
    let appliquees = 0;
    for (const c of relireIA.choix) {
      const k = nouveau.indexOf(c.avant);
      if (k >= 0) { nouveau = nouveau.slice(0, k) + c.apres + nouveau.slice(k + c.avant.length); appliquees++; }
    }
    const ancien = ed.value;
    ed.setRangeText(nouveau, debut, fin, "preserve");
    ed.dispatchEvent(new Event("input"));
    toast(`${appliquees} correction(s) appliquée(s).`, "ok", { texte: "Annuler", faire: () => { ed.value = ancien; ed.dispatchEvent(new Event("input")); } });
  } catch (e) { erreur(e); }
}

// --- Onglet Illustrations ---------------------------------------------------------------

async function ongletImages(el) {
  const f = E.livre.fiche;
  const g = await API.get(`/api/gabarits?format=${f.format}&papier=${f.papier}&pages=${f.pages || 200}`);
  const { images } = await API.get(`/api/livres/${E.livre.id}/images`);
  el.innerHTML = `
    <div class="grille2">
      <div class="carte"><h3>Tailles conseillées pour ce livre (${esc(FORMATS[f.format])})</h3>
        <table class="chiffres">
          <tr><td>Image pleine largeur</td><td>${nb(g.images.pleine.largeur_px)} px de large au moins</td></tr>
          <tr><td>Image demi-largeur</td><td>${nb(g.images.demi.largeur_px)} px de large au moins</td></tr>
          <tr><td>Image page entière</td><td>${nb(g.images.page.largeur_px)} × ${nb(g.images.page.hauteur_px)} px</td></tr>
          <tr><td>Résolution d'impression</td><td>300 dpi</td></tr>
        </table>
        <p class="aide">Formats acceptés : JPG, PNG, TIFF, WEBP. L'intérieur est imprimé en noir et blanc : les images en couleur sont converties en niveaux de gris (l'aperçu les montre déjà ainsi). Dessins au trait, photos contrastées et gravures rendent le mieux.</p>
      </div>
      <div class="carte"><h3>Ajouter des illustrations</h3>
        <div class="depot" id="depot">Glissez vos images ici<br>ou cliquez pour les choisir</div>
        <p class="aide">Les fichiers sont copiés dans le dossier du livre, jamais modifiés. Pour en placer une dans le texte : bouton « Insérer » sous l'image, ou bouton « Image… » de l'onglet Texte.</p>
      </div>
    </div>
    <div class="galerie">${images.map((i) => `
      <div class="vignette"><div class="img" style="background-image:url('${esc(i.url)}')"></div>
        <div class="corps"><div class="nomf">${esc(i.nom)}</div>
        <div class="aide">${nb(i.px[0])} × ${nb(i.px[1])} px ${i.couleur ? "· couleur, imprimée en gris" : "· niveaux de gris"}</div>
        <div class="dpis"><span class="aide">Pleine :</span> ${pastilleDpi(i.dpi.pleine)} <span class="aide">Demi :</span> ${pastilleDpi(i.dpi.demi)} <span class="aide">Page :</span> ${pastilleDpi(i.dpi.page)}</div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px">
          <span class="pastille ${i.utilisee ? "ok" : ""}">${i.utilisee ? `dans le texte${i.utilisee > 1 ? ` (${i.utilisee}×)` : ""}` : "pas encore placée"}</span>
          <button class="btn petit b-inserer" data-n="${esc(i.nom)}" type="button">Insérer</button></div>
        </div></div>`).join("")}</div>`;
  const depot = $("#depot");
  const envoyer = async (fichiers) => {
    for (const fi of fichiers) {
      try { await API.envoyer(`/api/livres/${E.livre.id}/images`, fi); } catch (e) { erreur(e); }
    }
    toast(`${fichiers.length} image(s) ajoutée(s).`, "ok");
    ongletImages(el);
  };
  zoneDepot(depot, envoyer);
  depot.onclick = async () => { const fi = await choisirFichiers(true); if (fi.length) envoyer(fi); };
  for (const b of $$(".b-inserer", el)) b.onclick = async () => {
    aller(`#/livre/${encodeURIComponent(E.livre.id)}/texte`);
    await pause(300);
    toast("Placez le curseur où l'image doit aller, puis choisissez sa taille.");
    insererImage(b.dataset.n);
  };
}

// --- Onglet Aperçu ----------------------------------------------------------------------

async function ongletApercu(el) {
  el.innerHTML = `<div class="carte" style="text-align:center"><span class="attente"></span> Mise en page du livre…</div>`;
  await toutEnregistrer();
  if (!E.apercu || E.apercuVersionTexte !== E.versionTexte || E.apercu.fiche !== JSON.stringify(E.livre.fiche)) {
    try {
      E.apercu = await API.post(`/api/livres/${E.livre.id}/apercu`);
      E.apercu.fiche = JSON.stringify(E.livre.fiche);
      E.apercuVersionTexte = E.versionTexte;
      E.livre.fiche.pages = E.apercu.pages;
    } catch (e) { el.innerHTML = ""; erreur(e); return; }
  }
  const a = E.apercu;
  const fmt = E.livre.fiche.format === "6x9" ? [152.4, 228.6] : [170, 244];
  const alertes = a.alertes.length
    ? `<ul class="alertes">${a.alertes.map((x) => `<li class="${x.niveau}">${esc(x.message)} · <a href="#/livre/${encodeURIComponent(E.livre.id)}/texte/ligne/${x.ligne}">voir dans le texte</a></li>`).join("")}</ul>`
    : `<ul class="alertes"><li class="ok">Aucun problème détecté dans la mise en page.</li></ul>`;
  el.innerHTML = `
    <div class="apercu-barre">
      <button class="btn" id="a-prec" type="button">‹ Précédent</button>
      <input type="range" id="a-curseur" min="1" max="${a.pages}" value="${E.pageApercu}">
      <button class="btn" id="a-suiv" type="button">Suivant ›</button>
      <span id="a-num" style="min-width:110px"></span>
      <select id="a-chap" style="width:auto;max-width:260px"><option value="">Aller au chapitre…</option>${a.chapitres.filter((c) => c.type !== "intertitre").map((c) => `<option value="${c.page}">${esc(c.libelle)} (p. ${c.page})</option>`).join("")}</select>
      <select id="a-mode" style="width:auto"><option value="double" ${E.modeApercu === "double" ? "selected" : ""}>Double page</option><option value="simple" ${E.modeApercu === "simple" ? "selected" : ""}>Une page</option><option value="toutes" ${E.modeApercu === "toutes" ? "selected" : ""}>Toutes les pages</option></select>
      <button class="btn" id="a-maj" type="button">Mettre à jour</button>
      <a class="btn" href="/api/livres/${encodeURIComponent(E.livre.id)}/apercu/manuscrit.pdf?v=${a.version}" target="_blank" rel="noopener">Ouvrir le PDF</a>
    </div>
    <div class="liseuse" id="liseuse"></div>
    <div class="grille2" style="margin-top:18px">
      <div class="carte"><h3>${a.pages} pages</h3>
        <p>Format ${esc(FORMATS[E.livre.fiche.format])}, marge intérieure ${nb(a.gouttiere, 1)} mm (KDP exige ${nb(a.gouttiere_kdp ?? 0, 1)} mm pour ce nombre de pages).</p>
        <p class="aide">Utilisez les flèches ← → du clavier pour tourner les pages. Ceci est un brouillon : les fichiers à envoyer à KDP se fabriquent dans l'onglet « Fichiers KDP ».</p></div>
      <div class="carte"><h3>Points à vérifier</h3>${alertes}</div>
    </div>`;
  const ratio = fmt[1] / fmt[0];
  const afficher = () => {
    const p = Math.min(Math.max(1, E.pageApercu), a.pages);
    if (E.modeApercu === "toutes") {
      // Planche de tout le livre : miniatures chargées au fil du défilement, clic = ouvrir la double page.
      const lis = $("#liseuse");
      lis.className = "liseuse planche-livre";
      const cases = [];
      for (let n = 1; n <= a.pages; n++) {
        cases.push(`<a href="#" class="mini-page ${n % 2 ? "recto" : "verso"}" data-n="${n}" style="aspect-ratio:${fmt[0]}/${fmt[1]}"><img loading="lazy" alt="Page ${n}" src="/api/livres/${encodeURIComponent(E.livre.id)}/apercu/page/${n}.png?v=${a.version}&dpi=40"><span>${n}</span></a>`);
      }
      // page 1 seule à droite, comme dans un livre ouvert
      lis.innerHTML = `<a class="mini-page vide" style="aspect-ratio:${fmt[0]}/${fmt[1]}"></a>` + cases.join("");
      for (const m of $$(".mini-page[data-n]", lis)) m.onclick = (e) => { e.preventDefault(); E.pageApercu = Number(m.dataset.n); E.modeApercu = "double"; $("#a-mode").value = "double"; afficher(); };
      $("#a-num").textContent = `${a.pages} pages`;
      return;
    }
    $("#liseuse").className = "liseuse";
    let pages;
    if (E.modeApercu === "simple") pages = [p];
    else if (p === 1) pages = [null, 1];
    else { const g = p % 2 === 0 ? p : p - 1; pages = [g, g + 1 <= a.pages ? g + 1 : null]; }
    const lis = $("#liseuse");
    const hauteur = Math.max(360, Math.min(window.innerHeight - 330, 900));
    const largeur = hauteur / ratio;
    const dpi = Math.min(150, Math.round(hauteur / (fmt[1] / 25.4) * (window.devicePixelRatio || 1)));
    lis.innerHTML = pages.map((n) => n ? `<div class="page" style="width:${largeur}px;height:${hauteur}px"><img alt="Page ${n}" src="/api/livres/${encodeURIComponent(E.livre.id)}/apercu/page/${n}.png?v=${a.version}&dpi=${dpi}"><div class="num">${n}</div></div>` : `<div class="page vide" style="width:${largeur}px;height:${hauteur}px"></div>`).join("");
    $("#a-num").textContent = pages.filter(Boolean).length > 1 ? `pages ${pages.filter(Boolean).join("-")} / ${a.pages}` : `page ${pages.filter(Boolean)[0]} / ${a.pages}`;
    $("#a-curseur").value = p;
  };
  const pas = () => (E.modeApercu === "simple" ? 1 : 2);
  $("#a-prec").onclick = () => { E.pageApercu = Math.max(1, E.pageApercu - pas()); afficher(); };
  $("#a-suiv").onclick = () => { E.pageApercu = Math.min(a.pages, E.pageApercu + pas()); afficher(); };
  $("#a-curseur").oninput = (e) => { E.pageApercu = Number(e.target.value); afficher(); };
  $("#a-chap").onchange = (e) => { if (e.target.value) { E.pageApercu = Number(e.target.value); afficher(); } };
  $("#a-mode").onchange = (e) => { E.modeApercu = e.target.value; afficher(); };
  $("#a-maj").onclick = () => { E.apercu = null; ongletApercu(el); };
  document.onkeydown = (e) => {
    if (!$("#liseuse") || e.target.closest("input, textarea, select")) return;
    if (e.key === "ArrowRight") $("#a-suiv").click();
    if (e.key === "ArrowLeft") $("#a-prec").click();
  };
  afficher();
}

// --- Onglet Couverture -----------------------------------------------------------------

async function ongletCouverture(el) {
  const f = E.livre.fiche;
  const c = f.couverture;
  const g = await API.get(`/api/gabarits?format=${f.format}&papier=${f.papier}&pages=${f.pages || 200}`);
  const cv = g.couverture;
  const planche = c.mode === "planche";
  el.innerHTML = `
  <div class="atelier-couv">
    <div>
      <div class="carte"><h3>Les chiffres de votre couverture</h3>
        ${f.pages ? "" : `<p class="pastille orange" style="white-space:normal">Nombre de pages encore inconnu : ouvrez l'onglet Aperçu une fois, les chiffres ci-dessous seront exacts.</p>`}
        <table class="chiffres">
          <tr><td>Nombre de pages</td><td>${f.pages || "inconnu (200 supposé)"}</td></tr>
          <tr><td>Épaisseur de la tranche</td><td>${mm(cv.tranche_mm)}</td></tr>
          <tr><td>Image de 1re (fond perdu compris)</td><td>${nb(cv.premiere_px[0])} × ${nb(cv.premiere_px[1])} px</td></tr>
          <tr><td>Planche entière (4e + tranche + 1re)</td><td>${nb(cv.largeur_px)} × ${nb(cv.hauteur_px)} px</td></tr>
          <tr><td>Soit</td><td>${mm(cv.largeur_mm)} × ${mm(cv.hauteur_mm)}</td></tr>
          <tr><td>Texte sur la tranche</td><td>${cv.texte_tranche ? "oui (80 pages ou plus)" : "non, moins de 80 pages"}</td></tr>
          <tr><td>Couverture ebook</td><td>1 600 × 2 560 px</td></tr>
        </table>
        <p class="aide">Tout à 300 dpi. Le fond perdu (3,2 mm) est coupé à l'impression : n'y mettez rien d'important. Gardez le texte à plus de 6,4 mm des bords.</p>
        <a class="btn" href="/api/livres/${encodeURIComponent(E.livre.id)}/couverture/gabarit.png">Télécharger le gabarit (image aux bonnes dimensions)</a>
      </div>
      <div class="carte"><h3>Comment fournir la couverture ?</h3>
        <div class="choix">
          <label><input type="radio" name="mode" value="images" ${!planche ? "checked" : ""}><b>Image de 1re + 4e composée</b><small>Vous donnez l'image de face ; RAMI compose le dos et la tranche.</small></label>
          <label><input type="radio" name="mode" value="planche" ${planche ? "checked" : ""}><b>Planche complète</b><small>Vous avez dessiné toute la couverture (dos, tranche, face) sur le gabarit.</small></label>
        </div>
      </div>
      <div id="couv-reglages"></div>
    </div>
    <div class="couv-apercu">
      <div class="carte">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px"><h3 style="margin:0">Aperçu de la planche</h3><button class="btn petit" id="c-maj" type="button">Mettre à jour</button></div>
        <img id="c-img" alt="Aperçu de la couverture">
        <div class="legende-reperes"><span><i style="color:#dc1e1e"></i>coupe</span><span><i style="color:#1e78dc"></i>tranche</span><span><i style="color:#1ea03c;border-top-style:dashed"></i>zone de sécurité du texte</span><span>pavé gris : code-barres posé par Amazon</span></div>
        <ul class="alertes" id="c-alertes" style="margin-top:10px"></ul>
        <p class="aide">Les repères de couleur ne sont que dans l'aperçu : ils n'apparaissent pas dans le PDF envoyé à KDP.</p>
      </div>
    </div>
  </div>`;
  for (const r of $$("input[name=mode]", el)) r.onchange = () => { sauverFiche({ couverture: { mode: r.value } }); reglagesCouverture(); majCouv(); };
  $("#c-maj").onclick = () => majCouv.maintenant();
  reglagesCouverture();
  majCouv.maintenant();
}

const majCouv = retarder(async () => {
  const img = $("#c-img");
  if (!img || !E.livre) return;
  await toutEnregistrer();
  try {
    img.style.opacity = .5;
    const r = await API.post(`/api/livres/${E.livre.id}/couverture/apercu`);
    img.src = `/api/livres/${encodeURIComponent(E.livre.id)}/couverture/apercu.png?v=${r.version}`;
    img.onload = () => { img.style.opacity = 1; };
    if (!$("#c-alertes")) return;  // l'auteur a changé d'onglet entre-temps
    $("#c-alertes").innerHTML = r.alertes.length ? r.alertes.map((a) => `<li class="${a.niveau}">${esc(a.message)}</li>`).join("") : `<li class="ok">Couverture conforme aux règles KDP.</li>`;
  } catch (e) { erreur(e); }
}, 1300);

function reglagesCouverture() {
  const el = $("#couv-reglages");
  const c = E.livre.fiche.couverture;
  const fic = (nom) => nom ? `/fichiers/${encodeURIComponent(E.livre.id)}/couverture/${encodeURIComponent(nom)}` : "";
  if (c.mode === "planche") {
    el.innerHTML = `<div class="carte"><h3>Planche complète</h3>
      <div class="depot" id="d-planche">${c.planche ? `<img src="${fic(c.planche)}" style="max-width:100%;max-height:160px"><br>Remplacer : glissez une autre image ici` : "Glissez ici votre couverture complète<br>(ou cliquez pour la choisir)"}</div>
      <p class="aide">Dessinez-la sur le gabarit téléchargé plus haut, aux dimensions exactes en pixels. Si le nombre de pages change, la tranche change : refaites la planche.</p></div>`;
    brancherDepot($("#d-planche"), "planche");
    return;
  }
  el.innerHTML = `
    <div class="carte"><h3>1re de couverture</h3>
      <div class="depot" id="d-premiere">${c.premiere ? `<img src="${fic(c.premiere)}" style="max-height:170px"><br>Remplacer : glissez une autre image ici` : "Glissez ici l'image de la 1re de couverture<br>(ou cliquez pour la choisir)"}</div>
      <div class="cases" style="margin-top:12px">
        <label><input type="checkbox" id="c-titre" ${c.titre_sur_premiere ? "checked" : ""}> Écrire le titre et le nom de l'auteur sur l'image <small class="aide">À cocher si votre image n'a pas déjà le titre dessiné.</small></label>
      </div>
    </div>
    <div class="carte"><h3>4e de couverture</h3>
      <label class="champ"><span>Accroche (une phrase forte)</span><input type="text" id="c-accroche" value="${esc(c.accroche)}"></label>
      <label class="champ"><span>Texte (un paragraphe par ligne)</span><textarea id="c-texte" rows="8">${esc(c.texte_4e)}</textarea><small id="c-mots"></small></label>
      ${E.reglages.ia ? `<p><button class="btn ia" id="c-ia" type="button">✦ Proposer une 4e (DeepSeek)</button></p>` : ""}
      <span class="aide">Fond de la 4e</span>
      <div class="choix">
        <label><input type="radio" name="fond" value="couleur" ${c.fond_4e !== "image" ? "checked" : ""}><b>Couleur unie</b></label>
        <label><input type="radio" name="fond" value="image" ${c.fond_4e === "image" ? "checked" : ""}><b>Image</b></label>
      </div>
      <div id="c-fond-image" ${c.fond_4e === "image" ? "" : "hidden"}><div class="depot" id="d-4e">${c.image_4e ? `<img src="${fic(c.image_4e)}" style="max-height:120px"><br>Remplacer` : "Glissez ici l'image de fond de la 4e"}</div></div>
      <div class="couleurs" style="margin-top:12px">
        <label><input type="color" id="c-coul-fond" value="${esc(c.couleur_4e || "#1d2433")}"> Fond ${c.couleur_4e ? "" : "<small class=\"aide\">(auto)</small>"}</label>
        <label><input type="color" id="c-coul-texte" value="${esc(c.couleur_texte || "#f6f1e8")}"> Texte ${c.couleur_texte ? "" : "<small class=\"aide\">(auto)</small>"}</label>
        <label><input type="color" id="c-coul-tranche" value="${esc(c.couleur_tranche || c.couleur_4e || "#1d2433")}"> Tranche ${c.couleur_tranche ? "" : "<small class=\"aide\">(auto)</small>"}</label>
        <button class="btn petit" id="c-auto" type="button">Couleurs automatiques</button>
      </div>
      <p class="aide">« Auto » : le fond reprend la couleur des bords de l'image de 1re, assombrie ; le texte se met en clair ou en foncé pour rester lisible.</p>
    </div>`;
  brancherDepot($("#d-premiere"), "premiere");
  if ($("#d-4e")) brancherDepot($("#d-4e"), "image_4e");
  const compter = () => { const n = $("#c-texte").value.split(/\s+/).filter(Boolean).length; $("#c-mots").textContent = `${n} mots · idéal : 120 à 170 mots`; };
  compter();
  $("#c-titre").onchange = (e) => { sauverFiche({ couverture: { titre_sur_premiere: e.target.checked } }); majCouv(); };
  $("#c-accroche").oninput = (e) => { sauverFiche({ couverture: { accroche: e.target.value } }); majCouv(); };
  $("#c-texte").oninput = (e) => { compter(); sauverFiche({ couverture: { texte_4e: e.target.value } }); majCouv(); };
  for (const r of $$("input[name=fond]", el)) r.onchange = () => { sauverFiche({ couverture: { fond_4e: r.value } }); $("#c-fond-image").hidden = r.value !== "image"; majCouv(); };
  $("#c-coul-fond").oninput = (e) => { sauverFiche({ couverture: { couleur_4e: e.target.value } }); majCouv(); };
  $("#c-coul-texte").oninput = (e) => { sauverFiche({ couverture: { couleur_texte: e.target.value } }); majCouv(); };
  $("#c-coul-tranche").oninput = (e) => { sauverFiche({ couverture: { couleur_tranche: e.target.value } }); majCouv(); };
  $("#c-auto").onclick = () => { sauverFiche({ couverture: { couleur_4e: "", couleur_texte: "", couleur_tranche: "" } }); reglagesCouverture(); majCouv(); };
  if ($("#c-ia")) $("#c-ia").onclick = iaQuatrieme;
}

function brancherDepot(el, role) {
  const envoyer = async (fichiers) => {
    try {
      const r = await API.envoyer(`/api/livres/${E.livre.id}/couverture/${role}`, fichiers[0]);
      E.livre.fiche = r.fiche;
      toast(`Image enregistrée (${r.px ? `${nb(r.px[0])} × ${nb(r.px[1])} px` : ""}).`, "ok");
      reglagesCouverture();
      majCouv.maintenant();
    } catch (e) { erreur(e); }
  };
  zoneDepot(el, envoyer);
  el.onclick = async () => { const f = await choisirFichiers(false); if (f.length) envoyer(f); };
}

async function iaQuatrieme() {
  await toutEnregistrer();
  const ok = await confirmer("Proposer une 4e de couverture", `<p>Le début du livre (environ 6 000 mots), le titre et vos notes seront envoyés à DeepSeek, qui proposera trois 4es de couverture.</p><p>Vous choisirez celle que vous voulez, puis vous pourrez la retoucher.</p>`, "Envoyer à DeepSeek");
  if (!ok) return;
  toast("DeepSeek écrit trois propositions… (environ 30 secondes)");
  try {
    const { propositions } = await API.post(`/api/livres/${E.livre.id}/ia/quatrieme`);
    if (!propositions.length) { toast("Aucune proposition reçue, réessayez.", "erreur"); return; }
    const html = propositions.map((p, i) => `<label class="proposition" style="display:block;cursor:pointer"><input type="radio" name="p" value="${i}" ${i === 0 ? "checked" : ""}> <b>${esc(p.accroche)}</b><span style="white-space:pre-wrap">${esc(p.texte)}</span></label>`).join("");
    const v = await boite({ titre: "Trois propositions", html, large: true, boutons: [{ texte: "Aucune", valeur: null }, { texte: "Prendre celle-ci", classe: "principal", valeur: "ok", avant: (b) => { iaQuatrieme.i = Number($("input[name=p]:checked", b).value); } }] });
    if (v !== "ok") return;
    const p = propositions[iaQuatrieme.i];
    const texte = p.texte.split(/\n\s*\n|\n/).map((x) => x.trim()).filter(Boolean).join("\n");
    sauverFiche({ couverture: { accroche: p.accroche, texte_4e: texte } });
    reglagesCouverture();
    majCouv();
  } catch (e) { erreur(e); }
}

// --- Onglet Fichiers KDP ------------------------------------------------------------------

const ROLES = [
  [/_manuscrit_KDP\.pdf$/, "Intérieur à téléverser sur KDP (« Manuscrit »)"],
  [/_couverture_KDP\.pdf$/, "Couverture à téléverser sur KDP (« Couverture », PDF)"],
  [/_PDF_auteur\.pdf$/, "Livre complet pour relire ou imprimer chez soi (pas pour KDP)"],
  [/_couverture_ebook\.jpg$/, "Couverture de l'ebook Kindle"],
  [/\.epub$/, "Ebook Kindle à téléverser sur KDP"],
];
const trierFichiers = (f) => [...f].sort((a, b) => ROLES.findIndex(([re]) => re.test(a.nom)) - ROLES.findIndex(([re]) => re.test(b.nom)));
const role = (nom) => (ROLES.find(([re]) => re.test(nom)) || [null, ""])[1];

async function ongletFichiers(el) {
  await toutEnregistrer();
  const { sorties } = await API.get(`/api/livres/${E.livre.id}/sorties`);
  el.innerHTML = `
  <div class="grille2">
    <div>
      <div class="carte"><h3>Fabriquer les fichiers</h3>
        <div class="cases">
          <label><input type="checkbox" value="manuscrit" checked> PDF intérieur (manuscrit KDP)</label>
          <label><input type="checkbox" value="couverture" checked> PDF couverture KDP (4e + tranche + 1re)</label>
          <label><input type="checkbox" value="auteur" checked> PDF auteur (couverture + intérieur, pour relire)</label>
          <label><input type="checkbox" value="ebook" checked> Couverture ebook (JPG 1 600 × 2 560)</label>
          <label><input type="checkbox" value="epub" checked> Ebook Kindle (EPUB)</label>
        </div>
        <button class="btn principal grand" id="f-go" type="button">Fabriquer</button>
        <p class="aide">Chaque fabrication crée un nouveau dossier daté : les précédentes sont gardées.</p>
      </div>
      <div class="carte" id="f-resultat" hidden></div>
    </div>
    <div class="carte"><h3>Fabrications précédentes</h3>
      ${sorties.length ? sorties.map((s) => `
        <div class="sortie"><div class="tete"><b>${esc(dateSortie(s.nom))}</b>
          <span>${s.pages ? `<span class="pastille bleu">${s.pages} pages</span>` : ""} ${pastilleNiveau(s.controles)}
          <button class="btn petit b-ouvrir" data-s="${esc(s.nom)}" type="button">Ouvrir le dossier</button></span></div>
          <ul class="fichiers">${trierFichiers(s.fichiers).map((f) => `<li><span><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.nom)}</a><br><span class="role">${esc(role(f.nom))}</span></span><span class="aide">${nb(f.taille / 1048576, 1)} Mo</span></li>`).join("")}</ul>
        </div>`).join("") : `<p class="aide">Rien de fabriqué pour l'instant.</p>`}
    </div>
  </div>`;
  for (const b of $$(".b-ouvrir", el)) b.onclick = () => API.post(`/api/livres/${E.livre.id}/ouvrir`, { sortie: b.dataset.s }).catch(erreur);
  $("#f-go").onclick = async () => {
    const quoi = $$(".cases input:checked", el).map((i) => i.value);
    if (!quoi.length) { toast("Cochez au moins un fichier.", "erreur"); return; }
    const b = $("#f-go");
    b.disabled = true;
    b.innerHTML = `<span class="attente"></span> Fabrication en cours…`;
    try {
      const r = await API.post(`/api/livres/${E.livre.id}/generer`, { quoi });
      E.livre.fiche.pages = r.pages || E.livre.fiche.pages;
      await ongletFichiers(el);
      const res = $("#f-resultat");
      res.hidden = false;
      res.innerHTML = `<h3>Contrôles avant KDP ${pastilleNiveau(r.controles)}</h3>
        <ul class="controles">${r.controles.map((c) => `<li><span class="ic ${c.niveau}">${c.niveau === "ok" ? "✓" : "!"}</span><span><b>${esc(c.titre)}</b>${c.detail ? `<br><span class="d">${esc(c.detail)}</span>` : ""}</span></li>`).join("")}</ul>
        <p class="aide">Fabriqué en ${nb(r.duree, 1)} s. ${r.niveau === "ok" ? "Tout est prêt : suivez le Guide pour l'envoi sur KDP." : "Corrigez les points en rouge avant d'envoyer sur KDP."}</p>`;
      toast("Fichiers fabriqués.", "ok");
    } catch (e) { erreur(e); b.disabled = false; b.textContent = "Fabriquer"; }
  };
}

/** « 2026-10-12_18h12 » -> « 12/10/2026 à 18h12 » */
function dateSortie(nom) {
  const m = /^(\d{4})-(\d{2})-(\d{2})_(\d{2})h(\d{2})(.*)$/.exec(nom);
  return m ? `${m[3]}/${m[2]}/${m[1]} à ${m[4]}h${m[5]}${m[6] ? " (" + m[6].replace(/^-/, "") + ")" : ""}` : nom;
}

function pastilleNiveau(controles) {
  if (!controles || !controles.length) return "";
  const n = controles.some((c) => c.niveau === "rouge") ? "rouge" : controles.some((c) => c.niveau === "orange") ? "orange" : "ok";
  return `<span class="pastille ${n}">${n === "ok" ? "prêt pour KDP" : n === "orange" ? "à vérifier" : "à corriger"}</span>`;
}

// --- Onglet Guide ---------------------------------------------------------------------

async function ongletGuide(el) {
  const f = E.livre.fiche;
  const g = await API.get(`/api/gabarits?format=${f.format}&papier=${f.papier}&pages=${f.pages || 200}`);
  const cv = g.couverture;
  const pages = f.pages || null;
  el.innerHTML = `<div class="guide grille2">
  <div>
    <div class="carte"><h3>Votre livre en chiffres</h3>
      ${pages ? "" : `<p class="pastille orange" style="white-space:normal">Le nombre de pages n'est connu qu'après un premier aperçu ; 200 pages sont supposées ici.</p>`}
      <table>
        <tr><th>Format</th><td>${esc(g.format_nom)} (${nb(g.page_mm[0], 1)} × ${nb(g.page_mm[1], 1)} mm)</td></tr>
        <tr><th>Papier</th><td>${esc(g.papier_nom)}, intérieur noir et blanc</td></tr>
        <tr><th>Pages</th><td>${pages || "inconnu"} (KDP accepte de ${g.pages_min} à ${g.pages_max})</td></tr>
        <tr><th>Marges appliquées</th><td>intérieure ${mm(g.gouttiere_appliquee)}, extérieure ${mm(g.marge_exterieure)}, haut ${mm(g.marge_haute)}, bas ${mm(g.marge_basse)}</td></tr>
        <tr><th>Fond perdu de l'intérieur</th><td>Aucun : choisir « Sans fond perdu » sur KDP</td></tr>
      </table>
    </div>
    <div class="carte"><h3>Images intérieures (300 dpi)</h3>
      <table>
        <tr><th>Taille</th><th>Pixels minimum</th></tr>
        <tr><td>Pleine largeur du texte</td><td>${nb(g.images.pleine.largeur_px)} px de large</td></tr>
        <tr><td>Demi-largeur</td><td>${nb(g.images.demi.largeur_px)} px de large</td></tr>
        <tr><td>Page entière</td><td>${nb(g.images.page.largeur_px)} × ${nb(g.images.page.hauteur_px)} px</td></tr>
      </table>
      <p class="aide">JPG, PNG, TIFF ou WEBP. Converties en niveaux de gris à l'impression.</p>
    </div>
    <div class="carte"><h3>Couverture</h3>
      <table>
        <tr><th>Élément</th><th>Dimensions</th></tr>
        <tr><td>Tranche</td><td>${mm(cv.tranche_mm)} (${pages || 200} pages × ${nb(f.papier === "creme" ? 0.0635 : 0.0572, 4)} mm)</td></tr>
        <tr><td>Image de 1re seule</td><td>${nb(cv.premiere_px[0])} × ${nb(cv.premiere_px[1])} px</td></tr>
        <tr><td>Planche complète</td><td>${nb(cv.largeur_px)} × ${nb(cv.hauteur_px)} px (${mm(cv.largeur_mm)} × ${mm(cv.hauteur_mm)})</td></tr>
        <tr><td>Fond perdu</td><td>3,2 mm sur chaque bord extérieur, coupés</td></tr>
        <tr><td>Zone de sécurité</td><td>texte à 6,4 mm au moins des bords</td></tr>
        <tr><td>Code-barres</td><td>50,8 × 30,5 mm en bas à droite de la 4e, laissé vide</td></tr>
        <tr><td>Texte sur la tranche</td><td>${cv.texte_tranche ? "autorisé" : "interdit sous 80 pages"}</td></tr>
        <tr><td>Couverture ebook</td><td>1 600 × 2 560 px, JPG</td></tr>
      </table>
    </div>
    <div class="carte"><h3>Marge intérieure exigée par KDP</h3>
      <table><tr><th>Nombre de pages</th><th>Minimum</th></tr>
      ${g.gouttieres_kdp.map(([max, m], i) => `<tr><td>${i ? g.gouttieres_kdp[i - 1][0] + 1 : 24} à ${max}</td><td>${nb(m, 1)} mm</td></tr>`).join("")}</table>
      <p class="aide">RAMI applique toujours plus que ce minimum, et l'ajuste seul si la pagination change.</p>
    </div>
  </div>
  <div>
    <div class="carte"><h3>Les étapes, de votre texte à Amazon</h3>
      <ol>
        <li><b>Fiche</b> : titre, auteur, format, papier.</li>
        <li><b>Texte</b> : « Coller un texte… », vérifiez le plan à gauche.</li>
        <li><b>Illustrations</b> (facultatif) : ajoutez les images, placez-les avec « Image… ».</li>
        <li><b>Aperçu</b> : feuilletez le livre, corrigez ce qui ne va pas.</li>
        <li><b>Couverture</b> : image de 1re et texte de 4e. À faire après l'aperçu (la tranche dépend du nombre de pages).</li>
        <li><b>Fichiers KDP</b> : « Fabriquer », puis vérifiez que tous les contrôles sont verts.</li>
        <li>Relisez le <b>PDF auteur</b> en entier.</li>
        <li>Envoyez sur KDP (ci-dessous).</li>
      </ol>
    </div>
    <div class="carte"><h3>Envoyer le livre broché sur KDP</h3>
      <p>Sur <b>kdp.amazon.com</b> : « Créer » puis « Livre broché ».</p>
      <ol>
        <li><b>Détails</b> : langue, titre, sous-titre, auteur, description (onglet Fiche), mots-clés, catégories.</li>
        <li><b>Contenu</b> :
          <ul>
            <li>ISBN : « Obtenir un ISBN KDP gratuit », ou le vôtre.</li>
            <li>Encre et papier : <b>Encre noire et papier ${f.papier === "creme" ? "crème" : "blanc"}</b>.</li>
            <li>Format : <b>${f.format === "6x9" ? "15,24 × 22,86 cm (6 × 9 po)" : "17 × 24,41 cm (6,69 × 9,61 po)"}</b>.</li>
            <li>Fond perdu : <b>Sans fond perdu</b>.</li>
            <li>Finition : brillante ou mate, au choix.</li>
            <li>Manuscrit : téléversez le fichier <code>…_manuscrit_KDP.pdf</code>.</li>
            <li>Couverture : « Téléverser une couverture que vous avez déjà », fichier <code>…_couverture_KDP.pdf</code>.</li>
            <li>Ouvrez l’aperçu de KDP (« Lancer le prévisualiseur ») et feuilletez tout le livre.</li>
          </ul></li>
        <li><b>Prix</b> : territoires, redevances, prix. KDP calcule le coût d'impression selon les pages.</li>
        <li>Commandez un exemplaire d'épreuve avant de publier, si possible.</li>
      </ol>
      <div class="encadre">Si KDP signale un problème de marges ou de taille, vérifiez que le format et le papier choisis sur KDP sont les mêmes que dans la Fiche, et que « Sans fond perdu » est coché.</div>
    </div>
    <div class="carte"><h3>Envoyer l'ebook Kindle sur KDP</h3>
      <ol>
        <li>Sur la page du livre, « + Créer un ebook Kindle » : les détails sont repris.</li>
        <li>Manuscrit : téléversez le fichier <code>….epub</code>.</li>
        <li>Couverture : téléversez <code>…_couverture_ebook.jpg</code>.</li>
        <li>Vérifiez avec la visionneuse, puis fixez le prix.</li>
      </ol>
    </div>
    <div class="carte"><h3>Où sont mes fichiers ?</h3>
      <p>Chaque livre a son dossier dans <code>${esc(E.reglages.dossier_livres || "Livres")}</code>. Les fichiers fabriqués sont dans son sous-dossier <code>sorties</code>, un dossier par date. Rien n'est jamais effacé ni remplacé.</p>
      <button class="btn" id="g-ouvrir" type="button">Ouvrir le dossier de ce livre</button>
    </div>
    <div class="carte"><h3>Sauvegarder ses livres</h3>
      <p>Un livre représente des mois de travail : gardez-en toujours <b>deux copies à deux endroits</b>.</p>
      <ol><li>Dans « Réglages », indiquez une clé USB ou un disque externe comme second dossier.</li>
      <li>Cliquez sur « Sauvegarder » (en haut) à la fin de chaque séance de travail. RAMI vous le rappelle après 7 jours sans sauvegarde, et en quittant.</li>
      <li>Rangez la clé ailleurs que l'ordinateur.</li></ol>
      <p class="aide">Chaque sauvegarde est un fichier zip daté, jamais effacé. Pour revenir en arrière : Réglages, « Restaurer une sauvegarde ».</p>
      <button class="btn principal" id="g-sauver" type="button">Sauvegarder maintenant</button></div>
    <div class="carte"><h3>Balisage du texte</h3>${MEMO}</div>
  </div></div>`;
  $("#g-ouvrir").onclick = () => API.post(`/api/livres/${E.livre.id}/ouvrir`, {}).catch(erreur);
  $("#g-sauver").onclick = () => sauvegarder();
}

// --- Biographie de l'auteur (commune à tous les livres) ----------------------------------

async function afficherAuteur() {
  $("#fil").innerHTML = `<a href="#/">Mes livres</a> › Ma biographie`;
  document.title = "Ma biographie · RAMI";
  const a = await API.get("/api/auteur");
  const v = $("#vue");
  v.innerHTML = `
    <div class="entete"><div><h1>Ma biographie</h1><p>Écrite une fois, reprise à la fin de chaque livre (« À propos de l'auteur ») dans la langue du livre, et à copier dans Amazon Author Central.</p></div>
      <span id="etat-sauvegarde" class="etat-sauvegarde">Tout est enregistré</span></div>
    <div class="grille2">
      <div class="carte"><h3>En français</h3>
        <textarea id="a-fr" rows="12" style="font:16px/1.55 var(--serif)" placeholder="Rami … est né à … Il écrit depuis … Ses livres parlent de …">${esc(a.bio_fr)}</textarea>
        <small class="aide" id="a-fr-n"></small>
        <p>${E.reglages.ia ? `<button class="btn ia" id="a-vers-en" type="button">✦ Traduire en anglais (DeepSeek)</button> ` : ""}<button class="btn" data-copier="a-fr" type="button">Copier</button></p></div>
      <div class="carte"><h3>In English</h3>
        <textarea id="a-en" rows="12" style="font:16px/1.55 var(--serif)" placeholder="Rami … was born in …">${esc(a.bio_en)}</textarea>
        <small class="aide" id="a-en-n"></small>
        <p>${E.reglages.ia ? `<button class="btn ia" id="a-vers-fr" type="button">✦ Traduire en français (DeepSeek)</button> ` : ""}<button class="btn" data-copier="a-en" type="button">Copier</button></p></div>
    </div>
    <div class="grille2">
      <div class="carte"><h3>Photo (facultative)</h3>
        <div class="depot" id="a-photo">${a.photo ? `<img src="/api/auteur/photo?v=${Date.now()}" style="max-height:200px"><br>Remplacer : glissez une autre photo` : "Glissez ici une photo de vous<br>(ou cliquez pour la choisir)"}</div>
        <p class="aide">Imprimée en noir et blanc au-dessus de la biographie. Un portrait net, de face, sur fond simple ; 600 pixels de large suffisent.</p></div>
      <div class="carte"><h3>Nom et site</h3>
        <label class="champ"><span>Nom d'auteur</span><input type="text" id="a-nom" value="${esc(a.nom)}"></label>
        <label class="champ"><span>Site ou réseau (facultatif)</span><input type="text" id="a-site" value="${esc(a.site)}" placeholder="www.…"><small>Ajouté à la fin de la biographie imprimée.</small></label>
        <div class="guide"><div class="encadre"><b>Conseils.</b> 80 à 150 mots, à la troisième personne. Ce qui donne envie de lire VOS livres : votre lien avec le sujet, votre parcours, ce que vous cherchez en écrivant. Pas de liste de diplômes. Terminer par une phrase qui ouvre (projets, autres livres).</div></div></div>
    </div>`;
  const compter = () => {
    for (const k of ["fr", "en"]) $(`#a-${k}-n`).textContent = `${$(`#a-${k}`).value.split(/\s+/).filter(Boolean).length} mots · idéal 80 à 150`;
  };
  compter();
  const envoyer = retarder(async () => {
    try {
      marquer("encours");
      await API.post("/api/auteur", { bio_fr: $("#a-fr").value, bio_en: $("#a-en").value, nom: $("#a-nom").value, site: $("#a-site").value });
      marquer("ok");
    } catch (e) { erreur(e); }
  }, 700);
  for (const id of ["#a-fr", "#a-en", "#a-nom", "#a-site"]) $(id).oninput = () => { compter(); marquer("encours"); envoyer(); };
  for (const b of $$("[data-copier]", v)) b.onclick = () => copier($("#" + b.dataset.copier).value, "Biographie copiée.");
  const traduire = async (de, vers) => {
    const texte = $(`#a-${de}`).value.trim();
    if (!texte) { toast("Écrivez d'abord la biographie à traduire.", "erreur"); return; }
    if ($(`#a-${vers}`).value.trim() && !(await confirmer("Remplacer la version existante ?", "<p>La traduction remplacera le texte déjà écrit dans l'autre langue.</p>", "Remplacer"))) return;
    toast("Traduction en cours…");
    try { const r = await API.post("/api/ia/traduire", { texte, vers }); $(`#a-${vers}`).value = r.traduction; compter(); envoyer(); toast("Traduction faite : relisez-la.", "ok"); }
    catch (e) { erreur(e); }
  };
  if ($("#a-vers-en")) $("#a-vers-en").onclick = () => traduire("fr", "en");
  if ($("#a-vers-fr")) $("#a-vers-fr").onclick = () => traduire("en", "fr");
  const depot = $("#a-photo");
  const envoyerPhoto = async (f) => { try { await API.envoyer("/api/auteur/photo", f[0]); toast("Photo enregistrée.", "ok"); afficherAuteur(); } catch (e) { erreur(e); } };
  zoneDepot(depot, envoyerPhoto);
  depot.onclick = async () => { const f = await choisirFichiers(false); if (f.length) envoyerPhoto(f); };
}

// --- Onglet Formulaire KDP ----------------------------------------------------------------
//
// Les pages du formulaire de KDP, dans l'ordre où KDP les montre, avec pour chaque champ la
// valeur du livre prête à copier et une case « fait ». Règles reprises de la méthode
// Allbird Press (étapes 08 et 10 bis du pipeline).

async function ongletKdp(el) {
  await toutEnregistrer();
  const f = E.livre.fiche;
  const k = f.kdp || {};
  const c = f.couverture || {};
  const [{ sorties }, ref, auteur] = await Promise.all([
    API.get(`/api/livres/${E.livre.id}/sorties`), API.get("/api/kdp/rubriques"), API.get("/api/auteur")]);
  const derniere = sorties[0];
  const fichier = (re) => derniere && (derniere.fichiers.find((x) => re.test(x.nom)) || {}).nom;
  const fr = f.langue !== "en";
  const motsCles = (f.mots_cles || "").split("\n").map((x) => x.trim()).filter(Boolean);
  const verif = await API.post("/api/kdp/valider", { categories: k.categories || [], mots_cles: f.mots_cles || "", titre: f.titre });
  const faits = k.faits || {};
  const ligne = (cle, champ, valeur, opts = {}) => `
    <tr class="${faits[cle] ? "fait" : ""}"><td class="k-champ">${champ}${opts.aide ? `<small class="aide">${opts.aide}</small>` : ""}</td>
      <td class="k-valeur">${valeur}</td>
      <td class="k-act">${opts.copie !== undefined ? `<button class="btn petit" data-copie="${esc(opts.copie)}" type="button" ${opts.copie ? "" : "disabled"}>Copier</button>` : ""}
      <label class="k-fait" title="Fait sur KDP"><input type="checkbox" data-fait="${cle}" ${faits[cle] ? "checked" : ""}> fait</label></td></tr>`;
  const choixIa = (cle) => `<select data-k="${cle}"><option value="">À choisir</option>${Object.entries(ref.ia_niveaux).map(([v, t]) => `<option value="${v}" ${k[cle] === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  const cats = (k.categories || []).map((ch, i) => {
    const err = (verif.categories[i] || {}).erreur;
    return `<li class="${err && fr ? "invalide" : ""}"><span>${esc(ch)}</span>${err && fr ? `<small class="pastille rouge" style="white-space:normal">${esc(err)}</small>` : ""}
      <button class="btn petit" data-copie="${esc(ch.replace(/^Livres > /, ""))}" type="button">Copier</button><button class="btn petit danger" data-retirer="${i}" type="button">Retirer</button></li>`;
  }).join("");
  const total = 1;
  const nbFaits = Object.values(faits).filter(Boolean).length;
  el.innerHTML = `
  <div class="carte kdp-tete">
    <div><h3 style="margin:0">Remplir KDP, champ par champ</h3>
      <p class="aide" style="margin:4px 0 0">Ouvrez <a href="https://kdp.amazon.com/" target="_blank" rel="noopener">kdp.amazon.com</a> à côté. Chaque ligne suit l'ordre de KDP : copiez la valeur, collez-la sur KDP, cochez « fait ». Seuils et règles relevés en août 2026 : KDP les change parfois.</p></div>
    <div class="k-progres"><b>${nbFaits}</b> / ${total} faits<div class="barre-progres"><i style="width:${Math.min(100, nbFaits / total * 100)}%"></i></div></div>
  </div>

  <div class="carte"><h3>Page 1 · Détails du livre broché</h3><table class="kdp">
    ${ligne("langue", "Langue", fr ? "Français" : "Anglais", { copie: fr ? "Français" : "English" })}
    ${ligne("titre", "Titre du livre", esc(f.titre), { copie: f.titre })}
    ${ligne("sous_titre", "Sous-titre", esc(f.sous_titre) || `<span class="aide">aucun</span>`, { copie: f.sous_titre || "" })}
    ${ligne("serie", "Série", `<input type="text" data-k="serie" value="${esc(k.serie)}" placeholder="Nom de la série, si le livre en fait partie"> <input type="text" data-k="numero_serie" value="${esc(k.numero_serie)}" placeholder="n°" style="width:70px">`, { aide: "À laisser vide pour un livre seul." })}
    ${ligne("edition", "Numéro d'édition", `<input type="text" data-k="numero_edition" value="${esc(k.numero_edition)}" placeholder="vide = première édition" style="width:220px">`, { aide: "Non modifiable après parution." })}
    ${ligne("auteur", "Auteur", esc(f.auteur), { copie: f.auteur, aide: "KDP demande prénom et nom séparément." })}
    ${ligne("description", "Description", `<div class="aide">${(f.description || "").length} / 4 000 caractères ${(f.description || "").length ? "" : "· <b>vide</b> : à écrire dans la Fiche"}</div><div class="k-apercu">${esc((f.description || "").slice(0, 300))}${(f.description || "").length > 300 ? "…" : ""}</div>`, { copie: f.description || "", aide: "Texte de la Fiche, partie Amazon." })}
    ${ligne("droits", "Droits de publication", `<select data-k="droits"><option value="proprietaire" ${k.droits !== "domaine_public" ? "selected" : ""}>Je détiens les droits d'auteur et les droits de publication</option><option value="domaine_public" ${k.droits === "domaine_public" ? "selected" : ""}>Œuvre du domaine public</option></select>`)}
    ${ligne("public", "Contenu à caractère sexuel explicite", `<select data-k="adulte"><option value="non" ${!k.adulte ? "selected" : ""}>Non</option><option value="oui" ${k.adulte ? "selected" : ""}>Oui</option></select>`, { aide: "Âge de lecture : à laisser vide, sauf livre jeunesse." })}
    ${ligne("marche", "Marketplace principale", `<select data-k="marche">${["amazon.fr", "amazon.com", "amazon.co.uk", "amazon.de", "amazon.ca"].map((m) => `<option ${k.marche === m ? "selected" : ""}>${m}</option>`).join("")}</select>`, { aide: "Celle où vivent vos lecteurs." })}
    ${ligne("categories", "Catégories (3)", `
      <ol class="k-cats">${cats || `<li class="aide">aucune pour l'instant</li>`}</ol>
      <button class="btn" id="k-cat-choisir" type="button" ${(k.categories || []).length >= 3 ? "disabled" : ""}>+ Choisir une catégorie</button>
      ${E.reglages.ia ? `<button class="btn ia" id="k-cat-ia" type="button">✦ Les 3 meilleures selon DeepSeek</button>` : ""}
      <p class="aide">${fr ? "Une très précise, un voisinage, un angle différent ; pas trois sous-catégories de la même branche. Liste : sélecteur KDP d'amazon.fr (4 600 catégories)." : "Livre anglais (amazon.com) : RAMI n'a pas l'arbre d'amazon.com ; choisissez dans le sélecteur de KDP, ou demandez des pistes à DeepSeek."}</p>`)}
    ${ligne("mots_cles", "Mots-clés (7)", `<ol class="k-mots">${Array.from({ length: 7 }, (_, i) => `<li><input type="text" data-mot="${i}" value="${esc(motsCles[i] || "")}" maxlength="50" placeholder="expression de 2 à 4 mots"> <button class="btn petit" data-copie="${esc(motsCles[i] || "")}" type="button" ${motsCles[i] ? "" : "disabled"}>Copier</button></li>`).join("")}</ol>
      ${verif.mots_cles.map((r) => `<p class="pastille orange" style="white-space:normal">${esc(r)}</p>`).join("")}
      <p class="aide">Ce que vos lecteurs tapent dans la recherche Amazon, sans répéter le titre ni nommer un autre auteur.${E.reglages.ia ? " La Fiche propose aussi des mots-clés par DeepSeek." : ""}</p>`)}
    ${ligne("date", "Date de parution", `<span>Laisser vide (parution dès l'acceptation), ou programmer une date.</span>`)}
  </table></div>

  <div class="carte"><h3>Page 2 · Contenu du livre broché</h3><table class="kdp">
    ${ligne("isbn", "ISBN", `<select data-k="isbn_source"><option value="kdp_gratuit" ${k.isbn_source !== "mien" ? "selected" : ""}>ISBN gratuit de KDP</option><option value="mien" ${k.isbn_source === "mien" ? "selected" : ""}>Mon propre ISBN</option></select> ${f.isbn ? `<code>${esc(f.isbn)}</code>` : ""}`, { aide: "L'ISBN gratuit vaut seulement pour Amazon ; la marque éditoriale sera « Independently published »." })}
    ${ligne("encre", "Encre et papier", `Encre noire et papier ${f.papier === "blanc" ? "blanc" : "crème"}`)}
    ${ligne("format", "Format de coupe", f.format === "6x9" ? "15,24 × 22,86 cm (6 × 9 po)" : "17 × 24,41 cm (6,69 × 9,61 po)")}
    ${ligne("fond_perdu", "Paramètres de fond perdu", "<b>Sans fond perdu</b>")}
    ${ligne("finition", "Finition de la couverture", `<select data-k="finition"><option value="mat" ${k.finition !== "brillant" ? "selected" : ""}>Mat</option><option value="brillant" ${k.finition === "brillant" ? "selected" : ""}>Brillant</option></select>`, { aide: "Mat : roman, aspect doux. Brillant : couleurs vives, photo." })}
    ${ligne("manuscrit", "Manuscrit", fichier(/_manuscrit_KDP\.pdf$/) ? `<code>${esc(fichier(/_manuscrit_KDP\.pdf$/))}</code><br><span class="aide">fabriqué le ${esc(dateSortie(derniere.nom))}</span>` : `<span class="pastille orange">à fabriquer (onglet Fichiers)</span>`)}
    ${ligne("couverture", "Couverture", fichier(/_couverture_KDP\.pdf$/) ? `« Téléverser une couverture que vous avez déjà (PDF uniquement) » : <code>${esc(fichier(/_couverture_KDP\.pdf$/))}</code>` : `<span class="pastille orange">à fabriquer (onglet Fichiers)</span>`, { aide: "Ne pas utiliser le Créateur de couverture de KDP." })}
    ${ligne("ia_texte", "IA : textes", `${choixIa("ia_texte")} <input type="text" data-k="ia_texte_outils" value="${esc(k.ia_texte_outils)}" placeholder="outils (ChatGPT, Claude…)" style="width:200px">`, { aide: "Déclaration obligatoire et honnête. Corriger l'orthographe avec une IA ne compte pas ; faire écrire des passages, si." })}
    ${ligne("ia_images", "IA : images", `${choixIa("ia_images")} <input type="text" data-k="ia_images_outils" value="${esc(k.ia_images_outils)}" placeholder="outils" style="width:200px">`, { aide: "Couverture ou illustrations générées : à déclarer." })}
    ${ligne("ia_traduction", "IA : traduction", `${choixIa("ia_traduction")} <input type="text" data-k="ia_traduction_outils" value="${esc(k.ia_traduction_outils)}" placeholder="outils" style="width:200px">`)}
    ${ligne("previsualiser", "Prévisualiseur de KDP", "Lancer le prévisualiseur et feuilleter tout le livre : marges, images, couverture.")}
    ${ligne("pages", "Nombre de pages", f.pages ? `${f.pages} pages` : `<span class="aide">inconnu : faire l'aperçu</span>`, { aide: "KDP le lit dans le PDF ; il fixe le coût d'impression." })}
  </table></div>

  <div class="carte"><h3>Page 3 · Droits et prix du broché</h3><table class="kdp">
    ${ligne("territoires", "Territoires", "Tous les territoires (droits mondiaux)")}
    ${ligne("cout", "Coût d'impression", `<input type="text" data-k="cout_impression" value="${esc(k.cout_impression)}" placeholder="ex. 3,15" style="width:110px"> <span class="aide">recopié depuis la page Prix de KDP (il dépend des pages et du marché)</span>`)}
    ${ligne("prix", "Prix catalogue", `<input type="text" data-k="prix_broche" value="${esc(k.prix_broche)}" placeholder="ex. 14,90" style="width:110px"> <span id="k-redevance" class="aide"></span>`, { aide: "Prix TTC affiché sur la marketplace principale." })}
    ${ligne("distribution", "Distribution étendue", "Facultative, amazon.com seulement ; redevance plus faible.")}
    ${ligne("epreuve", "Exemplaire d'épreuve", "Commander une épreuve imprimée avant de publier : c'est la seule vraie relecture.")}
  </table></div>

  <div class="carte"><h3>Ebook Kindle</h3><table class="kdp">
    ${ligne("eb_details", "Détails", "Repris du broché (« + Créer un ebook Kindle » depuis la fiche du livre). Catégories : vous pouvez en viser d'autres, plus grand public.")}
    ${ligne("eb_manuscrit", "Manuscrit", fichier(/\.epub$/) ? `<code>${esc(fichier(/\.epub$/))}</code>` : `<span class="pastille orange">à fabriquer (onglet Fichiers)</span>`)}
    ${ligne("eb_couverture", "Couverture", fichier(/_couverture_ebook\.jpg$/) ? `<code>${esc(fichier(/_couverture_ebook\.jpg$/))}</code>` : `<span class="pastille orange">à fabriquer (onglet Fichiers)</span>`)}
    ${ligne("eb_ia", "IA", "Même déclaration que pour le broché.")}
    ${ligne("eb_select", "KDP Select", `<label><input type="checkbox" data-k="kdp_select" ${k.kdp_select ? "checked" : ""}> Inscrire à KDP Select</label>`, { aide: "Kindle Unlimited et promotions, mais exclusivité numérique Amazon pendant 90 jours." })}
    ${ligne("eb_prix", "Prix ebook", `<input type="text" data-k="prix_ebook" value="${esc(k.prix_ebook)}" placeholder="ex. 4,99" style="width:110px"> <span id="k-redevance-eb" class="aide"></span>`, { aide: "70 % entre 2,99 et 12,99, sinon 35 %." })}
  </table></div>

  <div class="carte"><h3>Page auteur Amazon (Author Central)</h3><table class="kdp">
    ${ligne("ac_compte", "Compte", `Sur <a href="https://author.amazon.com/" target="_blank" rel="noopener">author.amazon.com</a> (et author.amazon.fr pour la France), avec le même compte que KDP ; revendiquez vos livres.`)}
    ${ligne("ac_bio_fr", "Biographie (français)", auteur.bio_fr ? esc(auteur.bio_fr.slice(0, 160)) + "…" : `<span class="aide">vide : <a href="#/auteur">écrire ma biographie</a></span>`, { copie: auteur.bio_fr || "" })}
    ${ligne("ac_bio_en", "Biographie (anglais)", auteur.bio_en ? esc(auteur.bio_en.slice(0, 160)) + "…" : `<span class="aide">vide : <a href="#/auteur">écrire ma biographie</a></span>`, { copie: auteur.bio_en || "" })}
    ${ligne("ac_photo", "Photo", auteur.photo ? "La photo de « Ma biographie » (en couleur chez Amazon)." : `<span class="aide">aucune</span>`)}
  </table></div>`;
  // décompte réel des champs, pour la barre d'avancement
  const nbChamps = $$("[data-fait]", el).length;
  $(".k-progres", el).innerHTML = `<b>${nbFaits}</b> / ${nbChamps} faits<div class="barre-progres"><i style="width:${Math.min(100, nbFaits / nbChamps * 100)}%"></i></div>`;
  // copier, cocher, saisir
  for (const b of $$("[data-copie]", el)) b.onclick = () => copier(b.dataset.copie, "Copié : collez-le dans KDP.");
  for (const cb of $$("[data-fait]", el)) cb.onchange = () => { const fa = { ...(E.livre.fiche.kdp.faits || {}), [cb.dataset.fait]: cb.checked }; sauverFiche({ kdp: { faits: fa } }); cb.closest("tr").classList.toggle("fait", cb.checked); };
  for (const i of $$("[data-k]", el)) {
    const ev = i.tagName === "SELECT" || i.type === "checkbox" ? "change" : "input";
    i.addEventListener(ev, () => {
      let val = i.type === "checkbox" ? i.checked : i.value;
      if (i.dataset.k === "adulte") val = i.value === "oui";
      sauverFiche({ kdp: { [i.dataset.k]: val } });
      if (["prix_broche", "cout_impression", "marche", "prix_ebook"].includes(i.dataset.k)) calculer();
    });
  }
  for (const i of $$("[data-mot]", el)) i.oninput = () => { const mots = $$("[data-mot]", el).map((x) => x.value.trim()).filter(Boolean); sauverFiche({ mots_cles: mots.join("\n") }); };
  for (const b of $$("[data-retirer]", el)) b.onclick = () => { const cs = [...(E.livre.fiche.kdp.categories || [])]; cs.splice(Number(b.dataset.retirer), 1); sauverFiche({ kdp: { categories: cs } }); setTimeout(() => ongletKdp(el), 700); };
  if ($("#k-cat-choisir")) $("#k-cat-choisir").onclick = () => choisirCategorie(el, ref.rubriques);
  if ($("#k-cat-ia")) $("#k-cat-ia").onclick = () => categoriesIA(el);
  const calculer = retarder(async () => {
    const kk = E.livre.fiche.kdp;
    const out = $("#k-redevance");
    if (out && kk.prix_broche && kk.cout_impression) {
      try {
        const r = await API.post("/api/kdp/redevance", { prix: kk.prix_broche, cout: kk.cout_impression, marche: kk.marche });
        out.innerHTML = `redevance <b>${nb(r.redevance, 2)} ${r.devise}</b> par livre (taux ${r.taux * 100} %) · prix minimum ${nb(r.prix_minimum, 2)} ${r.devise}${r.taux < 0.6 ? ` · <span class="pastille orange">sous ${nb(r.seuil_60, 2)} ${r.devise}, la redevance tombe à 50 %</span>` : ""}${r.redevance <= 0 ? ` · <span class="pastille rouge">prix trop bas</span>` : ""}`;
      } catch (e) { out.textContent = e.message; }
    } else if (out) out.textContent = "";
    const oe = $("#k-redevance-eb");
    if (oe && kk.prix_ebook) {
      try { const r = await API.post("/api/kdp/redevance", { prix: kk.prix_ebook, marche: kk.marche, type: "ebook" }); oe.innerHTML = `redevance environ <b>${nb(r.redevance, 2)}</b> (taux ${r.taux * 100} %)`; } catch (e) { oe.textContent = e.message; }
    }
  }, 500);
  calculer();
}

async function choisirCategorie(el, rubriques) {
  const fr = E.livre.fiche.langue !== "en";
  const v = await boite({
    titre: "Choisir une catégorie KDP", large: true,
    html: fr ? `<input type="text" id="cat-q" placeholder="Chercher : thriller, deuil, cuisine italienne, développement personnel…">
      <div class="cat-rubriques">${rubriques.map((r) => `<button class="btn petit" data-r="${esc(r)}" type="button">${esc(r)}</button>`).join("")}</div>
      <ul class="cat-resultats" id="cat-res"></ul>
      <p class="aide">Les chemins viennent du sélecteur KDP d'amazon.fr. Cliquez sur une ligne pour l'ajouter.</p>`
      : `<label class="champ"><span>Chemin de catégorie amazon.com</span><input type="text" id="cat-libre" placeholder="Books > Literature & Fiction > …"></label>
      <p class="aide">RAMI n'a pas la liste d'amazon.com : recopiez le chemin exact affiché par le sélecteur de KDP.</p>`,
    apres: (b, fermer) => {
      if (!fr) return;
      const res = $("#cat-res", b);
      const chercher = retarder(async (q) => {
        if (q.trim().length < 2) { res.innerHTML = ""; return; }
        const r = await API.get(`/api/kdp/categories?q=${encodeURIComponent(q)}`);
        res.innerHTML = r.chemins.map((c) => `<li data-c="${esc(c)}">${esc(c.replace(/^Livres > /, "")).replace(/ &gt; /g, " <span>›</span> ")}</li>`).join("") || `<li class="aide">Rien trouvé : essayez un autre mot.</li>`;
        for (const li of $$("li[data-c]", res)) li.onclick = () => { ajouterCategorie(li.dataset.c); fermer(null); setTimeout(() => ongletKdp(el), 700); };
      }, 250);
      $("#cat-q", b).oninput = (e) => chercher(e.target.value);
      for (const r of $$("[data-r]", b)) r.onclick = () => { $("#cat-q", b).value = r.dataset.r; chercher(r.dataset.r); };
    },
    boutons: fr ? [{ texte: "Fermer", valeur: null }] : [{ texte: "Annuler", valeur: null }, { texte: "Ajouter", classe: "principal", valeur: "ok", avant: (b) => { choisirCategorie.v = $("#cat-libre", b).value.trim(); } }],
  });
  if (v === "ok" && choisirCategorie.v) { ajouterCategorie(choisirCategorie.v); setTimeout(() => ongletKdp(el), 700); }
}

function ajouterCategorie(chemin) {
  const cs = [...(E.livre.fiche.kdp.categories || [])];
  if (cs.includes(chemin)) { toast("Déjà choisie."); return; }
  if (cs.length >= 3) { toast("Trois catégories au plus : retirez-en une d'abord.", "erreur"); return; }
  cs.push(chemin);
  sauverFiche({ kdp: { categories: cs } });
  toast("Catégorie ajoutée.", "ok");
}

async function categoriesIA(el) {
  const fr = E.livre.fiche.langue !== "en";
  const ok = await confirmer("Catégories proposées par DeepSeek", `<p>Le titre, la 4e, la description et le début du livre seront envoyés à DeepSeek. ${fr ? "Il choisira trois catégories <b>uniquement dans la vraie liste</b> du sélecteur KDP d'amazon.fr ; toute catégorie inventée est écartée." : "Pour amazon.com, RAMI n'a pas la liste officielle : les propositions seront des pistes à vérifier dans le sélecteur de KDP."}</p>`, "Envoyer à DeepSeek");
  if (!ok) return;
  toast("DeepSeek cherche… (une minute environ)");
  try {
    const r = await API.post(`/api/livres/${E.livre.id}/ia/categories`);
    if (!r.categories.length) { toast("Aucune proposition valable, réessayez.", "erreur"); return; }
    const html = `${r.categories.map((c, i) => `<label class="proposition" style="display:block;cursor:pointer"><input type="checkbox" data-i="${i}" checked> <b>${esc((c.chemin || "").replace(/^Livres > /, ""))}</b>${c.role ? ` <span class="pastille bleu">${esc(c.role)}</span>` : ""}<br><span class="aide">${esc(c.pourquoi || "")}</span></label>`).join("")}
      ${r.verifiees ? `<p class="aide">${r.categories.length > 1 ? "Ces chemins existent" : "Ce chemin existe"} dans le sélecteur KDP d’amazon.fr.${r.ecartees && r.ecartees.length ? ` ${r.ecartees.length} proposition(s) inventée(s) écartée(s).` : ""}</p>` : `<p class="pastille orange" style="white-space:normal">Non vérifiées : à retrouver telles quelles dans le sélecteur de KDP.</p>`}`;
    const v = await boite({ titre: "Proposition de DeepSeek", html, large: true, boutons: [{ texte: "Ne rien garder", valeur: null }, { texte: "Remplacer mes catégories", classe: "principal", valeur: "ok", avant: (b) => { categoriesIA.choix = $$("input[data-i]:checked", b).map((x) => r.categories[Number(x.dataset.i)].chemin); } }] });
    if (v !== "ok") return;
    sauverFiche({ kdp: { categories: categoriesIA.choix.slice(0, 3) } });
    setTimeout(() => ongletKdp(el), 700);
  } catch (e) { erreur(e); }
}

// --- Onglet Prompts ---------------------------------------------------------------------
//
// Bibliothèque de consignes prêtes à copier dans ChatGPT ou Claude, une ou plusieurs par
// étape du livre (app/prompts/bibliotheque.json). Les {variables} sont remplies avec la
// fiche du livre ; les [À COMPLÉTER : …] restent à remplir par l'auteur et sont surlignées.

function valeursPrompts() {
  const f = E.livre.fiche;
  const c = f.couverture || {};
  return {
    titre: f.titre || "", sous_titre: f.sous_titre || "", auteur: f.auteur || "",
    langue: f.langue === "en" ? "anglais" : "français",
    format: f.format === "6x9" ? "6 × 9 pouces (15,24 × 22,86 cm)" : "17 × 24,4 cm",
    mots: nb((E.livre.plan && E.livre.plan.mots) || 0), accroche: c.accroche || "", texte_4e: c.texte_4e || "",
    description: f.description || "",
  };
}

function remplirPrompt(texte) {
  const v = valeursPrompts();
  return texte.replace(/\{(\w+)\}/g, (m, k) => (k in v ? (v[k] || `[À COMPLÉTER : ${k.replace("_", " ")}]`) : m));
}

function surligner(texte) {
  return esc(texte).replace(/\[À COMPLÉTER[^\]]*\]/g, (m) => `<mark>${m}</mark>`);
}

async function copier(texte, message = "Prompt copié : collez-le dans ChatGPT ou Claude (Ctrl+V).") {
  try { await navigator.clipboard.writeText(texte); }
  catch (e) {
    const t = document.createElement("textarea");
    t.value = texte; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
  }
  toast(message, "ok");
}

async function ongletPrompts(el, reste) {
  const biblio = await API.get("/api/prompts");
  const etapes = biblio.etapes || [];
  const mes = biblio.mes_prompts || [];
  const choix = (reste && reste[0]) || (etapes[0] && etapes[0].id) || "mes";
  const liste = choix === "mes" ? mes.map((p, i) => ({ ...p, perso: i })) : ((etapes.find((e) => e.id === choix) || {}).prompts || []);
  const etape = etapes.find((e) => e.id === choix);
  el.innerHTML = `
  <div class="atelier-prompts">
    <aside class="plan">
      <h3>Étapes du livre</h3>
      ${etapes.map((e, i) => `<a href="#/livre/${encodeURIComponent(E.livre.id)}/prompts/${encodeURIComponent(e.id)}" class="${e.id === choix ? "actif" : ""}">${i + 1}. ${esc(e.titre)} <span class="mots">${(e.prompts || []).length}</span></a>`).join("")}
      <a href="#/livre/${encodeURIComponent(E.livre.id)}/prompts/mes" class="${choix === "mes" ? "actif" : ""}" style="margin-top:10px;font-weight:600">★ Mes prompts <span class="mots">${mes.length}</span></a>
      <div class="total"><input type="text" id="p-cherche" placeholder="Chercher un prompt…"></div>
    </aside>
    <div>
      <div class="carte" style="padding:14px 18px">
        <h2 style="margin:0 0 4px">${choix === "mes" ? "Mes prompts" : esc(etape ? etape.titre : "")}</h2>
        <p class="aide" style="margin:0">${choix === "mes" ? "Vos propres consignes, ou celles de la bibliothèque que vous avez adaptées. Elles sont gardées dans vos sauvegardes." : esc(etape ? etape.objectif : "")}</p>
        <p class="aide" style="margin:8px 0 0">Les informations du livre (titre, auteur, langue, 4e…) sont déjà remplies. Les passages <mark>[À COMPLÉTER : …]</mark> sont à remplacer avant d'envoyer. Ouvrez une nouvelle conversation par étape.
        <a href="https://chatgpt.com/" target="_blank" rel="noopener">Ouvrir ChatGPT</a> · <a href="https://claude.ai/new" target="_blank" rel="noopener">Ouvrir Claude</a></p>
        ${choix === "mes" ? `<p style="margin:10px 0 0"><button class="btn principal" id="p-nouveau" type="button">+ Nouveau prompt</button></p>` : ""}
      </div>
      <div id="p-liste">${liste.map((p, i) => cartePrompt(p, i)).join("") || `<p class="aide">Aucun prompt ici pour l'instant.</p>`}</div>
    </div>
  </div>`;
  const brancher = (racine, items) => {
    for (const b of $$(".p-copier", racine)) b.onclick = () => copier(remplirPrompt(items[Number(b.dataset.i)].texte));
    for (const b of $$(".p-adapter", racine)) b.onclick = () => editerPrompt({ ...items[Number(b.dataset.i)], titre: items[Number(b.dataset.i)].titre + " (ma version)" }, null, mes);
    for (const b of $$(".p-editer", racine)) b.onclick = () => editerPrompt(mes[Number(b.dataset.perso)], Number(b.dataset.perso), mes);
    for (const b of $$(".p-suppr", racine)) b.onclick = async () => {
      const k = Number(b.dataset.perso);
      if (!(await confirmer("Supprimer ce prompt ?", `<p>« ${esc(mes[k].titre)} » sera retiré de vos prompts.</p>`, "Supprimer", "danger"))) return;
      mes.splice(k, 1);
      await API.post("/api/prompts", { prompts: mes });
      ongletPrompts(el, ["mes"]);
    };
  };
  brancher($("#p-liste"), liste);
  if ($("#p-nouveau")) $("#p-nouveau").onclick = () => editerPrompt({ titre: "", quand: "", texte: "" }, null, mes);
  $("#p-cherche").oninput = (e) => {
    const q = e.target.value.trim().toLowerCase();
    if (q.length < 2) { $("#p-liste").innerHTML = liste.map((p, i) => cartePrompt(p, i)).join(""); brancher($("#p-liste"), liste); return; }
    const tous = [...etapes.flatMap((et) => (et.prompts || []).map((p) => ({ ...p, etape: et.titre }))), ...mes.map((p, i) => ({ ...p, perso: i, etape: "Mes prompts" }))];
    const trouves = tous.filter((p) => (p.titre + " " + p.quand + " " + p.texte).toLowerCase().includes(q));
    $("#p-liste").innerHTML = trouves.map((p, i) => cartePrompt(p, i)).join("") || `<p class="aide">Rien trouvé.</p>`;
    brancher($("#p-liste"), trouves);
  };
}

function cartePrompt(p, i) {
  const texte = remplirPrompt(p.texte || "");
  return `<div class="carte prompt">
    <div class="p-tete"><div><h3>${esc(p.titre)}</h3>${p.etape ? `<span class="pastille bleu">${esc(p.etape)}</span> ` : ""}<span class="aide">${esc(p.quand || "")}</span></div>
      <div class="p-actions">
        <button class="btn principal p-copier" data-i="${i}" type="button">Copier</button>
        ${p.perso !== undefined ? `<button class="btn p-editer" data-perso="${p.perso}" type="button">Modifier</button><button class="btn danger p-suppr" data-perso="${p.perso}" type="button">Supprimer</button>`
          : `<button class="btn p-adapter" data-i="${i}" type="button" title="Copier dans « Mes prompts » pour l'adapter">Adapter</button>`}
      </div></div>
    <details><summary>Voir le prompt (${nb((p.texte || "").split(/\s+/).length)} mots)</summary><pre class="p-texte">${surligner(texte)}</pre></details>
    ${p.apres ? `<p class="aide" style="margin:8px 0 0"><b>Ensuite :</b> ${esc(p.apres)}</p>` : ""}
  </div>`;
}

async function editerPrompt(p, index, mes) {
  const v = await boite({
    titre: index === null ? "Nouveau prompt" : "Modifier le prompt", large: true,
    html: `<label class="champ"><span>Titre</span><input type="text" id="e-titre" value="${esc(p.titre)}"></label>
      <label class="champ"><span>Quand s'en servir</span><input type="text" id="e-quand" value="${esc(p.quand || "")}"></label>
      <label class="champ"><span>Texte du prompt</span><textarea id="e-texte" rows="14" style="font-family:ui-monospace,Consolas,monospace;font-size:13px">${esc(p.texte || "")}</textarea>
      <small>Variables remplies automatiquement : {titre} {sous_titre} {auteur} {langue} {format} {mots} {accroche} {texte_4e} {description}. Écrivez [À COMPLÉTER : …] pour ce qu'il faudra remplir à la main.</small></label>`,
    boutons: [{ texte: "Annuler", valeur: null }, { texte: "Enregistrer", classe: "principal", valeur: "ok", avant: (b) => {
      const titre = $("#e-titre", b).value.trim();
      if (!titre || !$("#e-texte", b).value.trim()) { toast("Un titre et un texte, au moins.", "erreur"); return false; }
      editerPrompt.v = { titre, quand: $("#e-quand", b).value.trim(), texte: $("#e-texte", b).value };
    } }],
  });
  if (v !== "ok") return;
  if (index === null) mes.push(editerPrompt.v); else mes[index] = editerPrompt.v;
  try { await API.post("/api/prompts", { prompts: mes }); toast("Prompt enregistré dans « Mes prompts ».", "ok"); aller(`#/livre/${encodeURIComponent(E.livre.id)}/prompts/mes`); }
  catch (e) { erreur(e); }
}

// --- Sauvegardes --------------------------------------------------------------------------

function quand(iso) {
  if (!iso) return "jamais";
  const d = new Date(iso);
  return d.toLocaleDateString("fr-FR") + " à " + d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function bandeauSauvegarde(nbLivres) {
  const s = E.reglages.sauvegarde || {};
  if (!nbLivres) return "";
  if (!s.rappel) {
    return `<p class="aide" style="margin:-8px 0 16px">Dernière sauvegarde : ${quand(s.derniere)}${s.dossier_second ? " (en double sur " + esc(s.dossier_second) + ")" : ""}.</p>`;
  }
  return `<div class="bandeau-sauvegarde">
    <div><b>${s.derniere ? `Dernière sauvegarde il y a ${s.jours} jours.` : "Vos livres n'ont jamais été sauvegardés."}</b>
    Un ordinateur peut tomber en panne, être volé ou mis à jour de travers : gardez une copie de vos livres ailleurs, sur une clé USB ou un disque externe.
    ${s.dossier_second ? "" : "Choisissez ce second endroit dans « Réglages »."}</div>
    <button class="btn principal" id="b-sauver-bandeau" type="button">Sauvegarder maintenant</button></div>`;
}

function majPointSauvegarde() {
  const p = $("#point-sauver");
  if (p) p.hidden = !(E.reglages.sauvegarde && E.reglages.sauvegarde.rappel);
}

async function sauvegarder() {
  toast("Sauvegarde en cours…");
  try {
    await toutEnregistrer();
    const r = await API.post("/api/sauvegarder");
    E.reglages = await API.get("/api/reglages");
    majPointSauvegarde();
    const doublon = r.fichiers.length > 1;
    await boite({
      titre: r.erreurs.length ? "Sauvegarde faite, mais pas en double" : "Sauvegarde faite",
      html: `<p>Tous vos livres sont copiés (${nb(r.taille / 1048576, 1)} Mo) dans :</p>
        <ul>${r.fichiers.map((f) => `<li><code>${esc(f)}</code></li>`).join("")}</ul>
        ${r.erreurs.map((e) => `<p class="pastille rouge" style="white-space:normal">${esc(e)}</p>`).join("")}
        ${doublon ? "" : `<p><b>Conseil :</b> une copie sur le même ordinateur ne protège pas d'une panne. Dans « Réglages », indiquez un second dossier (clé USB, disque externe, dossier synchronisé comme OneDrive) : chaque sauvegarde y sera faite en double.</p>`}
        <p class="aide">Les sauvegardes ne s'effacent jamais. Pour retrouver un livre : Réglages, « Restaurer une sauvegarde ».</p>`,
      boutons: [{ texte: "Ouvrir le dossier", valeur: "ouvrir" }, { texte: "Télécharger une copie", valeur: "dl" }, { texte: "Fermer", classe: "principal", valeur: null }],
    }).then((v) => {
      if (v === "ouvrir") API.post("/api/ouvrir-sauvegardes").catch(erreur);
      if (v === "dl") location.href = "/api/sauvegarde.zip";
    });
  } catch (e) { erreur(e); }
}

async function restaurerSauvegarde() {
  const f = await choisirFichiers(false, ".zip,application/zip");
  if (!f.length) return;
  try {
    const r = await API.appel("POST", "/api/importer", f[0], { "X-Nom": encodeURIComponent(f[0].name) });
    toast(`${r.livres.length} livre(s) restauré(s).`, "ok");
    aller("#/");
    afficherBibliotheque();
  } catch (e) { erreur(e); }
}

// --- Mise à jour du programme ------------------------------------------------------------

async function installerMiseAJour() {
  const ok = await confirmer("Installer une mise à jour",
    `<p>Choisissez le fichier de mise à jour reçu (un zip « RAMI-mise-a-jour-… »).</p>
     <ul><li>une <b>sauvegarde de tous vos livres</b> est faite d'abord ;</li>
     <li>seul le programme est remplacé : <b>vos livres, sauvegardes et réglages ne bougent pas</b> ;</li>
     <li>l'ancienne version est gardée : « Revenir à la version précédente » la remet en un clic.</li></ul>`, "Choisir le fichier");
  if (!ok) return;
  const f = await choisirFichiers(false, ".zip,application/zip");
  if (!f.length) return;
  toast("Installation… (sauvegarde des livres d'abord)");
  try {
    await toutEnregistrer();
    const r = await API.appel("POST", "/api/mise-a-jour", f[0], { "X-Nom": encodeURIComponent(f[0].name) });
    await boite({ titre: "Mise à jour installée", html: `<p>Version ${esc(r.ancienne)} → <b>${esc(r.nouvelle)}</b>.</p><p>Vos livres ont été sauvegardés avant (<code>${esc(r.sauvegarde[0])}</code>).</p><p>RAMI va redémarrer : la page se rechargera toute seule.</p>`, boutons: [{ texte: "Redémarrer RAMI", classe: "principal", valeur: 1 }] });
    await redemarrer();
  } catch (e) { erreur(e); }
}

async function revenirVersion() {
  const ok = await confirmer("Revenir à la version précédente ?", "<p>Le programme d'avant la dernière mise à jour est remis en place. Vos livres ne bougent pas ; une sauvegarde est faite d'abord.</p>", "Revenir");
  if (!ok) return;
  try { await API.post("/api/revenir-version"); await redemarrer(); } catch (e) { erreur(e); }
}

async function redemarrer() {
  try { await API.post("/api/redemarrer"); } catch (e) { /* le serveur s'arrête */ }
  document.body.innerHTML = `<main style="text-align:center;padding-top:15vh"><h1>RAMI redémarre…</h1><p class="aide">Quelques secondes.</p><span class="attente"></span></main>`;
  for (let i = 0; i < 60; i++) {
    await pause(1000);
    try { const r = await fetch("/api/ping", { cache: "no-store" }); if (r.ok) { location.reload(); return; } } catch (e) { /* pas encore */ }
  }
  document.body.innerHTML = `<main style="text-align:center;padding-top:15vh"><h1>RAMI ne s'est pas relancé</h1><p>Relancez-le avec « Lancer RAMI ». Vos livres sont intacts.</p></main>`;
}

// --- Réglages et sortie ----------------------------------------------------------------

async function ouvrirReglages() {
  const r = await API.get("/api/reglages");
  Object.assign(r, await API.get("/api/version"));
  const html = `
    <h3>DeepSeek (facultatif)</h3>
    <p>RAMI marche entièrement sans intelligence artificielle. Avec une clé DeepSeek, quatre aides apparaissent : relecture orthographique, proposition de 4e de couverture, description Amazon et mots-clés.</p>
    <p class="aide">Le texte n'est envoyé à DeepSeek que lorsque vous cliquez sur un bouton ✦, après confirmation. Une clé se crée sur platform.deepseek.com (rubrique « API keys »), avec quelques euros de crédit : une relecture de chapitre coûte une fraction de centime.</p>
    <label class="champ"><span>Clé DeepSeek ${r.ia ? `<span class="pastille ok">enregistrée : ${esc(r.cle_masquee)}</span>` : ""}</span><input type="password" id="r-cle" placeholder="${r.ia ? "Laisser vide pour garder la clé actuelle" : "sk-…"}" autocomplete="off"></label>
    <label class="champ"><span>Modèle</span><input type="text" id="r-modele" value="${esc(r.modele)}"><small>« deepseek-chat » convient pour tout.</small></label>
    <p><button class="btn" id="r-tester" type="button">Tester la clé</button> <span id="r-test"></span></p>
    <h3>Sauvegarde en double</h3>
    <p class="aide">Chaque sauvegarde est faite dans <code>${esc(r.sauvegarde.dossier_principal)}</code>, et en double dans le dossier ci-dessous s'il est rempli : une clé USB, un disque externe ou un dossier synchronisé (OneDrive, Google Drive). Dernière sauvegarde : ${quand(r.sauvegarde.derniere)}.</p>
    <label class="champ"><span>Second dossier de sauvegarde</span><input type="text" id="r-second" value="${esc(r.sauvegarde.dossier_second)}" placeholder="par exemple E:\Sauvegardes RAMI"><small>Dans l'Explorateur Windows, ouvrez le dossier voulu, cliquez dans la barre d'adresse, copiez le chemin et collez-le ici.</small></label>
    <p><button class="btn" id="r-restaurer" type="button">Restaurer une sauvegarde…</button> <span class="aide">Les livres déjà présents ne sont jamais écrasés.</span></p>
    <h3>Bibliothèque</h3>
    <p class="aide">Vos livres sont dans : <code>${esc(r.dossier_livres)}</code>.</p>
    <h3>Programme</h3>
    <p class="aide">Version ${esc(r.version || "")}. Une mise à jour remplace seulement le programme : vos livres, sauvegardes et réglages ne sont jamais touchés, une sauvegarde est faite juste avant, et l'ancienne version est gardée.</p>
    <p><button class="btn" id="r-maj" type="button">Installer une mise à jour…</button>
    ${r.precedentes && r.precedentes.length ? `<button class="btn" id="r-retour" type="button">Revenir à la version précédente</button>` : ""}</p>`;
  const v = await boite({
    titre: "Réglages", html,
    apres: (b, fermer) => {
      $("#r-restaurer", b).onclick = () => { fermer(null); restaurerSauvegarde(); };
      $("#r-maj", b).onclick = () => { fermer(null); installerMiseAJour(); };
      if ($("#r-retour", b)) $("#r-retour", b).onclick = () => { fermer(null); revenirVersion(); };
      $("#r-tester", b).onclick = async () => {
        $("#r-test", b).innerHTML = `<span class="attente"></span>`;
        try { await API.post("/api/reglages/tester", { deepseek_cle: $("#r-cle", b).value }); $("#r-test", b).innerHTML = `<span class="pastille ok">La clé fonctionne</span>`; }
        catch (e) { $("#r-test", b).innerHTML = `<span class="pastille rouge">${esc(e.message)}</span>`; }
      };
    },
    boutons: [
      ...(r.ia ? [{ texte: "Supprimer la clé", classe: "danger", valeur: "suppr" }] : []),
      { texte: "Annuler", valeur: null },
      { texte: "Enregistrer", classe: "principal", valeur: "ok", avant: (b) => { ouvrirReglages.v = { cle: $("#r-cle", b).value.trim(), modele: $("#r-modele", b).value.trim(), second: $("#r-second", b).value.trim() }; } },
    ],
  });
  try {
    if (v === "suppr") await API.post("/api/reglages", { deepseek_cle: "" });
    else if (v === "ok") {
      const d = { deepseek_modele: ouvrirReglages.v.modele, dossier_sauvegarde: ouvrirReglages.v.second };
      if (ouvrirReglages.v.cle) d.deepseek_cle = ouvrirReglages.v.cle;
      await API.post("/api/reglages", d);
    } else return;
    E.reglages = await API.get("/api/reglages");
    majPointSauvegarde();
    toast("Réglages enregistrés.", "ok");
    router();
  } catch (e) { erreur(e); }
}

async function quitter() {
  const s = E.reglages.sauvegarde || {};
  const enRetard = s.jours === null || s.jours === undefined || s.jours >= 1;
  const v = await boite({
    titre: "Quitter RAMI ?",
    html: `<p>Tout est enregistré au fur et à mesure. Pour revenir, relancez « Lancer RAMI ».</p>
      ${enRetard ? `<p><b>Dernière sauvegarde : ${quand(s.derniere)}.</b> Avant de partir, une copie de sécurité de vos livres ne prend que quelques secondes.</p>` : ""}`,
    boutons: [{ texte: "Annuler", valeur: null }, ...(enRetard ? [{ texte: "Sauvegarder puis quitter", classe: "principal", valeur: "sauver" }] : []), { texte: "Quitter", classe: enRetard ? "" : "principal", valeur: "quitter" }],
  });
  if (!v) return;
  if (v === "sauver") {
    try { await API.post("/api/sauvegarder"); toast("Sauvegarde faite.", "ok"); await pause(600); } catch (e) { erreur(e); return; }
  }
  await toutEnregistrer();
  try { await API.post("/api/quitter"); } catch (e) { /* le serveur s'arrête */ }
  document.body.innerHTML = `<main style="text-align:center;padding-top:15vh"><h1>RAMI est fermé</h1><p>Vous pouvez fermer cet onglet.<br>Pour revenir : « Lancer RAMI ».</p></main>`;
}

// --- Démarrage ----------------------------------------------------------------------------

(async function demarrer() {
  $("#btn-reglages").onclick = () => ouvrirReglages().catch(erreur);
  $("#btn-sauver").onclick = () => sauvegarder();
  $("#btn-quitter").onclick = quitter;
  try { E.reglages = await API.get("/api/reglages"); majPointSauvegarde(); } catch (e) { erreur(e); }
  window.addEventListener("hashchange", router);
  router();
})();
