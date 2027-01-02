const el = id => document.getElementById(id);
const message = text => { el("message").textContent = text; };
const categories = {"":"À classer", conflits:"Conflits et tensions", catastrophes:"Catastrophes",
                    accidents:"Accidents", incendies:"Incendies"};
const mediaTypes = {unknown:"Non renseigné",broadcast:"Chaîne",newspaper:"Journal",magazine:"Revue",
                    independent:"Site indépendant",agency:"Agence"};
const genres = {unknown:"Non renseigné",news:"Actualité",analysis:"Analyse",editorial:"Éditorial",
                opinion:"Tribune",verification:"Vérification"};
const actions = {save:"Brouillon enregistré", publish:"Publié", reject:"Refusé", withdraw:"Retiré",
                 merge:"Fusion effectuée", merged:"Intégré à un autre dossier", split:"Sources séparées"};
const stamp = value => new Date(value).toLocaleString("fr-FR", {dateStyle:"short", timeStyle:"short"});

async function api(path, data) {
  const options = {cache:"no-store", headers:{"X-FakeNews":"editor"}};
  if (data) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const r = await fetch("/api/admin/" + path, options);
  if (r.status === 401 && path !== "login") location.reload();
  if (!r.ok) {
    const {detail} = await r.json();
    throw Error(typeof detail === "string" ? detail : "Vérifiez les champs et les codes pays à deux lettres.");
  }
  return r.json();
}

function add(parent, tag, value="", css="") {
  const node = document.createElement(tag);
  node.className = css;
  node.textContent = value;
  parent.append(node);
  return node;
}

function button(parent, title, run, css="secondary") {
  const b = add(parent, "button", title, css);
  b.onclick = async () => {
    b.disabled = true;
    try { await run(); } catch (error) { message(error.message); }
    finally { b.disabled = false; }
  };
}

let rows = [], current, dirty = false;
let saveTimer, saving;
const filter = el("filter");
let lastFilter = filter?.value;
const editable = row => ["pending","draft","comparisons"].includes(row.status);
function discard() {
  if (saving) {message("Enregistrement en cours, réessayez dans un instant.");return false;}
  if (dirty && !confirm("Abandonner les modifications non enregistrées ?")) return false;
  clearTimeout(saveTimer);
  return true;
}

function field(parent, obj, key, label, type="text") {
  const wrap = add(parent,"label",label);
  const choices = typeof type === "object";
  const input = add(wrap, choices ? "select" : type === "textarea" ? "textarea" : "input");
  if (choices) {
    for (const [id,title] of Object.entries(type)) add(input,"option",title).value = id;
  } else if (type !== "textarea") input.type = type;
  if (type === "checkbox") {
    wrap.className = "bar";
    input.checked = obj[key] !== false;
  } else input.value = obj[key] ?? "";
  input.disabled = !editable(current);
  input.oninput = () => {
    dirty = true;
    let value = input.value;
    if (key === "country" || key === "countries") value = value.toUpperCase().trim();
    obj[key] = type === "checkbox" ? input.checked : type === "date" ? value || null : value;
  };
  return input;
}

function source(parent, s, draft) {
  const card = add(parent,"section","","source");
  add(card,"small",s.date+" / "+s.language);
  add(card,"h3",s.name);
  const link = add(card,"a",s.title);
  if (/^https?:\/\//i.test(s.url)) link.href = s.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  if (s.original || draft.sources.some(x=>x.url!==s.url && x.title===s.title))
    add(card,"p","Reprise possible. Vérifiez le crédit.","notice");
  field(card,s,"selected","Retenir cette source","checkbox");
  s.media_type ??= "unknown";
  s.genre ??= "unknown";
  s.basis ??= "title";
  field(card,s,"media_type","Type de média à vérifier",mediaTypes);
  field(card,s,"genre","Genre de la publication",genres);
  field(card,s,"angle","Angle de l’article","textarea");
  field(card,s,"basis","Base de lecture",{title:"Titre seul",excerpt:"Extrait",article_body:"Texte de l’article"});
  field(card,s,"credit","Auteur ou agence");
  if (s.original) {
    const original = add(card,"a","Consulter la dépêche d’origine");
    if (/^https?:\/\//i.test(s.original)) original.href = s.original;
    original.target = "_blank";
    original.rel = "noopener noreferrer";
  } else field(card,s,"wire_url","Lien vers la dépêche reprise, si connu","url");
  field(card,s,"country","Pays du média (code ISO, facultatif)");
  if (draft.attachment) return;
  const info = add(card,"details");
  add(info,"summary","Déclaration et position");
  field(info,s,"author","Auteur de la déclaration");
  field(info,s,"statement","Déclaration rapportée","textarea");
  field(info,s,"stance","Position du média (note privée)",{unknown:"Indéterminée",report:"Rapporte sans avis",support:"Soutient",oppose:"Conteste"});
}

function render(row) {
  clearTimeout(saveTimer);
  current = row;
  dirty = false;
  const editor = el("editor");
  editor.oninput = null;
  editor.replaceChildren();
  for (const b of el("queue").children) {
    if (b.dataset.id === row?.id) b.setAttribute("aria-current","true");
    else b.removeAttribute("aria-current");
  }
  if (!row) { add(editor,"p","Aucun dossier dans cette liste.","notice"); return; }
  const draft = structuredClone(row.draft);
  const saved = add(editor,"small","","save-status");
  if (editable(row)) {
    saved.textContent = "Brouillon automatique activé";
    editor.oninput = () => {
      clearTimeout(saveTimer);
      saved.textContent = "Modifications en attente…";
      saveTimer = setTimeout(async () => {
        if (saving) await saving;
        if (current !== row || !dirty || editor.inert) return;
        const snapshot = structuredClone(draft);
        saving = api("reviews/"+row.id,{action:"save",version:row.version,draft:snapshot})
          .then(()=>{
            row.version++;
            row.draft = snapshot;
            row.status = "draft";
            dirty = JSON.stringify(draft)!==JSON.stringify(snapshot);
            saved.textContent = dirty ? "Modifications en attente…" : "Brouillon enregistré à "+new Date().toLocaleTimeString("fr-FR");
          }).catch(error=>{saved.textContent="Brouillon non enregistré. "+error.message;})
          .finally(()=>{saving=null;});
        await saving;
      },1400);
    };
  }
  const extra = {reason:"",target:""};
  async function decide(action) {
    if (["publish","withdraw","reject","merge","split"].includes(action) &&
        !confirm("Confirmer cette décision pour « "+draft.title+" » ?")) return;
    clearTimeout(saveTimer);
    editor.inert = true;
    let result;
    try {
      if (saving) await saving;
      result = await api("reviews/"+row.id,{action,version:row.version,draft,
        reason:extra.reason,target:action==="merge" ? extra.target || null : null});
    } finally { editor.inert = false; }
    dirty = false;
    const next = ["publish","reject"].includes(action) && filter.value==="pending";
    lastFilter = filter.value = next ? "pending" : result.status;
    await refresh(next ? undefined : row.id);
    message(actions[action]+".");
  }
  add(editor,"small","Reçu le "+stamp(row.created_at));
  add(editor,"h2",draft.attachment ? draft.sources[0].name : draft.title,"editor-title");
  if (draft.attachment) add(editor,"p",draft.title);
  if (row.parent) add(editor,"p","Dossier associé à "+(rows.find(x=>x.id===row.parent)?.draft.title || row.parent),"notice");
  if (draft.attachment) add(editor,"p","Source complémentaire pour une fiche existante","notice");
  if (row.status==="published" || draft.attachment) add(editor,"a","Ouvrir la fiche publique","back-link").href="/?event="+encodeURIComponent(draft.attachment || row.id);
  const history = add(editor,"details");
  add(history,"summary","Historique des décisions ("+row.history.length+")");
  for (const log of row.history) add(history,"p",stamp(log.at)+" — "+actions[log.action]+" "+log.reason);
  if (!draft.attachment) {
    field(editor,draft,"title","Titre du dossier");
    const meta = add(editor,"div","","fields");
    field(meta,draft,"category","Catégorie",categories);
    field(meta,draft,"date","Date de l’événement","date");
    field(meta,draft,"city","Ville ou lieu");
    field(meta,draft,"country","Pays de l’événement (ex. FR)");
    field(meta,draft,"countries","Pays concernés (ex. FR, ES)");
    field(editor,draft,"summary","Résumé en français","textarea");
  }
  add(editor,"h2","Sources à comparer");
  const grid = add(editor,"div","","sources");
  for (const s of draft.sources) source(grid,s,draft);
  if (editable(row) && !draft.attachment) {
    const manage = add(editor,"details");
    add(manage,"summary","Séparer ou fusionner des dossiers");
    button(manage,"Séparer les sources décochées",()=>decide("split"));
    const choices = {"":"Choisir un dossier à intégrer"};
    for (const r of rows) if (r.id!==row.id && editable(r) && !r.draft.attachment) choices[r.id]=r.draft.title;
    field(manage,extra,"target","Conserver cette fiche et ajouter les sources de",choices);
    button(manage,"Fusionner les sources",()=>decide("merge"));
  }
  if (editable(row)) field(editor,extra,"reason","Motif obligatoire pour un refus").oninput = e => {extra.reason=e.target.value; e.stopPropagation();};
  const preview = add(editor,"section");
  preview.hidden = true;
  preview.id = "preview";
  const bar = add(editor,"div","","bar actions");
  button(bar,"Aperçu",()=>{
    preview.hidden = false;
    preview.replaceChildren();
    add(preview,"small",[categories[draft.category],draft.date,draft.city,draft.country].filter(Boolean).join(" / "));
    add(preview,"h2",draft.title);
    add(preview,"p",draft.summary);
    for (const s of draft.sources.filter(s=>s.selected!==false)) {
      add(preview,"h3",s.name);
      add(preview,"small",[mediaTypes[s.media_type],genres[s.genre],s.credit].filter(Boolean).join(" · "));
      add(preview,"p",s.angle || "Angle à rédiger");
      if (s.statement) add(preview,"p",s.author+" — "+s.statement);
    }
    preview.scrollIntoView({block:"center"});
  });
  if (editable(row)) {
    button(bar,"Enregistrer le brouillon",()=>decide("save"));
    button(bar,"Refuser",()=>decide("reject"),"danger");
    button(bar,"Publier",()=>decide("publish"),"spacer");
  } else if (row.status==="published") button(bar,"Retirer du site",()=>decide("withdraw"),"danger");
}

function list(id) {
  const filtered = rows.filter(r=>filter.value==="pending" ? editable(r) : r.status===filter.value);
  el("count").textContent = filtered.length+" dossier"+(filtered.length===1?"":"s");
  el("queue").replaceChildren();
  for (const r of filtered) {
    const b=add(el("queue"),"button",r.draft.title || "Sans titre");
    b.dataset.id=r.id;
    const count=new Set(r.draft.sources.map(s=>s.name)).size;
    add(b,"small",categories[r.draft.category]+" / "+count+" média"+(count===1?"":"s"));
    if (r.draft.attachment) add(b,"small","Complément · " + r.draft.sources[0].name);
    add(b,"small",stamp(r.created_at)+(r.status==="draft"?" / Brouillon":""));
    b.onclick=()=>{if(discard()){message("");render(r);if(innerWidth<=800)el("editor").scrollIntoView();}};
  }
  render(filtered.find(r=>r.id===id) || filtered[0]);
}

async function published(path) {
  const response = await fetch("/api/events" + path, {cache:"no-store"});
  if (!response.ok) throw Error("Fiche indisponible. Actualisez la liste.");
  return response.json();
}

async function listComparisons(id) {
  const queue = el("queue");
  queue.replaceChildren();
  render(null);
  let offset = 0;
  do {
    const page = await published("?limit=100&offset=" + offset);
    if (filter.value !== "comparisons") return;
    for (const event of page.events) {
      const b = add(queue, "button", event.title);
      b.dataset.id = event.id;
      add(b, "small", event.date + " / " + event.media_names.join(", "));
      b.onclick = async () => {
        if (!discard()) return;
        message("");
        try {
          await openComparison(event.id);
          if (innerWidth <= 800) el("editor").scrollIntoView();
        } catch (error) {message(error.message);}
      };
    }
    offset = page.next_offset;
  } while (offset !== null);
  el("count").textContent = queue.children.length + " fiches publiques";
  if (queue.firstChild) await openComparison(id || queue.firstChild.dataset.id);
}

async function openComparison(id) {
  const editor = el("editor");
  current = {id, status:"comparisons"};
  const selected = current;
  dirty = false;
  editor.replaceChildren();
  add(editor, "p", "Chargement…");
  const event = await published("/" + encodeURIComponent(id));
  if (current !== selected) return;
  for (const b of el("queue").children) {
    if (b.dataset.id === id) b.setAttribute("aria-current","true");
    else b.removeAttribute("aria-current");
  }
  const {revision, declarations, validated_at} = event.comparison;
  const sources = {"":"Document officiel"};
  for (const c of event.coverages) sources[c.article_id] = c.media.name + " · " + c.title;
  editor.replaceChildren();
  add(editor, "h2", event.title);
  add(editor, "a", "Ouvrir la fiche publique", "back-link").href = "/?event=" + encodeURIComponent(id);
  if (revision) add(editor,"small","Rédaction locale · Version " + revision + " du " + stamp(validated_at));
  else if (declarations.length) add(editor,"p","Exemple de démonstration. Vérifiez les références avant validation.","notice");
  add(editor,"p","Une citation ne vaut pas approbation. Laissez les articles non lus hors du graphique. Justifiez chaque classement.");
  const refs = add(editor,"div");
  const statements = event.disputed_claims.flatMap(claim=>claim.statements);
  if (statements.length) {
    const label = add(editor,"label","Reprendre une déclaration du dossier");
    const pick = add(label,"select");
    add(pick,"option","Choisir une déclaration déjà attribuée").value="";
    for (const [i,s] of statements.entries())
      add(pick,"option",s.attributed_to+" — "+s.summary.slice(0,70)).value=i;
    pick.onchange = ()=>{
      if (!pick.value) return;
      const s = statements[Number(pick.value)];
      pick.value="";
      const existing = declarations.findIndex(r=>r.author===s.attributed_to && r.summary===s.summary);
      if (existing>=0) {refs.children[existing].scrollIntoView();return;}
      const article = s.article_ids.find(key=>Object.hasOwn(sources,key));
      if (!article) {message("La publication qui rapportait cette déclaration a été retirée.");return;}
      declarations.push({author:s.attributed_to,summary:s.summary,source_article_id:article,form:"paraphrase",ratings:{}});
      dirty=true;
      draw();
      message("Vérifiez le statut officiel de l’auteur et indiquez le pays de l’autorité.");
      refs.lastChild.querySelector("input").focus();
    };
  }

  function draw() {
    refs.replaceChildren();
    for (const [index, ref] of declarations.entries()) {
      const block = add(refs,"section");
      add(block,"h2","Déclaration " + (index + 1));
      const meta = add(block,"div","","fields");
      field(meta,ref,"country","Pays de l’autorité (deux lettres)");
      field(meta,ref,"author","Personne ou organisme");
      field(meta,ref,"form","Nature du texte",{paraphrase:"Paraphrase",citation:"Citation"});
      field(block,ref,"summary","Déclaration","textarea");
      const source = field(block,ref,"source_article_id","Source de la déclaration",sources);
      const official = add(block,"div");
      field(official,ref,"official_url","Lien du document officiel","url");
      field(official,ref,"official_date","Date du document","date");
      source.onchange = () => { official.hidden = Boolean(ref.source_article_id); };
      source.onchange();
      const totals = add(block,"p","","totals");
      totals.setAttribute("role","status");
      function previewPositions() {
        const groups = new Map();
        for (const c of event.coverages) {
          const stance = ref.ratings[c.article_id]?.stance;
          if (!stance) continue;
          const old = groups.get(c.media.id);
          groups.set(c.media.id,old && old!==stance ? "unknown" : stance);
        }
        totals.replaceChildren();
        for (const [key,label] of Object.entries({support:"Soutien",oppose:"Contestation",report:"Sans avis",unknown:"Indéterminé"}))
          add(totals,"span",label+" ("+[...groups.values()].filter(x=>x===key).length+")",key);
      }
      previewPositions();
      const grid = add(block,"div","","sources");
      for (const c of event.coverages) {
        const card = add(grid,"div","","source");
        add(card,"h3",c.media.name);
        const link = add(card,"a",c.title);
        if (/^https?:\/\//i.test(c.url)) link.href = c.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        add(card,"small",({title:"Titre seul",excerpt:"Extrait",article_body:"Texte de l’article"})[c.annotation_basis] +
          " · " + (c.reporting_credit || "Crédit inconnu"));
        add(card,"p",c.angle);
        const kind = c.genre === "opinion" ? "opinion" : c.original_url ? "wire" : "article";
        const rating = ref.ratings[c.article_id] ??= {stance:"",kind,reason:""};
        const stance = field(card,rating,"stance","Lecture de cette déclaration",{
          "":"Non analysé",unknown:"Indéterminée",report:"Rapporte sans avis",support:"Soutient",oppose:"Conteste"});
        const details = add(card,"div");
        field(details,rating,"kind","Attribution",{article:"Article",wire:"Reprise d’agence",opinion:"Tribune signée"}).disabled = kind !== "article";
        field(details,rating,"reason","Justification publique","textarea");
        details.hidden = !rating.stance;
        stance.onchange = () => { details.hidden = !rating.stance; previewPositions(); };
      }
      button(block,"Supprimer cette déclaration",()=>{
        if (!confirm("Retirer cette déclaration et ses annotations à la prochaine validation ?")) return;
        declarations.splice(index,1);
        dirty = true;
        draw();
      },"danger");
    }
  }
  draw();
  const bar = add(editor,"div","","actions bar");
  button(bar,"Ajouter une déclaration",()=>{
    declarations.push({form:"paraphrase",source_article_id:"",ratings:{}});
    dirty = true;
    draw();
    refs.lastChild.querySelector("input").focus();
  });
  button(bar,"Valider et publier la comparaison",async()=>{
    const data = declarations.map(ref=>{
      const {country,author,summary,form,source_article_id} = ref;
      if (!country || !author?.trim() || !summary?.trim() ||
          (!source_article_id && (!ref.official_date || !ref.official_url)))
        throw Error("Complétez le pays, l’auteur, la déclaration et sa source datée.");
      const ratings = Object.fromEntries(Object.entries(ref.ratings).filter(([,r])=>r.stance));
      if (Object.values(ratings).some(r=>!r.reason.trim())) throw Error("Justifiez chaque classement.");
      return {country,author,summary,form,source_article_id,ratings,
        official_url:source_article_id ? null : ref.official_url,
        official_date:source_article_id ? null : ref.official_date};
    });
    if (!confirm("Publier ces changements sur la fiche publique ?")) return;
    await api("comparisons/" + encodeURIComponent(id),{revision,declarations:data});
    if (selected === current) {
      await openComparison(id);
      message("Comparaison mise à jour.");
    }
  },"spacer");
}

async function refresh(id) {
  if (filter.value==="comparisons") return listComparisons(id);
  rows=await api("reviews");
  if (filter.value!=="comparisons") list(id);
}

if (el("login")) {
  el("login").onsubmit=async event=>{
    event.preventDefault();
    try {await api("login",{password:el("password").value}); location.reload();}
    catch(error){message(error.message);}
  };
} else {
  window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue=true;}});
  setInterval(async()=>{
    if (document.hidden || filter.value!=="pending" || dirty || saving) return;
    const selected = current;
    try {
      const fresh = await api("reviews");
      if (dirty || saving || current!==selected || filter.value!=="pending" || el("editor").inert) return;
      if (fresh.some(r=>editable(r) && !rows.some(old=>old.id===r.id))) {
        rows=fresh;
        list(selected?.id);
        message("Nouveaux dossiers reçus.");
      }
    } catch (error) {message(error.message);}
  },60000);
  filter.onchange=()=>{
    if (!discard()) {filter.value=lastFilter;return;}
    lastFilter=filter.value;
    el("queue").replaceChildren();
    render(null);
    el("editor").textContent = "Chargement…";
    message("");refresh().catch(e=>message(e.message));
  };
  el("logout").onclick=async()=>{if(discard()){await api("logout",{}); location.reload();}};
  el("refresh").onclick=()=>{if(discard())refresh(current?.id).catch(e=>message(e.message));};
  refresh().catch(e=>message(e.message));
}
