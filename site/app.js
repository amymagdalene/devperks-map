"use strict";

const repo = document.body.dataset.repo;
const today = new Date().toISOString().slice(0, 10);
const filters = document.getElementById("filters");
// The address of this script carries the site's version, and the list has to match it.
const LIST = "list.json" + new URL(document.currentScript.src).search;
const number = (n) => n.toLocaleString("en");

const remembered = {
  get country() {
    try { return localStorage.getItem("country") || ""; } catch { return ""; }
  },
  set country(code) {
    try { localStorage.setItem("country", code); } catch { /* private mode: nothing to keep */ }
  },
};

if (filters) startList();
startReports();

/* The list on the front page. The page comes with its first rows, and list.json brings every offer after that. */

function startList() {
  const staleDays = Number(document.body.dataset.staleDays);
  const views = document.getElementById("views");
  const table = document.getElementById("offers");
  const tbody = table.tBodies[0];
  const countryHead = document.getElementById("country-head");
  const count = document.getElementById("count");
  const empty = document.getElementById("empty");
  const more = document.getElementById("more");
  const fold = document.getElementById("fold");
  const PAGE = tbody.rows.length;
  let view = "open";
  let limit = PAGE;
  let offers = null;
  let loading = false;
  let sortedFor = null;

  // Every row is a copy of the first one on the page, so its HTML stays in build.py alone.
  const sample = tbody.rows[0].cloneNode(true);
  sample.querySelectorAll(".ends, .tag").forEach((part) => part.remove());

  function draw(offer) {
    const row = sample.cloneNode(true);
    const [about, duration, who, card, , checked, actions] = row.cells;
    const name = about.querySelector(".name");
    row.id = offer.slug;
    name.textContent = offer.name;
    name.href = `offer/${offer.slug}.html`;
    about.querySelector(".what").textContent = offer.what;
    about.querySelector(".catch").textContent = offer.conditions;
    duration.textContent = offer.duration;
    who.textContent = offer.who_text;
    card.textContent = offer.card_text;
    checked.querySelector("time").textContent = offer.checked;
    actions.querySelector("a").href = offer.source;
    if (offer.gone) {
      const label = offer.state === "closed" ? "Closed" : "Not real";
      name.insertAdjacentHTML("afterend", ` <span class="tag tag-${offer.state}">${label}</span>`);
      actions.querySelectorAll("[data-report]").forEach((button) => button.remove());
    } else if (offer.ends) {
      duration.insertAdjacentHTML("beforeend", `<span class="ends">Claim by <time>${offer.ends}</time></span>`);
    }
    return row;
  }

  function prepare(entry, order) {
    const offer = { only: [], not: [], tally: {}, ...entry, order };
    // The list may have been built before an offer's last day.
    if (offer.state === "open" && offer.ends < today) offer.state = "closed";
    offer.gone = offer.state !== "open";
    offer.stale = !offer.gone && (Date.parse(today) - Date.parse(offer.checked)) / 86400000 > staleDays;
    offer.text = [offer.name, offer.what, offer.conditions, offer.who_text, offer.search].join(" ").toLowerCase();
    offer.row = offer.gone ? null : tbody.rows.namedItem(offer.slug);
    return offer;
  }

  function load() {
    // The rows on the page are the right ones until somebody filters.
    const filtered = location.search !== "";
    table.setAttribute("aria-busy", String(filtered));
    table.hidden = false;
    count.textContent = filtered ? "Loading all offers" : "";
    count.classList.toggle("visually-hidden", !filtered);
    more.hidden = true;
    if (loading) return;
    loading = true;
    fetch(LIST).then((answer) => (answer.ok ? answer.json() : Promise.reject(answer))).then((entries) => {
      offers = entries.map(prepare);
      table.removeAttribute("aria-busy");
      count.classList.add("visually-hidden");
      update();
    }, () => {
      loading = false;
      table.hidden = location.search !== "";
      count.textContent = "The full list didn’t load.";
      count.classList.remove("visually-hidden");
      more.hidden = false;
      more.textContent = "Load it again";
    });
  }

  const inView = (offer, name) =>
    name === "gone" ? offer.gone : name === "stale" ? offer.stale : !offer.gone;

  /* What the "Where" column says for a country, its colour, and its place in the order. */
  function countryStatus(offer, code) {
    if (!code) return [offer.where, "", 0];
    const [yes, no] = offer.tally[code] || [0, 0];
    if (yes + no) {
      const tone = yes > no ? "good" : no > yes ? "bad" : "";
      return [`${yes} yes, ${no} no`, tone, { good: -2, bad: 1 }[tone] ?? 0];
    }
    if (offer.not.includes(code)) return ["Not offered", "bad", 1];
    if (offer.only[0] === "*" || offer.only.includes(code)) return ["Officially yes", "good", -1];
    if (offer.only.length) return ["Not offered", "bad", 1];
    // The company names the countries it leaves out, and this is not one of them.
    if (offer.not.length) return ["No ban listed", "", -0.5];
    return ["Not confirmed", "", 0];
  }

  function sortFor(code) {
    if (code === sortedFor) return;
    sortedFor = code;
    countryHead.textContent = code ? `In ${filters.country.selectedOptions[0].text}` : "Where";
    for (const offer of offers) offer.status = countryStatus(offer, code);
    // Reported first, then official, then not banned, then unconfirmed; not offered goes last.
    offers.sort((a, b) => a.status[2] - b.status[2] || a.order - b.order);
  }

  function show(found) {
    const rows = found.map((offer) => {
      offer.row ??= draw(offer);
      const cell = offer.row.querySelector(".country");
      [cell.textContent, cell.dataset.tone] = offer.status;
      cell.dataset.label = countryHead.textContent;
      return offer.row;
    });
    // Left alone when nothing changes, so that nobody loses their place.
    if (rows.length !== tbody.rows.length || rows.some((row, i) => row !== tbody.rows[i])) tbody.replaceChildren(...rows);
  }

  function update() {
    const params = new URLSearchParams([...new FormData(filters)].filter(([, value]) => value));
    if (view !== "open") params.set("view", view);
    const query = params.toString();
    history.replaceState(null, "", (query ? `?${query}` : location.pathname) + location.hash);

    const folded = [...document.querySelectorAll("#folded [name]")].filter((field) => params.has(field.name)).length;
    fold.textContent = folded ? `More filters (${folded})` : "More filters";
    if (!offers) return load();

    sortFor(filters.country.value);
    const words = filters.q.value.toLowerCase().split(/\s+/).filter(Boolean);
    const matching = offers.filter((offer) =>
      words.every((word) => offer.text.includes(word)) &&
      (!filters.type.value || offer.category === filters.type.value) &&
      (!filters.kind.value || offer.kind === filters.kind.value) &&
      (!filters.who.value || offer.who.includes(filters.who.value)) &&
      (!filters.nocard.checked || offer.card === "no"));
    const found = matching.filter((offer) => inView(offer, view));
    show(found.slice(0, limit));

    for (const button of views.querySelectorAll("button")) {
      button.querySelector(".n").textContent =
        number(matching.filter((offer) => inView(offer, button.dataset.view)).length);
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    }

    const left = found.length - limit;
    more.hidden = left <= 0;
    more.textContent = `Show ${Math.min(PAGE, left)} more of ${number(left)}`;

    const noneStale = view === "stale" && !offers.some((offer) => offer.stale);
    count.textContent = `${number(found.length)} offer${found.length === 1 ? "" : "s"} found`;
    table.hidden = !found.length;
    empty.hidden = found.length > 0;
    document.getElementById("clear").hidden = noneStale;
    document.getElementById("empty-text").textContent = noneStale
      ? `Every open offer was checked in the last ${staleDays} days.`
      : "No offer matches these filters.";
  }

  const restart = () => { limit = PAGE; update(); };

  filters.addEventListener("input", (event) => {
    if (event.target === filters.country) remembered.country = filters.country.value;
    restart();
  });
  filters.addEventListener("submit", (event) => event.preventDefault());
  fold.addEventListener("click", () => {
    fold.setAttribute("aria-expanded", String(fold.getAttribute("aria-expanded") === "false"));
  });
  views.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    view = button.dataset.view;
    restart();
  });
  more.addEventListener("click", () => {
    if (!offers) return load();
    const first = tbody.rows.length;
    limit += PAGE;
    update();
    tbody.rows[first]?.querySelector("a").focus();
  });
  document.getElementById("clear").addEventListener("click", () => {
    const code = filters.country.value;
    filters.reset();
    filters.country.value = code;
    restart();
    filters.q.focus();
  });

  const params = new URLSearchParams(location.search);
  for (const name of ["country", "q", "type", "kind", "who"]) {
    filters[name].value = params.get(name) || (name === "country" ? remembered.country : "");
    if (filters[name].selectedIndex === -1) filters[name].value = "";
  }
  filters.nocard.checked = params.has("nocard");
  if (["gone", "stale"].includes(params.get("view"))) view = params.get("view");
  update();
}

/* New files open in GitHub's editor, which makes the fork and the pull request. */

function startReports() {
  const newFile = (filename, value) => `${repo}/new/main?${new URLSearchParams({ filename, value })}`;

  document.getElementById("add-offer").href = newFile("offers/name-of-the-offer.yml", `name:
provider:
category: ai              # see the list of types in CONTRIBUTING.md
kind: free-plan           # free-plan, credit, trial, program
status: open              # open, closed, not-real
what:
duration:
who: [everyone]           # everyone, students, teachers, researchers, maintainers, startups, nonprofits
conditions:
card: unknown             # yes, no, unknown
official_countries: unknown   # all, unknown, a list such as [NP, IN], or a name from country-lists/
source: https://
last_checked: ${today}
`);

  const dialog = document.getElementById("report");
  const form = dialog.querySelector("form");
  const problem = document.getElementById("problem");
  let current = null;

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-report]");
    if (!button) return;
    const holder = button.closest("tr, article");
    current = { slug: holder.dataset.slug || holder.id, works: button.dataset.report };
    const name = holder.querySelector(".name").textContent;
    document.getElementById("report-title").textContent =
      current.works === "yes" ? `${name} works for me` : `${name} didn’t work for me`;
    form.country.value = filters?.country.value || remembered.country;
    form.note.value = "";
    problem.textContent = "";
    dialog.showModal();
  });

  document.getElementById("cancel").addEventListener("click", () => dialog.close());

  form.addEventListener("submit", (event) => {
    const user = form.user.value.trim().replace(/^@/, "");
    const note = form.note.value.trim().replace(/\s+/g, " ");
    const [field, message] =
      !form.country.value ? [form.country, "Choose the country you signed up from."] :
      !/^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/.test(user) ? [form.user, "Enter your GitHub username."] :
      note.length < 20 ? [form.note, "Write at least 20 characters about what happened."] : [];
    if (field) {
      event.preventDefault();
      problem.textContent = message;
      field.focus();
      return;
    }
    // JSON strings are valid YAML, so any character in the note is safe.
    const file = `works: ${current.works}\ndate: ${today}\nnote: ${JSON.stringify(note)}\n`;
    window.open(newFile(`reports/${current.slug}/${form.country.value}-${user}.yml`, file), "_blank", "noopener");
  });
}
