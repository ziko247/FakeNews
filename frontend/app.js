const page = document.querySelector("#page");
const status = document.querySelector("#status");
const params = new URLSearchParams(window.location.search);
const eventId = params.get("event");
const searchQuery = (params.get("q") ?? "").trim();
const pageSize = 20;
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

function feedUrl(start) {
  return start ? `/?offset=${start}` : "/";
}

function eventUrl(id) {
  const query = new URLSearchParams({ event: id });
  if (searchQuery) query.set("q", searchQuery);
  else if (offset) query.set("offset", offset);
  return `/?${query}`;
}

function returnLink() {
  const href = searchQuery ? `/?${new URLSearchParams({ q: searchQuery })}` : feedUrl(offset);
  return link(searchQuery ? "← Retour aux résultats" : "← Retour au fil", href, "back-link");
}

function eventMeta(event) {
  const meta = element("p", undefined, "meta");
  const date = element("time", dates.format(new Date(event.date)));
  date.dateTime = event.date;
  meta.append(date, ` · ${event.location.city}, ${countryName(event.location.country_code)}`);
  return meta;
}

function showFeedHeader() {
  if (!searchQuery) document.querySelector(".nav-link").setAttribute("aria-current", "page");
  const header = element("header", undefined, "feed-heading");
  header.append(
    element("h1", "Actualités à comparer"),
    element("p", "Retrouvez les événements et découvrez comment différents médias les couvrent.", "intro"),
  );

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
  input.placeholder = "Par exemple, une phrase entendue au journal";
  const fields = element("div", undefined, "search-fields");
  const submit = element("button", "Rechercher");
  submit.type = "submit";
  fields.append(input, submit);
  form.append(label, fields);
  header.append(form);
  page.append(header);
}

function collectionRequest(payload, label) {
  const box = element("div", undefined, "collection");
  const button = element("button", label);
  const message = element("p", payload.q ? "Recherche dans les dossiers et les titres RSS collectés."
    : "Recherche parmi les médias dont le pays est vérifié.", "meta");
  let requestId;
  message.setAttribute("role", "status");
  const states = {
    queued: "Demande enregistrée. En attente du prochain passage d’Airflow.",
    review: "Sources trouvées. La publication attend une vérification éditoriale.",
    published: "La fiche a été publiée.",
    empty: "Aucune source correspondante dans les données disponibles.",
    failed: "La collecte a échoué. Tu peux réessayer.",
  };
  async function update(id, attempts = 0) {
    try {
      const options = { signal: AbortSignal.timeout(10000) };
      if (!id) {
        options.method = "POST";
        options.headers = { "Content-Type": "application/json" };
        options.body = JSON.stringify(payload);
      }
      const response = await fetch(id ? `/api/collections/${id}` : "/api/collections", options);
      if (!response.ok) throw new Error();
      const job = await response.json();
      requestId = job.id;
      message.textContent = states[job.status];
      if (job.status === "published") {
        if (job.event_id && !eventId) message.append(" ", link("Ouvrir la fiche", eventUrl(job.event_id)));
        button.replaceWith(link(searchQuery && !eventId ? "Relancer la recherche" : "Actualiser la fiche",
          window.location.href));
      } else if (job.status === "queued" && attempts < 24) {
        setTimeout(() => update(job.id, attempts + 1), 4000);
      } else if (job.status === "queued" || job.status === "review") {
        button.textContent = "Vérifier l’état";
        button.disabled = false;
      } else if (job.status === "failed" || (job.status === "empty" && payload.q)) {
        requestId = undefined;
        button.textContent = job.status === "empty" ? "Vérifier les nouveaux titres" : "Réessayer";
        button.disabled = false;
      }
    } catch {
      message.textContent = "Suivi indisponible. Réessaie dans un instant.";
      button.disabled = false;
    }
  }
  button.addEventListener("click", () => {
    button.disabled = true;
    message.textContent = "Envoi de la demande…";
    update(requestId);
  });
  box.append(button, message);
  return box;
}

function showFeed(feed) {
  if (searchQuery) {
    document.title = "FakeNews · Résultats de recherche";
    page.append(element("h2", "Résultats de recherche", "result-heading"));
  }
  const list = element("ul", undefined, "feed-list");
  for (const event of feed.events) {
    const card = element("li", undefined, "feed-item");
    const heading = element("h2");
    heading.append(link(event.title, eventUrl(event.id)));
    card.append(eventMeta(event), heading, element("p", event.summary, "summary"));
    list.append(card);
  }
  page.append(list);
  if (!feed.events.length) {
    const message = searchQuery ? "Aucun événement trouvé dans le corpus. Essaie avec d’autres mots-clés."
      : "Aucun événement sur cette page.";
    page.append(element("p", message, "notice"));
    if (searchQuery) page.append(collectionRequest({ q: searchQuery }, "Demander une collecte"));
  }

  if (!searchQuery && (offset || feed.next_offset !== null)) {
    const pagination = element("nav", undefined, "pagination");
    pagination.setAttribute("aria-label", "Pages du fil");
    if (offset) pagination.append(link("Page précédente", feedUrl(Math.max(0, offset - pageSize))));
    if (feed.next_offset !== null) pagination.append(link("Page suivante", feedUrl(feed.next_offset)));
    page.append(pagination);
  }
}

function showCoverage(coverage) {
  const card = element("article", undefined, "coverage-card");
  const meta = [countryName(coverage.media.country_code), dates.format(new Date(coverage.publication_date)),
    languages.of(coverage.language)].join(" · ");
  card.append(element("p", meta, "meta"), element("h3", coverage.media.name), element("p", coverage.angle, "angle"));

  const details = element("p", evidenceLabels[coverage.annotation_basis], "evidence");
  if (coverage.reporting_credit) details.append(` · ${coverage.reporting_credit}`);
  card.append(details);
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
    const missing = event.missing_coverage_country_codes.map(countryName).join(", ");
    coverage.append(element("p", `Couverture manquante dans le corpus — ${missing}.`, "notice"));
    for (const code of event.missing_coverage_country_codes) {
      coverage.append(collectionRequest({ event_id: event.id, country_code: code },
        `Chercher une source locale · ${countryName(code)}`));
    }
  }
  const cards = element("div", undefined, "coverage-grid");
  for (const item of event.coverages) {
    const card = showCoverage(item);
    card.id = `article-${item.article_id}`;
    cards.append(card);
  }
  coverage.append(count ? cards : element("p", "Aucune couverture disponible pour cet événement."));
  page.append(header, coverage, showComparison(event));
}

try {
  let path = `events?limit=${pageSize}&offset=${offset}`;
  if (eventId) {
    path = `events/${encodeURIComponent(eventId)}`;
  } else {
    showFeedHeader();
    if (searchQuery) {
      status.textContent = "Recherche en cours…";
      path = `search?${new URLSearchParams({ q: searchQuery })}`;
    }
  }
  const response = await fetch(`/api/${path}`, { signal: AbortSignal.timeout(12000) });
  if (eventId && response.status === 404) {
    page.append(element("h1", "Événement introuvable"), returnLink());
  } else {
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (eventId) showEvent(data);
    else showFeed(data);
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
