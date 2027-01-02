const page = document.querySelector("#page");
const status = document.querySelector("#status");
const params = new URLSearchParams(window.location.search);
const eventId = params.get("event");
const searchQuery = (params.get("q") ?? "").trim();
const pageSize = 100;
const sections = {
  conflits: "Conflits et tensions",
  catastrophes: "Catastrophes",
  accidents: "Accidents",
  incendies: "Incendies",
};
// Les anciens favoris utilisaient le libellé français dans « rubrique ».
const section = Object.keys(sections).find(key =>
  key === params.get("category") || sections[key] === params.get("rubrique")) || "";
const requestedOffset = Number(params.get("offset"));
const offset = Number.isSafeInteger(requestedOffset) && requestedOffset >= 0 ? requestedOffset : 0;
const countries = new Intl.DisplayNames("fr", { type: "region" });
const languages = new Intl.DisplayNames("fr", { type: "language" });
const dates = new Intl.DateTimeFormat("fr", { dateStyle: "long", timeZone: "UTC" });
const evidenceLabels = { article_body: "Texte de l’article", excerpt: "Extrait", title: "Titre seul" };

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function link(text, href, className) {
  const node = element("a", text, className);
  node.href = href;
  return node;
}

function countryName(code) {
  return code ? countries.of(code) : "Pays non renseigné";
}

function feedUrl(start, name = section, phrase = searchQuery) {
  const query = new URLSearchParams();
  if (phrase) query.set("q", phrase);
  else if (start) query.set("offset", start);
  if (name) query.set("category", name);
  if (!phrase && params.get("sort")==="media") query.set("sort","media");
  return query.size ? `/?${query}` : "/";
}

function eventUrl(id) {
  const query = new URLSearchParams({ event: id });
  if (searchQuery) query.set("q", searchQuery);
  else if (offset) query.set("offset", offset);
  if (section) query.set("category", section);
  if (params.get("sort")==="media") query.set("sort","media");
  return `/?${query}`;
}

function returnLink() {
  return link(searchQuery ? "Retour aux résultats" : "Retour au fil", feedUrl(offset), "back-link");
}

function eventMeta(event) {
  const meta = element("p", undefined, "meta");
  const date = element("time", dates.format(new Date(event.date)));
  date.dateTime = event.date;
  meta.append(element("span", sections[event.category] || "Non classé", "topic"), date,
    element("span", `${event.location.city}, ${countryName(event.location.country_code)}`));
  return meta;
}

function showFeedHeader() {
  if (!searchQuery && !eventId) document.querySelector(".nav-link").setAttribute("aria-current", "page");
  const form = element("form", undefined, "search-form");
  form.action = "/";
  form.setAttribute("role", "search");
  const label = element("label", "Rechercher un événement");
  label.htmlFor = "event-query";
  const input = element("input");
  input.id = "event-query";
  input.name = "q";
  input.type = "search";
  input.maxLength = 250;
  input.required = true;
  input.value = searchQuery;
  input.placeholder = section ? `Dans « ${sections[section]} »…` : "Rechercher un événement, un lieu…";
  if (section) {
    const filter = element("input");
    filter.type = "hidden";
    filter.name = "category";
    filter.value = section;
    form.append(filter);
    label.textContent = `Rechercher dans ${sections[section]}`;
  }
  const fields = element("div", undefined, "search-fields");
  const submit = element("button", "Rechercher");
  submit.type = "submit";
  fields.append(input, submit);
  form.append(label, fields);
  document.querySelector("#search").append(form);
}

function collectionRequest(payload, label) {
  const box = element("div", undefined, "collection");
  const button = element("button", label);
  const message = element("p", payload.q ? "Recherche dans les dossiers et les titres RSS collectés."
    : "Aucun média basé dans ce pays ne figure encore dans ce dossier.", "meta");
  if (payload.country_code) {
    const country = countryName(payload.country_code);
    box.append(element("strong", country));
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", country);
  }
  let requestId;
  const key = payload.q ? "search:" + payload.q : `collection:${payload.event_id}:${payload.country_code}`;
  let started;
  let timer;
  // Le suivi doit fonctionner même si le navigateur refuse le stockage local.
  function saveTracking(value) {
    if (!key) return;
    try {
      if (value) sessionStorage.setItem(key, value);
      else sessionStorage.removeItem(key);
    } catch { /* Suivi limité à la page courante. */ }
  }
  message.setAttribute("role", "status");
  const states = {
    review: "Source trouvée. Une vérification éditoriale est nécessaire avant publication.",
    published: "La fiche a été publiée.",
    empty: "Recherche terminée. Aucun résultat dans les données locales.",
    failed: "La collecte a échoué. Tu peux réessayer.",
  };
  function action(text) {
    button.textContent = text;
    button.disabled = false;
  }
  async function update(id) {
    clearTimeout(timer);
    timer = undefined;
    button.disabled = true;
    try {
      const options = { signal: AbortSignal.timeout(10000) };
      if (!id) {
        options.method = "POST";
        options.headers = { "Content-Type": "application/json" };
        options.body = JSON.stringify(payload);
      }
      const response = await fetch(id ? `/api/collections/${id}` : "/api/collections",
        { ...options, cache: "no-store" });
      if (id && response.status === 404) {
        requestId = undefined;
        saveTracking(null);
      }
      if (!response.ok) throw new Error();
      const job = await response.json();
      requestId = job.id;
      saveTracking(["queued", "review"].includes(job.status) ? job.id : null);
      if (job.status === "queued") {
        const seconds = Math.floor((Date.now() - started) / 1000);
        if (seconds >= 90) {
          message.textContent = "Le traitement prend plus de temps que prévu. Vérification automatique toutes les 30 secondes.";
          action("Vérifier l’état");
          timer = setTimeout(() => update(job.id), 30000);
          return;
        }
        message.textContent = `En file depuis ${seconds} s. Airflow passe chaque minute. Suivi automatique en cours.`;
        action("Vérifier l’état");
        timer = setTimeout(() => update(job.id), 4000);
        return;
      }
      message.textContent = states[job.status];
      if (job.status === "published") {
        if (job.event_id && !eventId) message.append(" ", link("Ouvrir la fiche", eventUrl(job.event_id)));
        button.replaceWith(link(searchQuery && !eventId ? "Relancer la recherche" : "Actualiser la fiche",
          window.location.href));
      } else if (job.status === "review") {
        action("Vérifier l’état");
        timer = setTimeout(() => update(job.id), 30000);
      } else {
        requestId = undefined;
        action(job.status === "empty" && payload.q ? "Vérifier les nouveaux titres" : "Réessayer");
      }
    } catch {
      message.textContent = "Suivi indisponible. Réessaie dans un instant.";
      action(requestId ? "Vérifier l’état" : "Réessayer");
    }
  }
  button.addEventListener("click", () => {
    if (!requestId || !timer) started = Date.now();
    message.textContent = requestId ? "Vérification…" : "Envoi de la demande…";
    update(requestId);
  });
  box.append(message, button);
  try { requestId = key && sessionStorage.getItem(key); } catch { /* Stockage désactivé. */ }
  if (requestId) {
    started = Date.now();
    message.textContent = "Reprise du suivi…";
    update(requestId);
  }
  return box;
}

function showFeed(feed) {
  const events = feed.events;
  const nav = element("nav", undefined, "sections");
  nav.setAttribute("aria-label", "Catégories");
  for (const key of ["", ...Object.keys(sections)]) {
    const tab = link(sections[key] || "Toutes les catégories", feedUrl(0, key));
    if (section === key) tab.setAttribute("aria-current", "page");
    nav.append(tab);
  }
  page.append(nav);
  if (!searchQuery) {
    const tools = element("div", undefined, "feed-tools");
    const checked = new Date().toLocaleTimeString("fr-FR",{hour:"2-digit",minute:"2-digit"});
    tools.append(element("span","Fil vérifié à " + checked,"checked"));
    const sort = element("select");
    sort.setAttribute("aria-label","Ordre des dossiers de la page");
    sort.append(new Option("Plus récents","date"), new Option("Plus de médias","media"));
    sort.value = params.get("sort")==="media" ? "media" : "date";
    if (sort.value === "media") events.sort((a,b)=>b.media_names.length-a.media_names.length);
    sort.onchange = () => {
      params.set("sort",sort.value);
      history.replaceState(null,"","?"+params);
      page.replaceChildren();
      showFeed(structuredClone(feedSnapshot));
      page.querySelector(".feed-tools select").focus();
    };
    tools.append(sort);
    page.append(tools);
    const input = document.querySelector("#event-query");
    const suggestions = element("datalist");
    suggestions.id = "suggestions";
    for (const item of events) suggestions.append(new Option(item.title,item.location.city));
    input.setAttribute("list",suggestions.id);
    page.append(suggestions);
  }
  if (searchQuery) {
    document.title = "FakeNews · Résultats de recherche";
    page.append(link("Retour au fil", feedUrl(0, section, ""), "back-link"), element("h1", `Résultats pour « ${searchQuery} »`, "result-heading"));
  } else {
    const title = element("div", undefined, "section-title");
    const scope = offset || feed.next_offset !== null ? " sur cette page" : "";
    title.append(element("h1", sections[section] || "À la une"),
      element("span", `${events.length} dossier${events.length === 1 ? "" : "s"}${scope}`, "tally"));
    page.append(title);
  }
  const lead = !searchQuery && !offset && events.length >= 3;
  let list = element("ul", undefined, lead ? "front" : "feed-list");
  page.append(list);
  for (const [index, event] of events.entries()) {
    if (lead && index === 3) {
      list = element("ul", undefined, "feed-list");
      page.append(element("h2", "Les autres dossiers", "archive"), list);
    }
    const card = element("li", undefined, "feed-item");
    const heading = element("h2");
    heading.append(link(event.title, eventUrl(event.id)));
    const sources = element("div", undefined, "byline");
    sources.append(element("b",event.media_names.length + (event.media_names.length===1 ? " média":" médias")));
    for (const name of event.media_names) sources.append(element("span", name));
    card.append(eventMeta(event), heading);
    if (!lead || index === 0 || index >= 3) card.append(element("p", event.summary, "summary"));
    card.append(sources);
    if (lead && index === 0) card.append(element("span", "Comparer les récits", "read"));
    list.append(card);
  }
  if (!events.length) {
    const message = section ? "Aucun résultat dans cette catégorie."
      : searchQuery ? "Aucun événement trouvé dans le corpus. Essaie avec d’autres mots-clés."
      : "Aucun événement sur cette page.";
    page.append(element("p", message, "notice"));
    if (section) page.append(link("Voir toutes les catégories", feedUrl(0, ""), "back-link"));
    else if (searchQuery) page.append(collectionRequest({ q: searchQuery }, "Demander une collecte"));
  }

  if (!searchQuery && (offset || feed.next_offset !== null)) {
    const pagination = element("nav", undefined, "pagination");
    pagination.setAttribute("aria-label", "Pages du fil");
    if (offset) pagination.append(link("Page précédente", feedUrl(Math.max(0, offset - pageSize))));
    if (feed.next_offset !== null) pagination.append(link("Page suivante", feedUrl(feed.next_offset)));
    page.append(pagination);
  }
}

const mediaTypes = {broadcast:"Chaîne",newspaper:"Journal",magazine:"Revue",independent:"Site indépendant",agency:"Agence"};
const genres = {news:"Actualité",analysis:"Analyse",editorial:"Éditorial",opinion:"Tribune",verification:"Vérification"};

function showCoverage(coverage) {
  const card = element("article", undefined, "coverage-card");
  const meta = [countryName(coverage.media.country_code), dates.format(new Date(coverage.publication_date)),
    languages.of(coverage.language)].join(" / ");
  card.append(element("p", meta, "meta"), element("h3", coverage.media.name));
  const labels = [mediaTypes[coverage.media.media_type], genres[coverage.genre]].filter(Boolean);
  if (labels.length) card.append(element("p", labels.join(" · "), "publication-type"));
  if (coverage.genre === "opinion") card.append(element("small","Cette tribune engage son auteur."));
  card.append(element("p", coverage.angle, "angle"));

  const details = element("p", evidenceLabels[coverage.annotation_basis], "evidence");
  if (coverage.reporting_credit) details.append(` / ${coverage.reporting_credit}`);
  card.append(details);
  if (coverage.original_url && /^https?:\/\//i.test(coverage.original_url))
    card.append(link("Consulter la dépêche reprise", coverage.original_url, "source-link"));
  const original = new URL(coverage.url);
  if (original.protocol === "https:" || original.protocol === "http:") {
    const source = link("Lire l’article original", original.href, "source-link");
    source.setAttribute("aria-label", `Lire l’article original de ${coverage.media.name} — ${coverage.title}`);
    card.append(source);
  }
  return card;
}

function showComparison(event) {
  const comparison = element("div", undefined, "comparison");
  const sources = new Map(event.coverages.map((item) => [item.article_id, item]));

  function addAttribution(parent, item) {
    parent.append(element("p", item.summary));
    const references = element("ul", undefined, "references");
    references.setAttribute("aria-label", "Sources");
    for (const id of item.article_ids) {
      const source = sources.get(id);
      if (!source) continue;
      const reference = element("li");
      reference.append(link(source.media.name, `#article-${encodeURIComponent(id)}`));
      references.append(reference);
    }
    parent.append(references);
  }

  if (event.reported_in_common.length) {
    const common = element("section", undefined, "comparison-section");
    common.append(element("h2", "Ce que les sources rapportent en commun"));
    for (const item of event.reported_in_common) addAttribution(common, item);
    comparison.append(common);
  }
  if (event.disputed_claims.length) {
    const disputed = element("section", undefined, "comparison-section");
    disputed.append(element("h2", "Versions contestées"));
    for (const claim of event.disputed_claims) {
      disputed.append(element("h3", claim.topic));
      for (const statement of claim.statements) {
        const item = element("div", undefined, "statement");
        item.append(element("h4", statement.attributed_to));
        addAttribution(item, statement);
        disputed.append(item);
      }
    }
    comparison.append(disputed);
  }
  return comparison;
}

const stanceLabels = {
  support: "Soutiennent", oppose: "Contestent", report: "Rapportent sans avis", unknown: "Position indéterminée",
};

function showPositions(event, cards, countLabel, comparison) {
  const {declarations, validated_by, validated_at} = event.comparison;
  if (!declarations.length) return element("p", "Position officielle non documentée", "notice");
  const panel = element("section", undefined, "positions");
  const left = element("div", undefined, "declaration");
  const label = element("label", "Déclaration étudiée");
  const select = element("select");
  for (const [index, ref] of declarations.entries()) {
    const option = element("option", countryName(ref.country) + " · " + (index + 1) + " sur " + declarations.length);
    option.value = index;
    select.append(option);
  }
  label.append(select);
  const detail = element("div");
  left.append(label, detail);
  const chart = element("div", undefined, "chart");
  panel.append(left, chart);
  const reset = element("button", "Tout afficher", "reset");
  const live = element("p", undefined, "meta");
  live.setAttribute("role", "status");
  const articles = new Map(event.coverages.map(c => [c.article_id, c]));
  const buttons = new Map();
  let ref;

  function filter(stance) {
    let count = 0;
    for (const card of cards.children) {
      const article = articles.get(card.id.slice("article-".length));
      card.hidden = Boolean(stance && (!ref.ratings[article.article_id] || ref.media_positions[article.media.id] !== stance));
      if (!card.hidden) count++;
    }
    countLabel.textContent = count + (count === 1 ? " article" : " articles");
    live.textContent = (stance ? stanceLabels[stance] + " · " : "") + countLabel.textContent +
      (count === 1 ? " affiché" : " affichés");
    for (const [key, button] of buttons) button.setAttribute("aria-pressed", String(key === stance));
  }

  function change() {
    ref = declarations[select.selectedIndex];
    const source = articles.get(ref.source_article_id);
    const origin = source ? "Rapportée par " + source.media.name : "Document officiel";
    const date = dates.format(new Date(source?.publication_date || ref.official_date));
    detail.replaceChildren(element("h2", ref.author),
      element("p", ref.form === "citation" ? "« " + ref.summary + " »" : ref.summary),
      element("small", countryName(ref.country) + " · " + (ref.form === "citation" ? "Citation" : "Paraphrase")),
      link(origin + " · " + date, source?.url || ref.official_url));
    chart.replaceChildren();
    buttons.clear();
    const total = Object.keys(ref.media_positions).length;
    if (total) {
      chart.append(element("h2", "Positions des médias"),
        element("p", "Sélectionnez une position pour filtrer les articles."));
      const plot = element("div", undefined, "plot");
      const ring = element("div", undefined, "ring");
      const centre = element("div");
      centre.append(element("strong", total),element("span",total===1?"média analysé":"médias analysés"));
      ring.append(centre);
      const legend = element("div");
      plot.append(ring,legend);
      chart.append(plot);
      let start = 0;
      const slices = [];
      for (const [key, title] of Object.entries(stanceLabels)) {
        const count = ref.counts[key];
        const share = count / total * 100;
        if (count) slices.push("var(--"+key+") "+start+"% "+(start+share)+"%");
        start += share;
        const button = element("button", undefined, "bar-row " + key);
        const track = element("span", undefined, "track");
        const fill = element("span");
        fill.style.width = (100 * count / total) + "%";
        track.append(fill);
        button.append(element("span", title), track, element("strong", count),element("small", Math.round(share)+" %"));
        button.disabled = !count;
        button.setAttribute("aria-controls", cards.id);
        button.onclick = () => filter(button.getAttribute("aria-pressed") === "true" ? null : key);
        buttons.set(key, button);
        legend.append(button);
      }
      ring.style.background = "conic-gradient(" + slices.join(",") + ")";
      const actions = element("div", undefined, "chart-actions");
      actions.append(live, reset);
      chart.append(actions, element("p", "Chaque média analysé compte une fois. Les reprises d’agence ne constituent pas des confirmations indépendantes."));
      if (Object.values(ref.ratings).some(r => r.kind === "opinion"))
        chart.append(element("p", "Pour une tribune, la position indiquée engage uniquement son auteur."));
    } else chart.append(element("h2", "Aucun média analysé pour cette déclaration"));
    chart.append(element("p", validated_by ? "Validation · " + validated_by + " · " +
      dates.format(new Date(validated_at)) : "Démonstration · Analyse des résumés du corpus", "credit"));

    for (const [index, item] of event.coverages.entries()) {
      const card = cards.children[index];
      card.querySelector(".reading")?.remove();
      const rating = ref.ratings[item.article_id];
      const reading = element("div", undefined, "reading");
      card.dataset.stance = rating?.stance || "";
      if (rating) {
        reading.classList.add(rating.stance);
        const title = {support:"Soutient", oppose:"Conteste", report:"Rapporte sans avis", unknown:"Position indéterminée"};
        const byline = rating.kind === "opinion" ? "Tribune de " + item.reporting_credit + " · Avis de l’auteur uniquement" :
          rating.kind === "wire" ? "Reprise de dépêche · " + item.reporting_credit : "";
        if (byline) reading.append(element("small", byline));
        reading.append(element("strong", title[rating.stance]), element("p", rating.reason));
        if (ref.media_positions[item.media.id] !== rating.stance)
          reading.append(element("p", "Les articles de ce média divergent. Le graphique le classe en position indéterminée."));
      } else reading.append(element("strong", "Article non analysé pour cette déclaration"));
      card.querySelector(".evidence").before(reading);
    }
    filter(null);
  }
  reset.onclick = () => filter(null);
  comparison.addEventListener("click", e => {
    if (e.target.closest(".references a")) filter(null);
  });
  select.onchange = change;
  change();
  return panel;
}

function showEvent(event) {
  document.title = `${event.title} · FakeNews`;
  const header = element("header", undefined, "event-heading");
  header.append(returnLink(), eventMeta(event),
    element("h1", event.title), element("p", event.summary, "intro"));

  const coverage = element("section", undefined, "coverage-section");
  const title = element("div", undefined, "section-title");
  const count = event.coverages.length;
  title.append(element("h2", "Couvertures médiatiques"), element("p", `${count} article${count === 1 ? "" : "s"}`, "meta"));
  coverage.append(title);

  if (event.missing_coverage_country_codes.length) {
    const countries = event.missing_coverage_country_codes.map(countryName).join(", ");
    coverage.append(element("p", `Couverture locale manquante pour ces pays : ${countries}. Toute nouvelle source doit être validée avant publication.`, "notice"));
  }
  const cards = element("div", undefined, "coverage-grid");
  cards.id = "articles";
  for (const item of event.coverages) {
    const card = showCoverage(item);
    card.id = `article-${item.article_id}`;
    cards.append(card);
  }
  coverage.append(count ? cards : element("p", "Aucune couverture disponible pour cet événement."));
  const comparison = showComparison(event);
  page.append(header, showPositions(event, cards, title.lastChild, comparison), coverage, comparison);
}

let feedSnapshot;
showFeedHeader();
status.textContent = "Chargement de l’actualité…";
try {
  let path;
  if (eventId) {
    path = `events/${encodeURIComponent(eventId)}`;
  } else {
    const query = new URLSearchParams(searchQuery ? { q: searchQuery } : { limit: pageSize, offset });
    if (section) query.set("category", section);
    if (searchQuery) status.textContent = "Recherche en cours…";
    path = `${searchQuery ? "search" : "events"}?${query}`;
  }
  const response = await fetch(`/api/${path}`, { signal: AbortSignal.timeout(12000) });
  if (eventId && response.status === 404) {
    page.append(element("h1", "Événement introuvable"), returnLink());
  } else {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (eventId) showEvent(data);
    else {
      feedSnapshot = structuredClone(data);
      showFeed(data);
      if (!searchQuery) setInterval(async () => {
        if (document.hidden) return;
        try {
          const response = await fetch("/api/"+path,{cache:"no-store",signal:AbortSignal.timeout(10000)});
          if (!response.ok) throw Error();
          const fresh = await response.json();
          if (JSON.stringify(feedSnapshot) !== JSON.stringify(fresh)) {
            const focused = document.activeElement;
            const sortFocused = focused.matches(".feed-tools select");
            if (page.contains(focused) && !sortFocused) return;
            feedSnapshot = structuredClone(fresh);
            page.replaceChildren();
            showFeed(fresh);
            if (sortFocused) page.querySelector(".feed-tools select").focus({preventScroll:true});
          }
          page.querySelector(".checked").textContent = "Fil vérifié à " + new Date().toLocaleTimeString("fr-FR",{hour:"2-digit",minute:"2-digit"});
        } catch { page.querySelector(".checked").textContent = "Mise à jour indisponible"; }
      },60000);
    }
  }
  status.hidden = true;
} catch {
  const message = !eventId && searchQuery ? "La recherche est temporairement indisponible."
    : "Le catalogue est temporairement indisponible.";
  status.hidden = true;
  const notice = element("p", message, "notice");
  notice.setAttribute("role", "alert");
  const retry = element("button", "Réessayer");
  retry.addEventListener("click", () => window.location.reload());
  page.append(notice, retry);
}
