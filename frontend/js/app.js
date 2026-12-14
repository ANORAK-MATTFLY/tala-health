"use strict";
const $ = (id) => document.getElementById(id);
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---- Exam type tabs ----
const KINDS = {
  breast: null,
  cervix: { title: "Cancer du col de l'utérus", text: "Analyse des images de colposcopie et d'inspection visuelle (IVA) : modèle en cours d'intégration.", lead: "Module col de l'utérus bientôt disponible", link: "Importer une image de colposcopie" },
  prostate: { title: "Cancer de la prostate", text: "Analyse des IRM multiparamétriques de la prostate : modèle en cours d'intégration.", lead: "Module prostate bientôt disponible", link: "Importer une IRM de la prostate" },
};
let kind = "breast";
function setKind(k) {
  kind = k;
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.kind === k)));
  const info = KINDS[k];
  $("previewimg").hidden = !!info;
  $("soon").hidden = !info;
  $("modelline").hidden = !!info;
  $("drop").classList.toggle("off", !!info);
  $("dropsmall").hidden = !!info;
  $("dropalt").hidden = !!info;
  $("work").hidden = !!info;
  if (info) {
    $("soontitle").textContent = info.title;
    $("soontext").textContent = info.text;
    $("droplead").textContent = info.lead;
    $("droplink").textContent = info.link;
  } else {
    $("droplead").textContent = "Déposer votre image de mammographie ici ou";
    $("droplink").textContent = "Importer une mammographie";
  }
}
document.querySelector(".tabs").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-kind]");
  if (b) setKind(b.dataset.kind);
});
document.querySelector(".tabs").addEventListener("keydown", (e) => {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const ks = Object.keys(KINDS), i = ks.indexOf(kind);
  const next = ks[(i + (e.key === "ArrowRight" ? 1 : ks.length - 1)) % ks.length];
  setKind(next);
  $("tab-" + next).focus();
});

// ---- Help ----
$("helpbtn").addEventListener("click", () => $("help").showModal());
$("helpclose").addEventListener("click", () => $("help").close());
$("limits").addEventListener("click", () => { $("help").showModal(); $("limits-h").scrollIntoView(); });

// ---- Upload ----
const drop = $("drop");
drop.addEventListener("click", (e) => {
  if (kind !== "breast" || e.target.closest("#trysample")) e.preventDefault();
});
["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); if (kind === "breast") drop.classList.add("over"); }));
["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { if (kind === "breast") upload(e.dataTransfer.files); });
$("picker").addEventListener("change", (e) => { upload(e.target.files); e.target.value = ""; });
$("trysample").addEventListener("click", () => $("casescard").scrollIntoView({ behavior: "smooth", block: "start" }));

const pc = (p) => String(Math.round(p * 100)) + " %";
const num = (p, d = 2) => p.toFixed(d).replace(".", ",");
const SIDE = { L: "gauche", R: "droit" };
const LABEL = { Malignant: "Cancer (biopsie)", Benign: "Lésion bénigne (biopsie)", Normal: "Aucune anomalie" };

async function loadCases() {
  try {
    const res = await fetch("/api/breast/demo-cases");
    const list = await res.json();
    if (!res.ok || !Array.isArray(list)) throw new Error();
    $("cases").innerHTML = list.length ? list.map((c) =>
      `<li><button class="case" data-id="${esc(c.id)}"><b>${esc(c.title)}</b><span>${esc(c.subtitle)}</span></button></li>`).join("")
      : `<li class="muted">Aucun cas installé.</li>`;
  } catch (e) {
    $("cases").innerHTML = `<li class="muted">Service de détection indisponible. Lancez l'application avec ./run.sh.</li>`;
  }
}
$("cases").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-id]");
  if (b) run(`/api/breast/demo-cases/${encodeURIComponent(b.dataset.id)}/analyses`, null);
});


function upload(files) {
  files = Array.from(files);
  if (!files.length) return;
  if (files.length > 4) { showError("Importez au plus 4 images à la fois."); return; }
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f, f.name));
  run("/api/breast/analyses", fd);
}

function showError(text) {
  $("error").innerHTML = text;
  $("error").hidden = false;
}

async function run(url, body) {
  $("error").hidden = true;
  $("results").innerHTML = "";
  $("truthcard").hidden = true;
  document.querySelectorAll("button.case").forEach((b) => (b.disabled = true));
  $("status").innerHTML = `<span class="spinner"></span>Analyse en cours…`;
  try {
    const res = await fetch(url, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data.detail || {};
      let html = esc(d.message || `Échec de la requête (${res.status}).`);
      if (d.files) html += "<ul>" + d.files.map((f) => `<li><b>${esc(f.name)}</b> : ${esc(f.problem)}</li>`).join("") + "</ul>";
      showError(html);
      return;
    }
    show(data);
  } catch (e) {
    showError("Impossible de joindre le serveur. Est-il toujours lancé ?");
  } finally {
    $("status").innerHTML = "";
    document.querySelectorAll("button.case").forEach((b) => (b.disabled = false));
  }
}

// ---- Plain-language wording (for clinicians, no AI background needed) ----
// Natural frequencies: "out of 100 ..." rather than AUC, sensitivity or thresholds.
const per100 = (p) => Math.round(p * 100);
function oneIn(p) {  // 0.5 -> 2, 0.1 -> 10: for phrases like "environ 1 cancer sur 2"
  return Math.max(1, Math.round(1 / Math.max(p, 0.01)));
}
// How clear-cut the result is: distance of the score from the alert threshold.
function strength(score, thr) {
  const r = score / thr;
  if (r >= 1.5) return "Signal nettement au-dessus du seuil d'alerte";
  if (r >= 1) return "Signal juste au-dessus du seuil d'alerte : cas limite";
  if (r >= 0.75) return "Signal juste en dessous du seuil d'alerte : cas limite";
  return "Signal nettement en dessous du seuil d'alerte";
}
function dots(p, cls) {  // a row of 10 dots, p filled: a picture of "x out of 10"
  const filled = Math.round(p * 10);
  return `<span class="dots" aria-hidden="true">${Array.from({ length: 10 }, (_, i) =>
    `<i class="${i < filled ? cls : ""}"></i>`).join("")}</span>`;
}
function level(score, thr) {  // position on a 0–100 gauge where the alert threshold sits at the middle
  const pos = score <= thr ? (score / thr) * 50 : 50 + Math.min(1, (score - thr) / (1 - thr)) * 50;
  return Math.max(2, Math.min(100, pos));
}
function gauge(score, thr, flagged) {
  return `<div class="gauge" role="img" aria-label="${flagged ? "Au-dessus" : "En dessous"} du seuil d'alerte">
      <div class="fill ${flagged ? "bad" : ""}" style="width:${level(score, thr)}%"></div>
      <div class="thr" style="left:50%"></div>
    </div>
    <div class="gauge-ends"><span>Faible</span><span>seuil d'alerte</span><span>Élevé</span></div>`;
}

function show(data) {
  const ev = data.evaluation || {};
  const thr = ev.threshold;
  if (data.problems && data.problems.length) {
    showError("Certains fichiers n'ont pas pu être lus :<ul>" +
      data.problems.map((f) => `<li><b>${esc(f.name)}</b> : ${esc(f.problem)}</li>`).join("") + "</ul>");
  }
  $("results").innerHTML = data.results.map((r) => card(r, ev)).join("");
  const breasts = data.breasts || [];
  const missed = `environ 1 cancer sur ${oneIn(1 - ev.sensitivity)}`;
  // "Chance of cancer" as measured in the evaluation study, always shown with how common cancer was in that study.
  const prev = ev.study_prevalence;
  const rate = (b) => (b.cancer_rate_in_study === null || b.cancer_rate_in_study === undefined ? "" :
    `<div class="rate"><div class="rate-n">${Math.round(b.cancer_rate_in_study * 20) * 5} %</div>
      <div class="rate-t">des seins ayant un résultat semblable avaient un cancer dans notre étude</div></div>
     ${prev ? `<p class="rate-warn">⚠ Dans cette étude, ${prev >= 0.45 && prev <= 0.55 ? "1 sein sur 2" : per100(prev) + " seins sur 100"}
       avait un cancer. En dépistage, c'est bien moins de 1 sur 100 : chez une femme dépistée, le risque réel est
       nettement plus faible que ce pourcentage.</p>` : ""}`);
  const falseAlarm = `environ 1 sein sans anomalie sur ${oneIn(1 - ev.specificity)}`;
  $("breasts").innerHTML = breasts.map((b) => {
    const who = b.side ? `Sein ${SIDE[b.side] || b.side}` : esc(b.names[0]);
    const views = b.views > 1 ? `analyse des ${b.views} vues` : "analyse d'une seule vue";
    if (b.flagged) {
      return `<div class="breast-row">
        <div class="who">${who}</div>
        <div class="verdict bad">⚠ Image suspecte : à faire relire en priorité par un radiologue</div>
        ${rate(b)}
        ${gauge(b.score, thr, true)}
        <p class="explain">${strength(b.score, thr)} · ${views}.<br>
          Ce n'est pas un diagnostic : le modèle signale aussi ${falseAlarm}.</p>
      </div>`;
    }
    return `<div class="breast-row">
        <div class="who">${who}</div>
        <div class="verdict good">✓ Pas de signe suspect détecté</div>
        ${rate(b)}
        ${gauge(b.score, thr, false)}
        <p class="explain">${strength(b.score, thr)} · ${views}.<br>
          <b>Cela n'exclut pas un cancer</b> : le modèle laisse passer ${missed}.
          L'avis du radiologue et l'examen clinique restent indispensables.</p>
      </div>`;
  }).join("");
  $("verdict").hidden = !breasts.length;
  if (data.case) {
    const c = data.case, t = c.truth;
    const flagged = breasts.some((b) => b.flagged);
    const isCancer = t.label === "Malignant";
    const agree = isCancer === flagged;
    const what = t.abnormality === "mass" ? "masse" : t.abnormality === "calcification" ? "calcifications"
      : t.abnormality === "both" ? "masse et calcifications" : "";
    const outcome = agree
      ? (isCancer ? "✓ Le modèle a bien signalé ce cancer." : "✓ Le modèle n'a pas signalé ce sein, à juste titre.")
      : (isCancer ? `✗ Le modèle n'a pas signalé ce cancer : c'est un exemple des cancers qu'il manque (${missed}).`
                  : "✗ Le modèle a signalé ce sein à tort : c'est une fausse alerte.");
    $("truth").innerHTML =
      `<p class="truth-line"><span class="badge ${isCancer ? "bad" : "good"}">${esc(LABEL[t.label] || t.label)}</span>` +
      ` Sein ${esc(SIDE[t.side] || t.side)} · patiente de ${t.age} ans${what ? " · " + what : ""}</p>` +
      `<p class="truth-outcome ${agree ? "ok" : "ko"}">${outcome}</p>` +
      `<p class="hint">Source : ${esc(c.source)}. La base indique le diagnostic par sein, pas l'emplacement exact de la lésion.</p>`;
    $("truthcard").hidden = false;
  }
  if (thr !== undefined) {
    const n = ev.n || {};
    const total = (n.Malignant || 0) + (n.Benign || 0) + (n.Normal || 0);
    $("stats").innerHTML =
      freq(ev.sensitivity, "cancers sont signalés par le modèle", "bad") +
      freq(1 - ev.specificity, "seins sans anomalie sont signalés à tort (fausses alertes)", "warn") +
      freq(ev.flagged_benign, "lésions bénignes sont signalées", "warn");
    $("perfnote").innerHTML =
      `Mesuré sur ${total.toLocaleString("fr-FR")} seins dont le diagnostic est connu (base publique CMMD, patientes chinoises). ` +
      `<b>Jamais encore vérifié sur des patientes africaines</b> : les chiffres peuvent être différents en RDC.` +
      `<details class="tech"><summary>Détails techniques</summary>` +
      `AUC cancer / sein sans anomalie : ${num(ev.auc_malignant_vs_normal)} · AUC cancer / lésion bénigne : ${num(ev.auc_malignant_vs_benign)} · ` +
      `seuil d'alerte : score ${num(thr, 3)} (spécificité ${per100(ev.specificity)} %) · ` +
      `${n.Malignant || "?"} seins avec cancer, ${n.Benign || "?"} avec lésion bénigne, ${n.Normal || "?"} sans anomalie.</details>`;
    $("perf").hidden = false;
  }
  document.querySelectorAll(".flipper").forEach((b) => b.addEventListener("click", () => {
    const fig = b.closest(".det");
    const showHeat = fig.dataset.mode !== "heat";
    fig.dataset.mode = showHeat ? "heat" : "plain";
    fig.querySelector("img").src = showHeat ? fig.dataset.heat : fig.dataset.plain;
    b.textContent = showHeat ? "Voir l'image sans couleurs" : "Voir les zones colorées";
  }));
  $("verdict").scrollIntoView({ behavior: "smooth", block: "start" });
}

function freq(p, text, cls) {
  return `<div class="freq"><p class="freq-n"><b>${per100(p)}</b> sur 100</p>` +
    `<p class="freq-t">${text}</p>${dots(p, cls)}</div>`;
}

function card(r, ev) {
  const thr = ev.threshold;
  const flag = thr !== undefined && r.cancer > thr;
  const view = r.view ? r.view.replace(/^R/, "droit").replace(/^L/, "gauche") : "";
  const warn = r.warnings.length ? `<div class="msg warn">${r.warnings.map(esc).join("<br>")}</div>` : "";
  return `<section class="card det-card">
    <figure class="det" data-mode="heat" data-heat="${r.overlay}" data-plain="${r.image}">
      <img src="${r.overlay}" alt="Mammographie ${esc(r.name)} avec les zones colorées">
      <figcaption>${esc(r.name)}${view ? " · sein " + esc(view) : ""}</figcaption>
      <button class="linkbtn flipper" type="button">Voir l'image sans couleurs</button>
    </figure>
    <div class="det-info">
      ${warn}
      <div class="hero-label">Cette vue</div>
      ${r.cancer_rate_in_study === null || r.cancer_rate_in_study === undefined ? "" :
        `<div class="rate"><div class="rate-n">${Math.round(r.cancer_rate_in_study * 20) * 5} %</div>
          <div class="rate-t">des vues ayant un résultat semblable montraient un sein atteint de cancer dans notre étude</div></div>
         <p class="rate-note">Même mise en garde que pour le sein : pourcentage mesuré dans une étude où
           ${ev.study_prevalence >= 0.45 && ev.study_prevalence <= 0.55 ? "1 sein sur 2" : per100(ev.study_prevalence || 0) + " seins sur 100"}
           avait un cancer ; le risque réel d'une femme dépistée est bien plus faible.</p>`}
      <div class="view-verdict ${flag ? "bad" : "good"}">${flag ? "Signal au-dessus du seuil d'alerte" : "Signal en dessous du seuil d'alerte"}</div>
      ${thr !== undefined ? gauge(r.cancer, thr, flag) : ""}
      <p class="explain"><b>Zones colorées</b> (jaune à rouge) : endroits qui ont le plus attiré l'attention du modèle.
        Elles aident à orienter la relecture ; elles ne délimitent pas une tumeur.</p>
      <details class="tech"><summary>Détails techniques</summary>
        Score de cancer ${num(r.cancer, 3)}${thr !== undefined ? ` (seuil d'alerte ${num(thr, 3)})` : ""} ·
        masse ${num(r.mass, 3)} · calcifications suspectes ${num(r.calcification, 3)}.
        Ces scores vont de 0 à 1 ; ce ne sont pas des probabilités de cancer.
      </details>
    </div>
  </section>`;
}

loadCases();
