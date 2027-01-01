const $ = (id) => document.getElementById(id);
const grid = $("grid"), statusEl = $("status");
const items = new Map();      // stem -> {stem, name, done, version, state, view, error}
const queue = [];
let busy = false;
let colourReady = false;      // is the chosen colourising model downloaded
let toolReady = {};           // tool -> is its model downloaded

const ICONS = {
  left: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>',
  right: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>',
  redo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4v6h6"/><path d="M20 20v-6h-6"/><path d="M5.5 15a7.5 7.5 0 0 0 13 2M18.5 9a7.5 7.5 0 0 0-13-2"/></svg>',
  crop: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2v16h16M2 6h16v16"/></svg>',
  erase: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m7 20-4-4a2 2 0 0 1 0-2.8L13.2 3a2 2 0 0 1 2.8 0l5 5a2 2 0 0 1 0 2.8L11.8 20ZM8 8.2l7.8 7.8M7 20h14"/></svg>',
  scratches: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m13.5 10.5-9 9M12 6l6 6M14.5 8.5 18 5a2.1 2.1 0 0 1 3 3l-3.5 3.5M4 4v4M2 6h4M19 16v4M17 18h4"/></svg>',
  faces: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M9 10h.01M15 10h.01M8.5 14.5a4.5 4.5 0 0 0 7 0"/></svg>',
  colour: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3s7 7 7 11.5a7 7 0 0 1-14 0C5 10 12 3 12 3Z"/></svg>',
  tone: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
  down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0-4-4m4 4 4-4M5 21h14"/></svg>',
  step: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="13" height="14" rx="2"/><path d="m19 8 3 4-3 4"/></svg>',
  date: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M8 3v4M16 3v4"/></svg>',
  undo: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/></svg>',
  bin: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/></svg>',
  more: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M5 12h.01M12 12h.01M19 12h.01"/></svg>',
  tip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M8.5 14.5a6 6 0 1 1 7 0c-.6.5-.9 1-1 1.5h-5c-.1-.5-.4-1-1-1.5Z"/></svg>',
  ready: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.7 2.7L16 9.5"/></svg>',
  pencil: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19ZM14 7l3 3"/></svg>',
};

const ask = (text) => confirm(t(text));

let statusTimer = 0;

function setStatus(text, isError = false, brief = false) {
  clearTimeout(statusTimer);
  if (brief) statusTimer = setTimeout(setStatus, 8000, "");
  statusEl.textContent = t(text);
  statusEl.classList.toggle("err", isError);
}

function esc(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

// What was done to the photo: automatic steps as text, the user's own edits as [key, text] to undo.
function describe({ info, edits = {}, original }) {
  const auto = [], own = [];
  if (original === false) return { auto: [t("The original was deleted, so this photo can't be edited.")], own };
  if (edits.corners) own.push(["corners", "cropped by hand"]);
  else if (info && "cropped" in info) auto.push(info.cropped ? "cropped" : "no frame found");
  if ("rotation" in edits) own.push(["rotation", "rotated by hand"]);
  else if (info?.rotated) auto.push(`rotated ${info.rotated}°`);
  if (edits.color) own.push(["color", "colourised"]);
  if (edits.erase) own.push(["erase", "retouched"]);
  if (edits.faces) own.push(["faces", info?.faces === 0 ? "no faces to sharpen" : `faces sharpened ${Math.round(edits.faces * 100)}%`]);
  if (edits.tone) own.push(["tone", "light adjusted"]);
  return { auto: auto.map(t), own: own.map(([key, text]) => [key, t(text)]) };
}

function imgUrl(kind, item) {
  return `/img/${kind}/${encodeURIComponent(item.stem)}?v=${item.version}`;
}

// Finds the same control again after its container was redrawn.
function selectorOf(element) {
  return element.tagName + [...element.attributes].filter((a) => a.name.startsWith("data-") || a.name === "value")
    .map((a) => `[${a.name}="${CSS.escape(a.value)}"]`).join("");
}

let lostFocus = null;  // {stem, selector} of a control that is disabled while its photo is processed

function restoreFocus(card, item) {
  if (lostFocus?.stem !== item.stem || document.activeElement !== document.body) return;
  const target = card.querySelector(`${lostFocus.selector}:not(:disabled)`);
  if (!target) return;
  target.focus({ preventScroll: true });
  lostFocus = null;
}

// Reuses the pictures the card already has, and keeps the visible one until the next has loaded.
function showPhoto(photo, old, item, kind) {
  const urls = [imgUrl("original", item), imgUrl("result", item)], url = imgUrl(kind, item);
  let img = old.find((o) => o.getAttribute("src") === url);
  if (!img) {
    img = new Image();
    img.alt = "";
    img.loading = "lazy";
    img.onload = img.onerror = () => {
      if (img !== img.parentElement?.lastElementChild) return;  // switched back meanwhile
      for (const other of img.parentElement.children) other.hidden = other !== img;
    };
    img.src = url;
  }
  const others = old.filter((o) => o !== img && (!o.hidden || urls.includes(o.getAttribute("src"))));
  if (img.complete) others.forEach((o) => { o.hidden = true; });
  img.hidden = false;
  photo.append(...others, img);  // the current one is always the last
}

// What the cards and the large view both show: what was done to the photo, and the tools.
const isBlocked = (item) => item.state === "working" || item.state === "waiting";

function editsOf(item) {
  const { auto, own } = describe(item), disabled = isBlocked(item) ? "disabled" : "";
  const note = item.error ? `<span class="tag err">${esc(item.error)}</span>`
             : `<span class="tag">${esc(auto.join(" · "))}</span>`;
  const chips = own.map(([key, text]) => `<button type="button" class="chip" data-act="undo" data-key="${key}"
    title="Undo this" aria-label="Undo: ${text}" ${disabled}>${text} <span aria-hidden="true">×</span></button>`).join("");
  return `<div class="info">${note}${chips && `<div class="chips">${chips}</div>`}${own.length > 1 ? `<button type="button" class="reset" data-act="auto" title="Undo all your edits and go back to automatic" ${disabled}>Undo all</button>` : ""}</div>`;
}

// Over a photo in the queue: that it is being worked on, how far it is, and a button to give it up.
function workOf(item) {
  if (!isBlocked(item)) return "";
  const working = item.state === "working", percent = Math.round((item.part ?? 0) * 100);
  return `<div class="work"><span role="status">${item.cancelling ? "Cancelling…" : working ? "Processing…" : "Waiting…"}</span>
    ${!working || item.job ? `<button type="button" data-act="cancel" ${item.cancelling ? "disabled" : ""}>Cancel</button>` : ""}</div>
    ${item.job ? `<div class="bar" role="progressbar" aria-label="Processing" aria-valuenow="${percent}"><span style="width: ${percent}%"></span></div>` : ""}`;
}

// The tools. In the large view all of them; on a card the ones chosen in Settings in one row, the others in the menu below.
const MOST_ON_CARD = 4;
let onCard = (localStorage.getItem("cardTools") ?? "right,crop,colour,tone").split(",").slice(0, MOST_ON_CARD);

function toolButtons(item, where = "") {  // or "card", "menu"
  const locked = isBlocked(item) || item.original === false;
  const buttons = {
    left: `<button type="button" data-act="rotate" data-deg="-90" title="Rotate left" aria-label="Rotate left" ${item.done && !locked ? "" : "disabled"}>${ICONS.left}${where === "menu" ? "Rotate left" : "Left"}</button>`,
    right: `<button type="button" data-act="rotate" data-deg="90" title="Rotate right" aria-label="Rotate right" ${item.done && !locked ? "" : "disabled"}>${ICONS.right}${where === "menu" ? "Rotate right" : "Right"}</button>`,
    crop: `<button type="button" data-act="crop" title="Crop by hand" ${locked || item.file ? "disabled" : ""}>${ICONS.crop}Crop</button>`,
    erase: `<button type="button" data-act="erase" aria-pressed="${!!item.edits?.erase}" title="Paint over something to make it disappear" ${item.done && !locked ? "" : "disabled"}>${ICONS.erase}Erase</button>`,
    scratches: `<button type="button" data-act="scratches" title="Find scratches, creases and dust" ${item.done && !locked ? "" : "disabled"}>${ICONS.scratches}Scratches</button>`,
    faces: `<button type="button" data-act="faces" aria-pressed="${!!item.edits?.faces}" title="Make blurry faces sharp" ${item.done && !locked ? "" : "disabled"}>${ICONS.faces}Faces</button>`,
    colour: `<button type="button" data-act="color" aria-pressed="${!!item.edits?.color}" title="${item.edits?.color ? "Remove the added colour" : "Colourise a black-and-white photo with AI running on this computer. The colours are guesses, the details stay unchanged."}" ${item.done && !locked ? "" : "disabled"}>${ICONS.colour}Colour</button>`,
    tone: `<button type="button" data-act="tone" aria-pressed="${!!item.edits?.tone}" title="Brightness, warmth and contrast" ${item.done && !locked ? "" : "disabled"}>${ICONS.tone}Adjust</button>`,
    redo: `<button type="button" data-act="redo" title="Process again, keeping your saved edits" ${BATCH.redo(item) ? "" : "disabled"}>${ICONS.redo}Redo</button>`,
    down: `<button type="button" data-act="down" title="Download" ${BATCH.down(item) ? "" : "disabled"}>${ICONS.down}Download</button>`,
    ready: `<button type="button" data-act="ready" title="${item.edits?.ready ? "Put it back on the To do tab" : "Put it on the Done tab"}" ${BATCH.ready(item) ? "" : "disabled"}>${ICONS.ready}${item.edits?.ready ? "Not done" : "Done"}</button>`,
    delete: `<button type="button" data-act="delete" title="Delete this photo" aria-label="Delete this photo" ${free(item) ? "" : "disabled"}>${ICONS.bin}Delete</button>`,
  };
  if (where) for (const name in buttons) if (onCard.includes(name) !== (where === "card")) delete buttons[name];
  return Object.values(buttons).join("") + (where !== "card" ? "" :
    `<button type="button" data-act="more" popovertarget="more" title="More tools" aria-label="More tools">${ICONS.more}More</button>`);
}

// The menu with the other tools: one for all cards. The browser opens it, and closes it on Esc or a click beside it.
let menuItem = null, menuButton = null;

function fillMenu(item, button) {
  menuItem = item;
  menuButton = button;
  $("more").innerHTML = toolButtons(item, "menu");
  localise($("more"));
  placeMenu();
}

function placeMenu() {  // above or below its button, where there is more room
  if (!menuButton) return;
  const { style } = $("more"), { top, bottom, right } = menuButton.getBoundingClientRect(), above = top + bottom > innerHeight;
  style.right = `${document.documentElement.clientWidth - right}px`;
  style.top = above ? "auto" : `${bottom + 4}px`;
  style.bottom = above ? `${innerHeight - top + 4}px` : "auto";
  style.maxHeight = `${(above ? top : innerHeight - bottom) - 12}px`;
}
window.addEventListener("scroll", placeMenu, { passive: true });
window.addEventListener("resize", placeMenu);

function closeMenu() { if ($("more").matches(":popover-open")) $("more").hidePopover(); }
$("more").addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (!button) return;
  closeMenu();
  menuButton.focus({ preventScroll: true });  // Safari does not go back to it after a click
  useTool(button.dataset.act, menuItem, button.dataset.deg ? button : menuButton);  // a window grows out of what is still there
});

// The caption, the names and the year, with a pencil to change them.
function factsOf(item, full = false) {
  const { caption, date, people } = item.edits ?? {}, blocked = isBlocked(item);
  const story = full && item.edits?.story ? `<span class="story" translate="no">${esc(item.edits.story)}</span>` : "";  // too long for a card
  const facts = (caption ? `<span class="caption" translate="no">${esc(caption)}</span>` : "") + (people ? `<span class="people" translate="no">${esc(people.join(", "))}</span>` : "") + (date ? `<span class="taken" translate="no">${esc(date)}</span>` : "") + story;
  if (item.original === false) return facts ? `<div class="facts"><span>${facts}</span></div>` : "";
  return item.done ? `<button type="button" class="facts" data-act="caption" title="Change the caption and the year" ${blocked ? "disabled" : ""}>${ICONS.pencil}<span>${facts || '<span class="missing">Add caption and year</span>'}</span></button>` : "";
}

let cardView = "result";  // or "original": what all cards show

function showCards(view) {
  if (view === cardView) return;
  cardView = view;
  inOrder().forEach(render);
}

function render(item) {
  if (item === menuItem) closeMenu();  // what can be done has changed
  let card = grid.querySelector(`[data-stem="${CSS.escape(item.stem)}"]`);
  if (!card) {
    card = document.createElement("article");
    card.className = "card";
    card.dataset.stem = item.stem;
    grid.prepend(card);
  }
  const blocked = isBlocked(item), orphan = item.original === false;
  const showResult = orphan || cardView === "result";
  const note = blocked ? workOf(item)
             : item.done ? "" : '<div class="note"><p>Not processed yet</p><button type="button" data-act="redo">Redo</button></div>';

  const pictures = [...card.querySelectorAll(".photo img")];
  if (card.contains(document.activeElement)) lostFocus = { stem: item.stem, selector: selectorOf(document.activeElement) };
  card.innerHTML = `
    <div class="frame">
      ${item.done ? `<button type="button" class="photo" data-act="open" aria-label="View ${esc(item.name)}" ${blocked ? "disabled" : ""}></button>` : ""}
      ${note}
      <label class="choose"><input type="checkbox" data-act="choose" aria-label="Choose ${esc(item.name)}" ${item.chosen ? "checked" : ""}></label>
    </div>
    <div class="meta">
      <span class="name" translate="no" title="${esc(item.name)}">${esc(item.name)}</span>
      ${factsOf(item)}
    </div>
    <div class="actions">
      ${toolButtons(item, "card")}
    </div>
    ${editsOf(item)}`;
  localise(card);
  if (item.done) showPhoto(card.querySelector(".photo"), pictures, item, showResult ? "result" : "original");
  restoreFocus(card, item);
  $("empty").hidden = items.size > 0;
  refreshToolbar();
  if ($("viewer").open && item === viewerItem) refreshViewer();
}

function upsert(data, extra = {}) {
  const item = Object.assign(items.get(data.stem) || {}, data, extra);
  items.set(item.stem, item);
  render(item);
  return item;
}

async function api(url, options = {}) {
  const response = await fetch(url, { method: "POST", ...options });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `error (${response.status})`);
  return body;
}

// The queue: one photo after the other, because the server works on one at a time.
let jobsDone = 0, jobsFailed = 0, jobsStopped = 0;

function addJob(item, url, body = undefined) {
  showCards("result");  // where the change will be seen
  upsert(item, { state: "waiting", error: null });
  queue.push({ stem: item.stem, name: item.name, url, body, file: item.file, split: item.split });  // file: it is not on the server yet
  if (busy) showProgress();
  else drain();
}

function showProgress() {
  const total = jobsDone + 1 + queue.length, text = `Processing: ${jobsDone + 1} / ${total}`;
  setStatus(total < 2 ? "" : text);
  $("progress").hidden = total < 2;  // the card itself shows it
  $("progressText").textContent = t(text);
  $("progressBar").max = total;
  $("progressBar").value = jobsDone;
}

async function drain() {
  busy = true;
  jobsDone = jobsFailed = jobsStopped = 0;
  while (queue.length) {
    const job = queue.shift(), url = job.file ? `/api/upload?name=${encodeURIComponent(job.file.name)}${job.split ? "&split=1" : ""}` : job.url;
    const id = !job.split && /^.api.(upload|process)/.test(url) ? String(Math.random()) : "";  // the rest is done at once
    showProgress();
    const item = upsert({ stem: job.stem, name: job.name, file: job.file }, { state: "working", error: null, job: id, part: 0 });
    const timer = id && setInterval(() => followJob(item), 400);
    try {
      const { cancelled, ...data } = await api(id ? `${url}&job=${id}` : url, { body: job.file ?? job.body });
      if (job.split) {  // the prints found on it take its place
        items.delete(job.stem);
        grid.querySelector(`[data-stem="${CSS.escape(job.stem)}"]`)?.remove();
        for (const print of data.items.reverse()) reprocess(upsert(print, { state: "idle" }));  // cards are prepended
        continue;
      }
      const { chosen } = items.get(job.stem);
      if (data.stem !== job.stem) items.delete(job.stem), grid.querySelector(`[data-stem="${CSS.escape(job.stem)}"]`)?.remove();
      upsert(data, { state: "idle", job: "", cancelling: false, chosen });
      if (cancelled) {
        jobsStopped++;
        continue;
      }
    } catch (err) {
      upsert({ stem: job.stem, name: job.name }, { state: "idle", job: "", cancelling: false, error: err.message });
      jobsFailed++;
    } finally {
      clearInterval(timer);
    }
    jobsDone++;
  }
  busy = false;
  if ($("progress").contains(document.activeElement)) $("chooseAll").focus({ preventScroll: true });
  $("progress").hidden = true;
  const good = jobsDone - jobsFailed;
  if (jobsStopped === 1 && !jobsDone) setStatus("Cancelled. The photo is as it was.", false, true);
  else if (jobsStopped) setStatus(`Stopped: ${good} of ${jobsDone + jobsStopped} photos processed.`, false, true);
  else if (jobsFailed && jobsDone > 1) setStatus(`${good} of ${jobsDone} photos processed. The others tell on their card what went wrong.`, true);
  else if (jobsDone > 1) setStatus(`Done: ${jobsDone} photos processed.`, false, true);
  else setStatus("");  // the card shows it
}

async function followJob(item) {
  try {
    const { job, part } = await (await fetch("/api/progress")).json();
    if (!job || job !== item.job) return;
    item.part = part;
  } catch { return; }  // the photo itself tells when the server is gone
  const places = [grid.querySelector(`[data-stem="${CSS.escape(item.stem)}"]`), viewerItem === item && $("viewerWork")];
  for (const place of places) {  // not drawn again: that would take the focus from the button
    const bar = place && place.querySelector(".bar");
    if (!bar) continue;
    bar.setAttribute("aria-valuenow", Math.round(item.part * 100));
    bar.firstElementChild.style.width = `${item.part * 100}%`;
  }
}

function cancelJob(item) {
  const at = queue.findIndex((job) => job.stem === item.stem);
  if (at >= 0) {
    queue.splice(at, 1);
    jobsStopped++;
    upsert(item, { state: "idle" });
    showProgress();
  } else if (item.job) {
    upsert(item, { cancelling: true });
    api(`/api/cancel?job=${item.job}`).catch(() => upsert(item, { cancelling: false }));
  }
  lostFocus = { stem: item.stem, selector: ':is(.photo, [data-act="redo"])' };  // the button is gone when it is done
  viewerFocus = '[data-act="redo"]';
}

$("stop").addEventListener("click", () => {
  const left = queue.splice(0);
  jobsStopped += left.length;
  for (const { stem } of left) upsert(items.get(stem), { state: "idle" });
});

function addFiles(fileList) {
  const files = [...fileList].filter((f) => /\.(heic|heif|jpe?g|png|tiff?|bmp|webp)$/i.test(f.name));
  if (!files.length) return setStatus("These are not image files.", true);
  $("search").value = "";  // it could hide the new photos
  showTab("todo");
  for (const file of files) {
    const stem = `upload:${file.name}`;  // placeholder card; the server decides the final name
    addJob({ stem, name: file.name, done: false, version: 0, file, split: $("split").checked });
  }
}

grid.addEventListener("click", (event) => {
  const card = event.target.closest(".card");
  if (!card) return;
  const item = items.get(card.dataset.stem);
  const button = event.target.closest("[data-act]");
  if (!button) return;
  const act = button.dataset.act;
  if (act === "choose") {
    item.chosen = button.checked;
    refreshToolbar();
  } else if (act === "open") {
    openViewer(item, button);
  } else if (act === "caption") {
    openViewer(item, button);
    $("caption").focus();
  } else if (act === "more") {
    fillMenu(item, button);
  } else useTool(act, item, button);
});

async function useTool(act, item, button) {
  if (act === "cancel") {
    cancelJob(item);
  } else if (act === "redo") {
    reprocess(item);
  } else if (act === "color") {
    if (!colourReady && !item.edits?.color) return openSettings(button, "Download a colourising model first.");
    reprocess(item, item.edits?.color ? "&undo=color" : "&color=1");
  } else if (act === "undo") {
    const { key } = button.dataset;
    const lost = { corners: "the corners you set", erase: "everything you painted with the eraser" }[key];
    if (!lost || ask(`Undo this edit? It deletes ${lost}.`)) reprocess(item, `&undo=${key}`);
  } else if (act === "auto") {
    if (ask("Undo all your edits to this photo (crop, rotation, colour, eraser, faces, light)? The date and the caption stay.")) reprocess(item, "&auto=1");
  } else if (act === "crop") {
    openCropper(item, button);
  } else if (act === "erase") {
    if (!toolReady.eraser) return openSettings(button, "Download the eraser first.");
    openEraser(item, button);
  } else if (act === "scratches") {
    if (!toolReady.eraser) return openSettings(button, "Download the eraser first.");
    if (!toolReady.scratches) return openSettings(button, "Download the scratch finder first.");
    openEraser(item, button, true);
  } else if (act === "faces") {
    if (!toolReady.faces) return openSettings(button, "Download face sharpening first.");
    openFaces([item], button);
  } else if (act === "tone") {
    openTone([item], button);
  } else if (act === "delete") {
    if (await confirmDelete([item], button)) deletePhotos([item]);
  } else if (act === "ready") {
    setReady([item], !item.edits?.ready);
  } else if (act === "down") {
    openSave([item], button);
  } else if (act === "rotate") {
    showCards("result");
    try {
      upsert(item, { state: "working", error: null });
      const data = await api(`/api/rotate?stem=${encodeURIComponent(item.stem)}&deg=${button.dataset.deg}`);
      upsert(data, { state: "idle" });
    } catch (err) {
      upsert(item, { state: "idle", error: err.message });
    }
  }
}

// Deleting. The photo can be brought back with Undo for a while, and in Settings until it is deleted for good.
let deletion = "", toastTimer = 0;

function confirmDelete(list, trigger) {
  if (localStorage.getItem("askDelete") === "no" || list.every((item) => item.stem.startsWith("upload:"))) return true;  // those can be dropped here again
  const dialog = $("confirm");
  $("confirmName").textContent = t(list.length === 1 ? `Delete ${list[0].name}?` : `Delete ${list.length} photos?`);
  $("confirmNever").checked = false;
  dialog.returnValue = "";
  openDialog(dialog, trigger);
  $("confirmYes").focus();
  return new Promise((resolve) => dialog.addEventListener("close", () => {
    const yes = dialog.returnValue === "yes";
    if (yes && $("confirmNever").checked) localStorage.setItem("askDelete", "no");
    resolve(yes);
  }, { once: true }));
}

async function deletePhotos(list) {
  const saved = list.filter((item) => !item.stem.startsWith("upload:"));  // the others never reached the server
  if (saved.length) {
    try {
      for (const item of saved) upsert(item, { state: "working", error: null });
      ({ deletion } = await api("/api/delete", { body: JSON.stringify(saved.map((item) => item.stem)) }));
    } catch (err) {
      for (const item of saved) upsert(item, { state: "idle", error: err.message });
      return;
    }
  }
  for (const item of list) {
    items.delete(item.stem);
    grid.querySelector(`[data-stem="${CSS.escape(item.stem)}"]`).remove();
  }
  $("empty").hidden = items.size > 0;
  refreshToolbar();
  if ($("viewer").open && !items.has(viewerItem.stem)) {
    const next = neighbour(1) ?? neighbour(-1);
    viewerChanged = true;
    if (next) showInViewer(next);
    else $("viewer").close();
  }
  if (!saved.length) return;
  if ($("viewer").open) $("viewer").append($("toast"));  // what is outside of an open window can't be pressed
  $("toastText").textContent = t(saved.length === 1 ? `${saved[0].name} was deleted.` : `${saved.length} photos were deleted.`);
  $("toast").hidden = false;
  $("toastUndo").focus({ preventScroll: true });
  hideToastLater();
}

function hideToastLater() {
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    if ($("toast").matches(":hover, :has(:focus-visible)")) hideToastLater();  // someone is about to press it
    else $("toast").hidden = true;
  }, 12000);
}

$("toastUndo").addEventListener("click", async () => {
  $("toast").hidden = true;
  try {
    const known = new Set(items.keys()), { items: list, complete } = await api(`/api/restore?deletion=${encodeURIComponent(deletion)}`);
    showItems(list);
    const back = list.find((it) => !known.has(it.stem));
    if (back && $("viewer").open) {
      showInViewer(items.get(back.stem));
      $("viewerNext").focus();
    } else if (back) grid.querySelector(`[data-stem="${CSS.escape(back.stem)}"] [data-act="delete"]`)?.focus();
    if (!complete) setStatus("Some photos stayed among the deleted ones, because others have the same names now.", true);
  } catch (err) { setStatus(err.message, true); }
});

// The photos as the server has them now; those that are waiting or being processed stay as they are.
function showItems(list) {
  const stems = new Set(list.map((it) => it.stem)), settled = (it) => !it || (it.state === "idle" && !it.stem.startsWith("upload:"));
  for (const it of [...items.values()]) {
    if (stems.has(it.stem) || !settled(it)) continue;
    items.delete(it.stem);
    grid.querySelector(`[data-stem="${CSS.escape(it.stem)}"]`).remove();
  }
  if ($("viewer").open && !items.has(viewerItem.stem)) $("viewer").close();  // deleted in Settings, opened from a tool
  for (const it of list) {
    if (settled(items.get(it.stem))) upsert({ original: true, ...it }, { state: "idle" });
    grid.append(grid.querySelector(`[data-stem="${CSS.escape(it.stem)}"]`));
  }
  $("empty").hidden = items.size > 0;
  refreshToolbar();
}

window.addEventListener("beforeunload", (e) => {  // photos that were not copied yet would be lost
  if (busy || [...items.values()].some((item) => item.file && !item.error)) e.preventDefault();
});

function reprocess(item, edit = "", body = undefined) {
  addJob(item, `/api/process?stem=${encodeURIComponent(item.stem)}${edit}`, body);
}

// Many photos at once: finding them, and doing the same to all that are chosen.
const inOrder = () => [...grid.children].map((card) => items.get(card.dataset.stem));  // as they are on the page
const titleOf = (list) => list.length === 1 ? list[0].name : t(`${list.length} photos`);
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();  // "agi" finds "Ági"

const free = (item) => item.state === "idle", editable = (item) => free(item) && item.original !== false && !item.file;
const finished = (item) => editable(item) && item.done;
const BATCH = {  // what can be done, and to which photos
  step: (item) => item.done,
  crop: editable, faces: finished, colour: finished, tone: finished, date: finished, ready: finished,
  redo: (item) => free(item) && item.original !== false,
  undo: (item) => editable(item) && describe(item).own.length > 0,
  down: (item) => item.done && item.state !== "working",
  bin: free,
};
const batchButtons = [...$("batch").querySelectorAll("[data-act]")];
batchButtons.forEach((button) => button.insertAdjacentHTML("afterbegin", ICONS[button.dataset.act]));

// Photos that need nothing more are on a tab of their own, so that Choose all takes only the new ones.
let tab = "todo";  // or "ready"
const onTab = (item) => !!item.edits?.ready === (tab === "ready");

function showTab(name) {
  if (name === tab) return;
  tab = name;
  choose(false);  // an edit should not reach photos on the other tab
}

async function setReady(list, on) {
  const mark = (to) => { for (const { stem } of list) if (items.has(stem)) upsert({ stem, edits: { ...items.get(stem).edits, ready: to }, chosen: false }); };
  mark(on);  // at once: the server answers only when it is ready with the photo it works on
  setStatus(on ? "Moved to the Done tab." : "Moved back to the To do tab.", false, true);
  setTimeout(() => { if (document.activeElement === document.body || !document.activeElement.checkVisibility()) $("tabs").querySelector(`[data-tab="${tab}"]`).focus({ preventScroll: true }); });  // the button went with its card
  try {
    await api(`/api/ready?on=${on ? 1 : 0}`, { body: JSON.stringify(list.map((item) => item.stem)) });
  } catch (err) {
    mark(!on);
    setStatus(err.message, true);
  }
}

let toolbarStale = false;

function refreshToolbar() {
  if (toolbarStale) return;
  toolbarStale = true;
  queueMicrotask(() => {  // once, however many cards were drawn
    toolbarStale = false;
    const all = inOrder(), words = plain($("search").value).split(/\s+/).filter(Boolean);
    let shown = 0, unseen = 0;
    const counts = { todo: 0, ready: 0 };  // of what the search finds
    all.forEach((item, i) => {
      const text = plain(`${item.name} ${item.edits?.caption ?? ""} ${item.edits?.date ?? ""} ${factText(item, "people")} ${factText(item, "story")}`);
      const fits = words.every((word) => text.includes(word)), hidden = !fits || !onTab(item);
      if (fits) counts[item.edits?.ready ? "ready" : "todo"]++;
      grid.children[i].hidden = hidden;
      grid.children[i].classList.toggle("chosen", !!item.chosen);
      if (!hidden) shown++;
      else if (item.chosen) unseen++;
    });
    $("toolbar").hidden = !all.length;
    $("zipBtn").disabled = !all.some((item) => item.done);
    const found = words.length ? t(`${shown} of ${all.filter(onTab).length} photos`) : "";
    if ($("found").textContent !== found) $("found").textContent = found;
    for (const button of $("tabs").children) {
      button.setAttribute("aria-pressed", button.dataset.tab === tab);
      button.querySelector("span").textContent = counts[button.dataset.tab];
    }
    for (const button of $("viewAll").children) button.setAttribute("aria-pressed", button.dataset.view === cardView);
    $("chooseAll").disabled = !shown || all.every((item, i) => item.chosen || grid.children[i].hidden);

    const chosen = all.filter((item) => item.chosen), gone = chosen.filter((item) => item.original === false).length;
    $("batch").hidden = !chosen.length;
    document.body.classList.toggle("choosing", chosen.length > 0);
    if (!chosen.length) return;
    const count = t(`${chosen.length} ${chosen.length === 1 ? "photo" : "photos"} chosen`);
    if ($("batchCount").textContent !== count) $("batchCount").textContent = count;
    $("batchNote").textContent = [unseen && t(`${unseen} not shown`), gone && t(`${gone} can't be edited`)].filter(Boolean).join(" · ");
    for (const button of batchButtons) {
      button.disabled = !chosen.some(BATCH[button.dataset.act]);
      if (button.dataset.act === "ready") button.lastChild.data = t(tab === "ready" ? "Not done" : "Done");
    }
  });
}

$("search").addEventListener("input", refreshToolbar);
$("tabs").addEventListener("click", (e) => {
  const button = e.target.closest("button");
  if (button) showTab(button.dataset.tab);
});
$("viewAll").addEventListener("click", (e) => {
  const { view } = e.target.dataset;
  if (view) showCards(view);
});

function choose(on) {
  for (const card of grid.children) {
    if (on && card.hidden) continue;
    items.get(card.dataset.stem).chosen = card.querySelector(".choose input").checked = on;
  }
  refreshToolbar();
}
$("chooseAll").addEventListener("click", () => choose(true));
$("chooseNone").addEventListener("click", () => {
  choose(false);
  queueMicrotask(() => $("chooseAll").focus({ preventScroll: true }));  // this button is gone by then
});

$("batch").addEventListener("click", async (e) => {
  const button = e.target.closest("[data-act]");
  if (!button) return;
  const { act } = button.dataset, list = inOrder().filter((item) => item.chosen && BATCH[act](item));
  if (act === "step") {
    openViewer(list[0], button, list);
  } else if (act === "crop") {
    if (list.some((item) => item.edits?.corners) && !ask("Look for the frame again? It deletes the corners you set by hand on these photos.")) return;
    for (const item of list) reprocess(item, "&undo=corners");
  } else if (act === "faces") {
    if (!toolReady.faces) return openSettings(button, "Download face sharpening first.");
    openFaces(list, button);
  } else if (act === "colour") {
    const grey = list.filter((item) => !item.edits?.color);
    if (grey.length && !colourReady) return openSettings(button, "Download a colourising model first.");
    if (!grey.length && !ask("All of these photos are colourised already. Remove the added colour?")) return;
    for (const item of grey.length ? grey : list) reprocess(item, grey.length ? "&color=1" : "&undo=color");
  } else if (act === "tone") {
    openTone(list, button);
  } else if (act === "date") {
    openDate(list, button);
  } else if (act === "ready") {
    setReady(list, tab !== "ready");
  } else if (act === "redo") {
    for (const item of list) reprocess(item);
  } else if (act === "undo") {
    if (!ask("Undo all your edits to these photos (crop, rotation, colour, eraser, faces, light)? The dates and the captions stay.")) return;
    for (const item of list) reprocess(item, "&auto=1");
  } else if (act === "down") {
    openSave(list, button);
  } else if (act === "bin") {
    if (await confirmDelete(list, button)) deletePhotos(list);
  }
});

// Downloading. The choices are remembered in the browser.
const saveForm = $("saveForm"), saveFields = saveForm.elements;
let saveStems = "", saveOne = false, estimate = 0;

function openSave(list, trigger) {
  saveOne = list.length === 1;
  // shortcut: an address holds about 1000 names; all finished photos need none, but beyond that send them in a form
  saveStems = list.length === inOrder().filter((item) => item.done).length && !saveOne ? "" : list.map((item) => item.stem).join("/");
  $("saveName").textContent = titleOf(list);
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("download")) ?? {}; } catch { /* damaged: start with the usual ones */ }
  for (const [name, value] of Object.entries({ format: "jpg", size: "0", quality: "95", names: "original", ...saved })) if (saveFields[name]) saveFields[name].value = value;
  showSave();
  openDialog($("save"), trigger);
  $("saveStart").focus();
}

function saveQuery() {
  const { format, size, custom, quality, names } = saveFields;
  return new URLSearchParams({ format: format.value, size: size.value === "custom" ? custom.value : size.value, quality: quality.value, names: names.value,
    ...(saveStems && { stems: saveStems }) });
}

function showQuality() { $("saveQuality").querySelector("output").textContent = `${saveFields.quality.value}%`; }

async function showSave() {
  const custom = saveFields.size.value === "custom", asked = ++estimate, facts = $("saveFacts");
  $("customSize").hidden = saveFields.custom.disabled = !custom;
  $("saveQuality").hidden = saveFields.format.value === "png";
  showQuality();
  facts.classList.remove("err");
  if (!saveForm.checkValidity()) return void (facts.textContent = "");
  facts.textContent = t("Calculating the size…");
  try {
    const response = await fetch(`/api/estimate?${saveQuery()}`), body = await response.json();
    if (!response.ok) throw new Error(body.error);
    if (asked !== estimate) return;  // something else was chosen meanwhile
    const size = (body.size / 1e6).toLocaleString(language, { maximumFractionDigits: body.size < 1e7 ? 1 : 0 });
    facts.textContent = [body.name, t(`about ${size} MB`)].join(" · ");
    if (!saveOne) facts.textContent = t(`About ${size} MB in a ZIP, with names like ${body.name}. The photos are prepared while they download, so many of them can take minutes.`);
  } catch (err) {
    if (asked !== estimate) return;
    facts.classList.add("err");
    facts.textContent = t(err.message);
  }
}
saveForm.addEventListener("change", showSave);
saveFields.quality.addEventListener("input", showQuality);
$("saveCancel").addEventListener("click", () => $("save").close());
$("zipBtn").addEventListener("click", (e) => openSave(inOrder().filter((item) => item.done), e.currentTarget));
saveForm.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!$("save").open) return;
  localStorage.setItem("download", JSON.stringify(Object.fromEntries(new FormData(saveForm))));
  const link = document.createElement("a");
  link.href = `${saveOne ? "/download" : "/download-all"}?${saveQuery()}`;
  link.download = "";
  link.click();
  $("save").close();
});

// Opens a dialog so that it grows out of the control that was used.
function openDialog(dialog, trigger) {
  const from = trigger.getBoundingClientRect();
  dialog.showModal();
  dialog.style.transformOrigin = `${from.x + from.width / 2 - dialog.offsetLeft}px ${from.y + from.height / 2 - dialog.offsetTop}px`;
}

// A spinner until the picture arrives: an <img> keeps showing the previous photo meanwhile.
function showImage(img, url) {
  const box = img.closest("figure, .crop-area");
  img.removeAttribute("src");
  box.classList.toggle("loading", !!url);
  img.onload = img.onerror = () => box.classList.remove("loading");
  if (url) img.src = url;
}

// The album: all finished photos, by date, 1 to 4 on a page. Page 0 is the empty place left of the cover.
const onePage = matchMedia("(max-width: 760px)"), PAGE = { width: 750, height: 1000, margin: 60, heading: 75, gap: 28, caption: 88 };
let album = [], albumAt = 1, pageElements = new Map(), leafTurn = null;

// Boxes [x, y, width, height] for photos of these width/height ratios, in rows; of all ways to split them
// into rows, the one that shows them largest. captioned: which photos need room for a text below them.
function placePhotos(ratios, width, height, gap, captioned = []) {
  let best = { area: 0 };
  for (let split = 0; split < 2 ** (ratios.length - 1); split++) {  // bit i: a new row starts after photo i
    const rows = [[]];
    const texts = [0];  // the room below each row
    ratios.forEach((ratio, i) => {
      rows.at(-1).push(ratio);
      if (captioned[i]) texts[texts.length - 1] = PAGE.caption;
      if (split >> i & 1) rows.push([]), texts.push(0);
    });
    const room = height - gap * (rows.length - 1) - texts.reduce((a, b) => a + b);
    const sums = rows.map((row) => row.reduce((a, b) => a + b));
    let heights = rows.map((row, r) => (width - gap * (row.length - 1)) / sums[r]);
    const shrink = Math.min(1, room / heights.reduce((a, b) => a + b));
    heights = heights.map((h) => h * shrink);
    const area = heights.reduce((a, h, r) => a + h * h * sums[r], 0);
    if (area > best.area) best = { area, rows, sums, heights, texts, room };
  }
  const { rows, sums, heights, texts, room } = best, boxes = [];
  let y = (room - heights.reduce((a, b) => a + b)) / 2;
  rows.forEach((row, r) => {
    let x = (width - gap * (row.length - 1) - heights[r] * sums[r]) / 2;
    for (const ratio of row) {
      boxes.push([x, y, heights[r] * ratio, heights[r]]);
      x += heights[r] * ratio + gap;
    }
    y += heights[r] + texts[r] + gap;
  });
  return boxes;
}

function albumPages() {
  const photos = inOrder().filter((item) => item.done);
  if (!photos.length) return [null, { cover: true, heading: t("Photo album"), note: t("Your finished photos will appear here, on pages you can turn: year by year if you give them a date, with your captions below them. Close the album and drop some photos on the page to start.") }];
  const dated = photos.filter((item) => item.edits?.date).sort((a, b) => a.edits.date < b.edits.date ? -1 : a.edits.date > b.edits.date ? 1 : 0);
  const chapters = Object.entries(Object.groupBy(dated, (item) => item.edits.date.slice(0, 4)));  // years come out in order
  const undated = photos.filter((item) => !item.edits?.date);
  if (undated.length) chapters.push([dated.length ? t("Undated") : "", undated]);
  const years = dated.length ? [...new Set([dated[0], dated.at(-1)].map((item) => item.edits.date.slice(0, 4)))].join(" – ") : "";
  const pages = [null, { cover: true, heading: localStorage.getItem("albumTitle") || t("Photo album"), years }];
  for (const [heading, all] of chapters) {
    for (let start = 0, n = 0; start < all.length; n++) {
      const count = [2, 3, 1, 4][n % 4];  // some variety
      pages.push({ heading: n ? "" : heading, photos: all.slice(start, start + count) });
      start += count;
    }
  }
  if (pages.length % 2) pages.push({ photos: [] });
  return pages;
}

function pageElement(index) {
  if (pageElements.has(index)) return pageElements.get(index);
  const element = document.createElement("div"), page = album[index];
  pageElements.set(index, element);
  if (!page) return element;
  element.className = page.cover ? `page cover${page.heading.length > 20 ? " long" : ""}` : "page";
  if (page.heading) element.innerHTML = `<h3>${esc(page.heading)}${page.years ? `<small>${page.years}</small>` : ""}</h3>${page.note ? `<p>${esc(page.note)}</p>` : ""}`;
  if (!page.photos?.length) return element;
  const { width, height, margin, heading, gap } = PAGE, top = margin + (page.heading ? heading : 0);
  const boxes = placePhotos(page.photos.map(({ size: [w, h] }) => w / h), width - 2 * margin, height - top - margin, gap,
    page.photos.map((item) => item.edits?.caption));
  page.photos.forEach((item, i) => {
    const [x, y, w, h] = boxes[i], mount = document.createElement("button");
    mount.type = "button";
    mount.className = "mount";
    mount.setAttribute("aria-label", t(`View ${item.name}`));
    mount.style.cssText = `left:${(x + margin) / width * 100}%;top:${(y + top) / height * 100}%;width:${w / width * 100}%;height:${h / height * 100}%;--tilt:${[-.7, .5, .8, -.4][(index + i) % 4]}deg`;
    mount.innerHTML = `<img src="${imgUrl("result", item)}" alt="" draggable="false">`;
    mount.addEventListener("click", () => { if (!swiped) openViewer(item, mount, album.flatMap((page) => page?.photos ?? []), true); });
    element.append(mount);
    if (!item.edits?.caption) return;
    const caption = document.createElement("div");
    caption.className = "caption";
    caption.textContent = item.edits.caption;
    caption.style.cssText = `left:${(x + margin) / width * 100}%;top:${(y + top + h + 20) / height * 100}%;width:${w / width * 100}%`;
    element.append(caption);
  });
  return element;
}

function showAlbum() {
  const single = onePage.matches, left = albumAt - albumAt % 2;
  $("leaf").hidden = true;
  $("book").classList.toggle("closed", !single && left === 0);
  if (!single) $("bookLeft").replaceChildren(pageElement(left));
  $("bookRight").replaceChildren(pageElement(single ? albumAt : left + 1));
  $("albumCount").textContent = single ? `${albumAt} / ${album.length - 1}` : `${left / 2 + 1} / ${album.length / 2}`;
  $("albumPrev").disabled = single ? albumAt <= 1 : left === 0;
  $("albumNext").disabled = single ? albumAt >= album.length - 1 : left + 2 >= album.length;
  for (const index of pageElements.keys()) if (Math.abs(index - albumAt) > 6) pageElements.delete(index);
  for (let i = left - 2; i < left + 4; i++) if (album[i]) pageElement(i);  // the pictures of the next pages load meanwhile
}

function turnPage(step) {
  if ((step < 0 ? $("albumPrev") : $("albumNext")).disabled) return;
  leafTurn?.cancel();  // turning again before the last one has landed
  const from = albumAt - albumAt % 2;
  albumAt = onePage.matches ? albumAt + step : Math.max(1, from + 2 * step);
  showAlbum();
  if (onePage.matches || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  // the turning leaf has the right page of the earlier spread in front and the left one of the later spread behind
  const first = Math.min(from, from + 2 * step), [front, back] = $("leaf").children;
  $("bookLeft").replaceChildren(pageElement(first));
  $("bookRight").replaceChildren(pageElement(first + 3));
  front.replaceChildren(pageElement(first + 1));
  back.replaceChildren(pageElement(first + 2));
  $("leaf").hidden = false;
  const turn = [{ transform: "rotateY(0)" }, { transform: "rotateY(-180deg)" }];
  leafTurn = $("leaf").animate(step > 0 ? turn : turn.reverse(), { duration: 700, easing: "cubic-bezier(.45, .05, .3, 1)" });
  leafTurn.onfinish = showAlbum;
}

function refreshAlbum() {
  if (!$("album").open) return;
  album = albumPages();
  albumAt = Math.min(albumAt, album.length - 1);  // a new date can make it shorter
  pageElements = new Map();
  showAlbum();
}

function showCoverColour() { $("album").dataset.colour = $("coverColour").value; }

$("albumBtn").addEventListener("click", (e) => {
  $("coverColour").value = localStorage.getItem("albumColour");
  if (!$("coverColour").value) $("coverColour").value = "green";  // not chosen yet
  showCoverColour();
  album = albumPages();
  $("coverBtn").hidden = !album[2];
  albumAt = 1;
  pageElements = new Map();
  leafTurn?.cancel();
  showAlbum();
  openDialog($("album"), e.currentTarget);
});
$("coverBtn").addEventListener("click", (e) => {
  leafTurn?.cancel();
  albumAt = 1;
  showAlbum();
  $("coverTitle").value = localStorage.getItem("albumTitle") ?? "";
  openDialog($("coverEdit"), e.currentTarget);
});
$("coverTitle").addEventListener("input", (e) => {
  localStorage.setItem("albumTitle", e.target.value.trim());
  refreshAlbum();
});
$("coverColour").addEventListener("change", (e) => {
  localStorage.setItem("albumColour", e.target.value);
  showCoverColour();
});
$("coverClose").addEventListener("click", () => $("coverEdit").close());
$("albumClose").addEventListener("click", () => $("album").close());
$("albumPrev").addEventListener("click", () => turnPage(-1));
$("albumNext").addEventListener("click", () => turnPage(1));
onePage.addEventListener("change", () => { if ($("album").open) { leafTurn?.cancel(); showAlbum(); } });
document.addEventListener("keydown", (e) => {
  if (!$("album").open || $("viewer").open || $("coverEdit").open) return;
  if (e.key === "ArrowLeft") turnPage(-1);
  if (e.key === "ArrowRight") turnPage(1);
});
let swipeFrom = null, swipeTurn, swiped = false;
$("book").addEventListener("pointerdown", (e) => { swipeFrom = e.clientX; swipeTurn = turnPage; swiped = false; });
$("viewerRes").addEventListener("pointerdown", (e) => { if (viewerPlain) swipeFrom = e.clientX, swipeTurn = stepViewer; });
document.addEventListener("pointerup", (e) => {
  if (swipeFrom === null) return;
  const moved = e.clientX - swipeFrom;
  swipeFrom = null;
  swiped = Math.abs(moved) > 40;  // then the click that follows must not open the photo
  if (swiped) swipeTurn(moved < 0 ? 1 : -1);
});
document.addEventListener("pointercancel", () => { swipeFrom = null; });

// The large view. It goes through some photos one by one, with the same tools as on the cards.
// Plain, from the album: only the finished photo and its caption.
let viewerPlain = false, viewerTool = "", toolOnly = false, viewerItem = null, viewerStems = [], viewerVersion = null, viewerChanged = false, viewerFocus = "";

function showViewer() {
  const item = viewerItem, slide = item.done && item.original !== false && !viewerPlain;
  $("viewer").classList.remove("toning");  // the new picture has it already
  $("compare").hidden = !slide;
  $("viewerAlone").hidden = slide;
  if (slide) {
    showImage($("compareRes"), imgUrl("result", item));
    const before = $("compareOrig"), arrived = (ok) => {
      before.hidden = $("compareAt").hidden = !ok;
      $("compareNote").textContent = t(ok ? "Original" : "The original can't be shown");
      moveLine($("compareAt"));
    };
    arrived(false);
    $("compareNote").textContent = t("Loading the original…");  // takes seconds the first time: it is cut out of the photo
    before.onload = () => arrived(true);
    before.onerror = () => arrived(false);
    before.src = imgUrl("before", item);
  } else showImage($("viewerRes"), imgUrl(item.done ? "result" : "original", item));
}

function moveLine(line) {
  const stage = line.parentElement, [left, right] = stage.querySelectorAll("span"), at = stage.clientWidth * line.value / 100;
  stage.style.setProperty("--at", `calc(2px + (100% - 4px) * ${line.value / 100})`);  // its middle
  left.classList.toggle("gone", !line.hidden && left.offsetLeft + left.offsetWidth > at);  // a label goes with its picture
  right.classList.toggle("gone", !line.hidden && right.offsetLeft < at);
}

// The caption, the names and the date are saved when their field is left, on Enter, and when the photo is closed.
let factsSent = {}, savingFacts = Promise.resolve();

const factText = (item, key) => [item.edits?.[key] ?? ""].flat().join(", ");  // the names are a list

function saveFacts() {
  const item = viewerItem;
  if (!item?.done || !items.has(item.stem)) return;  // deleted
  for (const [key, field] of [["caption", $("caption")], ["people", $("people")], ["story", $("story")], ["date", $("takenText")]]) {
    const text = field.value.trim();
    if (text === factsSent[key]) continue;
    factsSent[key] = text;
    (item.typed ??= {})[key] = text;  // shown when stepping back before it is saved, or when that failed
    savingFacts = savingFacts.then(() => saveFact(item, key, field, text));  // one by one: each answer holds all
  }
}

async function saveFact(item, key, field, text) {
  const note = $("captionNote");
  if (viewerItem === item) {  // not on the photo that was opened meanwhile
    note.classList.remove("err");
    note.textContent = t("Saving…");
  }
  try {
    if (key === "date") await saveDate(item, text);
    else if (key === "people") upsert(await api(`/api/people?stem=${encodeURIComponent(item.stem)}&names=${encodeURIComponent(text)}`), { error: null });
    else upsert(await api(`/api/${key}?stem=${encodeURIComponent(item.stem)}&text=${encodeURIComponent(text)}`), { error: null });
    if (item.typed[key] === text) delete item.typed[key];
    if (viewerItem === item) {
      note.textContent = t("Saved");
      if (field.value.trim() === text) field.value = factsSent[key] = factText(item, key);  // as the server understood it
    }
    refreshAlbum();
  } catch (err) {
    if (!items.has(item.stem)) return;  // deleted meanwhile
    if (viewerItem !== item || !$("viewer").open) return upsert(item, { error: `Not saved: ${err.message}.` });
    factsSent[key] = null;  // so that it can be tried again
    editFacts(true);
    note.classList.add("err");
    note.textContent = t(`Not saved: ${err.message}.`);
  }
}
// Who is where: numbers on the photo, from left to right, and the faces that were found but have no name yet.
// A name that ends in ? is a guess.
let whoItem = null, whoFaces = [], whoAt = null;
const sure = (name) => name.replace(/[\s?]+$/, "");
const whoPlaces = () => whoItem.edits.places ?? [];
const sameFace = (a, b) => Math.hypot(a.x - b.x, (a.y - b.y) * whoItem.size[1] / whoItem.size[0]) < Math.max(a.r, b.r);

function drawWho() {
  const inside = whoPlaces().filter(({ x, y }) => x >= 0 && x <= 1 && y >= 0 && y <= 1).sort((a, b) => a.x - b.x);
  const open = whoFaces.filter((face) => !whoPlaces().some((place) => sameFace(place, face)));
  if (whoAt && ![...inside, ...open].includes(whoAt)) open.push(whoAt);
  const mark = (place, text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", () => askWho(place));
    return button;
  };
  $("whoMarks").replaceChildren(...[...inside, ...open].map((place, i) => {
    const button = mark(place, place.name ? i + 1 : "?");
    button.setAttribute("aria-label", place.name ?? t("Who is it?"));
    button.title = place.name ?? t("Who is it?");
    button.setAttribute("aria-pressed", place === whoAt);
    button.classList.toggle("open", !place.name);
    button.style.left = `${place.x * 100}%`;
    button.style.top = `min(${(place.y + place.r * whoItem.size[0] / whoItem.size[1]) * 100}%, 100% - 30px)`;  // below the face, which has to be seen
    return button;
  }));
  $("whoList").replaceChildren(...inside.map((place) => {
    const row = document.createElement("li");
    row.translate = false;
    row.append(mark(place, place.name));
    return row;
  }));
}

function askWho(place) {
  whoAt = place;
  $("whoForm").hidden = !place;
  $("whoNote").textContent = "";
  drawWho();
  if (!place) return;
  $("whoName").value = sure(place.name ?? "");
  $("whoUnsure").checked = place.name?.endsWith("?") ?? false;
  $("whoRemove").hidden = !place.name;
  const names = new Set([...items.values()].flatMap((item) => item.edits?.people ?? []).map(sure));
  $("whoKnown").replaceChildren(...[...names].sort((a, b) => a.localeCompare(b)).map((name) => new Option("", name)));
  const img = $("whoImg"), side = place.r * 2.8 * img.naturalWidth, face = $("whoFace").getContext("2d");
  face.clearRect(0, 0, 120, 120);
  face.drawImage(img, place.x * img.naturalWidth - side / 2, place.y * img.naturalHeight - side / 2, side, side, 0, 0, 120, 120);
  $("whoName").focus();
}

async function saveWho(name) {  // "" takes the mark off; the name stays among the people
  const item = whoItem, old = whoAt.name;
  const other = (text) => sure(text) !== sure(name || " ");  // everybody is in the photo once
  let people = item.edits.people ?? [];
  if (name) {
    const at = people.findIndex((known) => known === old || !other(known));
    people = at < 0 ? [...people, name] : people.map((known, i) => i === at ? name : known).filter((known, i) => i === at || other(known));
  }
  const places = whoPlaces().filter((place) => place !== whoAt && (!name || other(place.name)));
  if (name) places.push({ name, x: whoAt.x, y: whoAt.y, r: whoAt.r });
  try {
    upsert(await api(`/api/places?${new URLSearchParams({ stem: item.stem, names: people.join(","), places: JSON.stringify(places) })}`), { error: null });
    if (viewerItem === item) $("people").value = factsSent.people = factText(item, "people");
    refreshAlbum();
    askWho(null);
    $("whoClose").focus();
  } catch (err) { $("whoNote").textContent = t(`Not saved: ${err.message}.`); }
}

$("whoBtn").addEventListener("click", async () => {
  const item = viewerItem;
  saveFacts();
  await savingFacts;  // names that were just typed
  if (viewerItem !== item || !item.done || item.typed?.people !== undefined) return;
  whoItem = item;
  whoFaces = [];
  $("whoImg").src = imgUrl("result", item);
  askWho(null);
  openDialog($("who"), $("whoBtn"));
  const { faces } = await api(`/api/faces?stem=${encodeURIComponent(item.stem)}`, { method: "GET" }).catch(() => ({ faces: [] }));
  if (whoItem !== item) return;
  whoFaces = faces;
  drawWho();
});
$("whoImg").addEventListener("click", (e) => {
  const box = e.target.getBoundingClientRect();
  const here = { x: (e.clientX - box.x) / box.width, y: (e.clientY - box.y) / box.height, r: 0 };
  askWho([...whoPlaces(), ...whoFaces].find((face) => sameFace(face, here)) ?? { ...here, r: .04 });
});
$("whoForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const name = sure($("whoName").value.replace(/,/g, " ").replace(/\s+/g, " ").trim());
  if (name) saveWho(name + ($("whoUnsure").checked ? "?" : ""));
});
$("whoRemove").addEventListener("click", () => saveWho(""));
$("whoCancel").addEventListener("click", () => askWho(null));
$("whoClose").addEventListener("click", () => $("who").close());

$("captionForm").addEventListener("change", saveFacts);
$("captionForm").addEventListener("submit", (e) => {
  e.preventDefault();
  saveFacts();
  if (viewerPlain) editFacts(false), $("viewerFacts").firstElementChild?.focus();
});
function editFacts(on) {
  $("captionForm").hidden = !on;
  $("viewerFacts").hidden = on;
}
$("viewerFacts").addEventListener("click", (e) => {
  if (!e.target.closest("button")) return;
  editFacts(true);
  $("caption").focus();
});
$("viewer").addEventListener("close", () => {
  if (viewerTool) cancelTool(viewerTool);
  saveFacts();
  $("dock").prepend($("toast"));
  if (viewerChanged) refreshAlbum();
});

// list: what to go through; otherwise the chosen photos if this is one of them, or all that are shown
function openViewer(item, trigger, list, plain = false) {
  tidyTool();
  viewerPlain = plain;
  $("viewer").classList.toggle("plain", plain);
  $("viewerTools").hidden = plain;
  const shown = [...grid.children].filter((card) => !card.hidden).map((card) => items.get(card.dataset.stem));
  list ??= item.chosen ? inOrder().filter((it) => it.chosen) : shown;
  viewerStems = list.filter((it) => it.done || it === item).map((it) => it.stem);
  viewerChanged = false;
  showInViewer(item);
  openDialog($("viewer"), trigger);
}

function neighbour(step) {  // photos deleted meanwhile are left out, but come back with Undo
  for (let i = viewerStems.indexOf(viewerItem.stem) + step; viewerStems[i]; i += step) if (items.has(viewerStems[i])) return items.get(viewerStems[i]);
}

function showInViewer(item) {
  if ($("viewer").open && items.has(viewerItem.stem)) saveFacts();  // of the photo before
  viewerItem = item;
  editFacts(item.done && item.original !== false && !viewerPlain);
  factsSent = { caption: factText(item, "caption"), people: factText(item, "people"), story: factText(item, "story"), date: factText(item, "date") };
  $("caption").value = item.typed?.caption ?? factsSent.caption;
  $("people").value = item.typed?.people ?? factsSent.people;
  $("story").value = item.typed?.story ?? factsSent.story;
  $("takenText").value = item.typed?.date ?? factsSent.date;
  $("captionNote").textContent = "";
  $("viewerName").textContent = item.name;
  const there = viewerStems.filter((stem) => items.has(stem));
  $("viewerSteps").hidden = there.length < 2;
  $("viewerCount").textContent = `${there.indexOf(item.stem) + 1} / ${there.length}`;
  const next = neighbour(1), focused = document.activeElement;
  $("viewerPrev").disabled = !neighbour(-1);
  $("viewerNext").disabled = !next;
  if (focused === $("viewerNext") && !next) $("viewerPrev").focus();
  if (focused === $("viewerPrev") && $("viewerPrev").disabled) $("viewerNext").focus();
  $("compareAt").value = 50;
  moveLine($("compareAt"));
  viewerVersion = item.version;
  showViewer();
  refreshViewer();
  if (next && viewerPlain) new Image().src = imgUrl("result", next);
  else if (next && next.original !== false) new Image().src = imgUrl("before", next);  // the server needs seconds for it the first time
}

function refreshViewer() {
  const facts = $("viewerFacts"), shown = viewerPlain ? factsOf(viewerItem, true) : "";
  if (facts.shownHtml !== shown) {
    const focused = facts.contains(document.activeElement);
    facts.innerHTML = facts.shownHtml = shown;
    localise(facts);
    if (focused) facts.firstElementChild?.focus();
  }
  const box = $("viewerTools"), html = `<strong>Tools</strong><div class="actions">${toolButtons(viewerItem)}</div>${editsOf(viewerItem)}`;
  if (box.shownHtml !== html) {
    if (box.contains(document.activeElement)) viewerFocus = selectorOf(document.activeElement);
    box.innerHTML = box.shownHtml = html;
    localise(box);
  }
  const work = $("viewerWork"), working = workOf(viewerItem);
  if (work.shownHtml !== working) {
    work.innerHTML = work.shownHtml = working;
    localise(work);
  }
  if (viewerFocus && document.activeElement === document.body) {  // it was disabled while the photo was processed
    const target = box.querySelector(`${viewerFocus}:not(:disabled)`);
    if (target) target.focus(), viewerFocus = "";
  } else if (document.activeElement !== document.body) viewerFocus = "";
  $("viewer").classList.toggle("working", viewerItem.state === "working");
  if (!viewerTool && free(viewerItem)) $("viewer").classList.remove("toning");  // the preview stays until the photo is processed
  if (viewerItem.version === viewerVersion) return;
  viewerVersion = viewerItem.version;
  viewerChanged = true;
  showViewer();
}

function stepViewer(step) {
  if (viewerTool) return;
  const item = neighbour(step);
  if (item) showInViewer(item);
}
$("viewerPrev").addEventListener("click", () => stepViewer(-1));
$("viewerNext").addEventListener("click", () => stepViewer(1));
document.addEventListener("keydown", (e) => {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!step || e.target.matches("input, select, textarea") || !$("viewer").open || document.querySelector("dialog[open]:not(#viewer, #album)")) return;
  stepViewer(step);
});
$("viewerTools").addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (button) useTool(button.dataset.act, viewerItem, button);
});
$("viewerWork").addEventListener("click", (e) => { if (e.target.closest("button")) cancelJob(viewerItem); });
$("compareAt").addEventListener("input", (e) => moveLine(e.target));
$("viewerClose").addEventListener("click", () => { if (!viewerTool || leaveTool()) $("viewer").close(); });
$("viewer").addEventListener("click", (e) => { if (e.target === $("viewer") && !viewerTool) $("viewer").close(); });

// Manual crop: four draggable corners (tl, tr, br, bl) as 0..1 fractions of the original.
const cropStage = $("cropStage"), cropHandles = [...cropStage.querySelectorAll("button")];
let cropItem = null, corners = null, cropStart = "";  // cropStart: where the photo is cut now

function drawCorners() {
  cropStage.querySelector("polygon").setAttribute("points", corners.join(" "));
  cropStage.querySelector("path").setAttribute("d", `M0 0H1V1H0ZM${corners.join("L")}Z`);
  cropHandles.forEach((handle, i) => {
    handle.style.left = `${corners[i][0] * 100}%`;
    handle.style.top = `${corners[i][1] * 100}%`;
  });
}

function setCorners(value) {
  corners = value;
  cropStage.style.visibility = corners ? "visible" : "hidden";
  $("cropSave").disabled = !corners;
  if (corners) drawCorners();
}

function cropMessage(text, isError = false) {
  $("cropHelp").textContent = t(text);
  $("cropHelp").classList.toggle("err", isError);
}

const CROP_HELP = "Drag the four circles onto the corners of the print. Fine-tune the selected corner with the arrow keys (hold Shift for bigger steps).";

async function loadAutoCorners() {
  const item = cropItem, opened = toolOpened;
  setCorners(null);
  cropMessage("Looking for the frame…");
  try {
    const response = await fetch(`/api/corners?stem=${encodeURIComponent(item.stem)}`);
    const body = await response.json();
    if (!response.ok) throw new Error(body.error);
    if (toolOpened !== opened) return;  // closed, or opened again meanwhile
    setCorners(body.corners);
    if (!item.edits?.corners) cropStart = String(corners);
    cropMessage(CROP_HELP);
  } catch (err) {
    if (toolOpened !== opened) return;
    setCorners([[0, 0], [1, 0], [1, 1], [0, 1]]);
    cropMessage(`Could not look for the frame (${err.message}). Set it by hand.`, true);
  }
}

function openCropper(item, trigger) {
  cropItem = item;
  cropStart = String(item.edits?.corners ?? "");
  showImage($("cropImg"), imgUrl("original", item));
  openTool("crop", [item], trigger);
  if (item.edits?.corners) {
    setCorners(item.edits.corners.map((c) => [...c]));
    cropMessage(CROP_HELP);
  } else loadAutoCorners();
}

function moveCorner(i, x, y) {
  corners[i] = [x, y].map((v) => Math.min(1, Math.max(0, v)));
  drawCorners();
}

cropHandles.forEach((handle, i) => {
  let grab = null;  // pointer offset from the corner, so it doesn't jump when grabbed
  handle.addEventListener("pointerdown", (e) => {
    const box = cropStage.getBoundingClientRect();
    grab = [e.clientX - corners[i][0] * box.width, e.clientY - corners[i][1] * box.height];
    handle.setPointerCapture(e.pointerId);
  });
  handle.addEventListener("pointermove", (e) => {
    if (!grab) return;
    const box = cropStage.getBoundingClientRect();
    moveCorner(i, (e.clientX - grab[0]) / box.width, (e.clientY - grab[1]) / box.height);
  });
  handle.addEventListener("lostpointercapture", () => { grab = null; });
  handle.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!step) return;
    e.preventDefault();
    const px = e.shiftKey ? 10 : 1;
    moveCorner(i, corners[i][0] + step[0] * px / cropStage.clientWidth,
      corners[i][1] + step[1] * px / cropStage.clientHeight);
  });
});

$("cropAuto").addEventListener("click", loadAutoCorners);
$("cropCancel").addEventListener("click", leaveTool);
$("cropSave").addEventListener("click", () => {
  const item = cropItem;
  closeTool("crop");
  if (!item.done || String(corners) !== cropStart) reprocess(item, `&corners=${corners.flat().join(",")}`);
});

// Eraser: brush strokes {r, points} as fractions of the result, r of its width.
const eraseStage = $("eraseStage"), eraseCanvas = eraseStage.querySelector("canvas"), brush = eraseStage.querySelector("span");
let eraseItem = null, savedStrokes = "[]", strokes = [], stroke = null, brushAt = [.5, .5];
let strokeHistory = [], unmarking = false, eraseAct = "erase";  // history: the strokes before each change
const ERASE_HELP = "Paint over what should disappear, a little beyond its edges. Avoid faces: what you paint over is made up from its surroundings.";

function drawStrokes() {
  const { width, height } = eraseCanvas, context = eraseCanvas.getContext("2d");
  context.clearRect(0, 0, width, height);
  context.strokeStyle = "#ff3b30";
  context.lineCap = context.lineJoin = "round";
  for (const { r, points } of strokes) {
    context.lineWidth = 2 * r * width;
    context.beginPath();
    context.moveTo(points[0][0] * width, points[0][1] * height);
    for (const [x, y] of points) context.lineTo(x * width, y * height);
    context.stroke();
  }
  $("eraseUndo").disabled = !strokes.length && !strokeHistory.length;
  $("eraseUnmark").disabled = !strokes.length && !unmarking;
}

function changeStrokes(changed) {
  strokeHistory.push(strokes);
  strokes = changed;
  drawStrokes();
}

function setUnmarking(on) {
  unmarking = on;
  $("eraseUnmark").setAttribute("aria-pressed", on);
  $("eraseUnmark").disabled = !strokes.length && !on;
}

// Removes the marks under the pointer; a few pixels beside a thin one count too.
function unmark([px, py]) {
  const box = eraseStage.getBoundingClientRect();
  const hit = ({ r, points }) => points.some(([bx, by], i) => {
    const [ax, ay] = points[Math.max(i - 1, 0)];
    const dx = (bx - ax) * box.width, dy = (by - ay) * box.height;
    const x = (px - ax) * box.width, y = (py - ay) * box.height;
    const t = Math.min(1, Math.max(0, (x * dx + y * dy) / (dx * dx + dy * dy || 1)));
    return Math.hypot(x - t * dx, y - t * dy) <= r * box.width + 6;
  });
  const kept = strokes.filter((s) => !hit(s));
  if (kept.length < strokes.length) changeStrokes(kept);
}

function moveBrush() {
  const box = eraseStage.getBoundingClientRect();
  brush.hidden = false;
  brush.style.left = `${brushAt[0] * 100}%`;
  brush.style.top = `${brushAt[1] * 100}%`;
  brush.style.width = brush.style.height = unmarking ? "12px" : `${box.width * $("eraseSize").value / 50}px`;
}

async function openEraser(item, trigger, scratches = false) {
  eraseItem = item;
  eraseAct = scratches ? "scratches" : "erase";
  $("eraseTitle").textContent = t(scratches ? "Scratches" : "Erase");
  $("eraseSave").textContent = t(scratches ? "Repair" : "Erase");
  $("eraseHow").dataset.help = scratches ? "helpScratches" : "helpErase";
  strokes = [];
  savedStrokes = "[]";
  stroke = null;
  strokeHistory = [];
  brushAt = [.5, .5];
  setUnmarking(false);
  $("eraseSearch").hidden = true;
  showImage($("eraseImg"), imgUrl("result", item));
  $("eraseSave").disabled = true;
  $("eraseHelp").textContent = t(ERASE_HELP);
  $("eraseHelp").classList.remove("err");
  drawStrokes();
  openTool("erase", [item], trigger);
  const opened = toolOpened;
  try {
    const [response] = await Promise.all([fetch(`/api/strokes?stem=${encodeURIComponent(item.stem)}`), $("eraseImg").decode()]);
    const body = await response.json();
    if (!response.ok) throw new Error(body.error);
    if (toolOpened !== opened) return;  // closed, or opened again meanwhile
    eraseCanvas.width = $("eraseImg").naturalWidth;
    eraseCanvas.height = $("eraseImg").naturalHeight;
    strokes = body.strokes;
    savedStrokes = JSON.stringify(strokes);
    drawStrokes();
    if (scratches) await findScratches();
    else $("eraseSave").disabled = false;
  } catch (err) {
    if (toolOpened !== opened) return;
    $("eraseHelp").textContent = t(`Could not open the photo (${err.message}).`);
    $("eraseHelp").classList.add("err");
  }
}

function strokePoint(e) {
  const box = eraseStage.getBoundingClientRect();
  return [(e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height]
    .map((v) => Math.min(1.5, Math.max(-0.5, v)));
}

eraseStage.addEventListener("pointerdown", (e) => {
  if (e.button || stroke || $("eraseSave").disabled) return;
  if (unmarking) return unmark(strokePoint(e));
  eraseStage.setPointerCapture(e.pointerId);
  stroke = { r: $("eraseSize").value / 100, points: [strokePoint(e)] };
  changeStrokes([...strokes, stroke]);
});
eraseStage.addEventListener("pointermove", (e) => {
  brushAt = strokePoint(e);
  moveBrush();
  if (unmarking && e.buttons & 1) return unmark(brushAt);
  if (!e.buttons) stroke = null;  // it was painted with the keyboard
  if (!stroke) return;
  stroke.points.push(brushAt);
  drawStrokes();
});
eraseStage.addEventListener("lostpointercapture", () => { stroke = null; });
eraseStage.addEventListener("pointerleave", () => { brush.hidden = true; });
// With the keyboard: Space puts the brush down and lifts it, the arrows move it.
eraseStage.addEventListener("keydown", (e) => {
  const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (!step && e.key !== " " || $("eraseSave").disabled) return;
  e.preventDefault();
  if (step) {
    const px = e.shiftKey ? 20 : 4;
    brushAt = [brushAt[0] + step[0] * px / eraseStage.clientWidth, brushAt[1] + step[1] * px / eraseStage.clientHeight]
      .map((v) => Math.min(1, Math.max(0, v)));
    stroke?.points.push(brushAt);
    drawStrokes();
  } else if (e.repeat) return;
  else if (unmarking) unmark(brushAt);
  else if (stroke) stroke = null;
  else {
    stroke = { r: $("eraseSize").value / 100, points: [brushAt] };
    changeStrokes([...strokes, stroke]);
  }
  moveBrush();
});
eraseStage.addEventListener("focus", () => {
  if (!eraseStage.matches(":focus-visible") || $("eraseSave").disabled) return;
  moveBrush();
  $("eraseHelp").textContent = t("Move the brush with the arrow keys (hold Shift for bigger steps). Space starts painting, and stops it.");
});
eraseStage.addEventListener("blur", () => { stroke = null; brush.hidden = true; });
$("eraseUndo").addEventListener("click", () => {
  strokes = strokeHistory.pop() ?? strokes.slice(0, -1);
  drawStrokes();
});
$("eraseUnmark").addEventListener("click", () => setUnmarking(!unmarking));

// Marks them for the user to check. Until it is done, nothing can be painted.
async function findScratches() {
  const item = eraseItem, opened = toolOpened, help = $("eraseHelp");
  help.textContent = t("Looking for scratches. This takes several seconds.");
  $("eraseSearch").hidden = false;
  try {
    const response = await fetch(`/api/scratches?stem=${encodeURIComponent(item.stem)}`);
    const body = await response.json();
    if (!response.ok) throw new Error(body.error);
    if (toolOpened !== opened) return;
    if (body.strokes.length) changeStrokes([...strokes, ...body.strokes]);
    help.textContent = t(body.strokes.length
      ? `${body.strokes.length} spots marked. It can be wrong: turn on Unmark and touch what should stay. Faces are not searched. Erasing many spots can take a few minutes.`
      : "No scratches found. You can still paint over what should disappear.");
  } catch (err) {
    if (toolOpened !== opened) return;
    help.textContent = t(`Could not look for scratches (${err.message}).`);
    help.classList.add("err");
  }
  $("eraseSearch").hidden = true;
  $("eraseSave").disabled = false;
}
$("eraseCancel").addEventListener("click", leaveTool);
$("eraseSave").addEventListener("click", () => {
  const item = eraseItem, changed = JSON.stringify(strokes) !== savedStrokes;
  if (changed) toolOnly = false;  // it can take minutes: the photo stays open, with the progress on it, also if it was opened from a card
  closeTool("erase");
  if (changed) reprocess(item, "", JSON.stringify({ strokes }));
});

let facesItems = [], toolOpened = 0;  // counts, so that a late answer from the server is dropped

// The controls of a tool are beside the photo in the large view, or in a window of their own for several photos.
function openTool(id, list, trigger) {
  toolOpened++;
  tidyTool();
  if (list.length > 1) return openDialog($(id), trigger);
  toolOnly = !$("viewer").open;  // started from a card: afterwards back to the cards
  if (toolOnly) openViewer(list[0], trigger);
  viewerTool = id;
  $("viewer").classList.add("editing");
  $("viewer").classList.toggle("toning", id === "tone");
  const panel = $(`${id}Panel`), area = $(`${id}Area`);  // the area takes the place of the photo
  $("viewer").classList.toggle("staged", !!area);
  if (area) area.hidden = panel.hidden = false;
  else $("viewerSide").append(panel);
  (panel.querySelector("input") ?? panel.querySelector("button")).focus();
}

function tidyTool() {
  for (const id of ["crop", "erase"]) $(`${id}Area`).hidden = $(`${id}Panel`).hidden = true;
  for (const id of ["faces", "tone"]) $(id).prepend($(`${id}Panel`));
  $("viewer").classList.remove("editing", "staged");
}

function closeTool(id) {
  if (viewerTool !== id) return $(id).close();
  viewerTool = "";
  toolOpened++;
  if (toolOnly) return $("viewer").close();  // tidied when it is opened again, so that nothing jumps while it fades
  tidyTool();
  $("viewerTools").querySelector(`[data-act="${id === "erase" ? eraseAct : id}"]`)?.focus();
}

function cancelTool(id) {
  closeTool(id);
  $("viewer").classList.remove("toning");
}

// Back to where the tool was started; false if the user would rather keep what is painted.
function leaveTool() {
  if (viewerTool === "erase" && JSON.stringify(strokes) !== savedStrokes && !ask("Close the eraser? Your changes since opening it will be lost.")) return false;
  cancelTool(viewerTool);
  return true;
}
document.addEventListener("keydown", (e) => {  // not the dialog's cancel event: browsers let a second Esc skip that
  if (e.key !== "Escape" || !viewerTool || document.querySelector("dialog[open]:not(#viewer)")) return;
  e.preventDefault();
  leaveTool();
});

function openFaces(list, trigger) {
  facesItems = list;
  const strength = list.find((item) => item.edits?.faces)?.edits.faces;
  $("facesStrength").value = Math.round((strength ?? 0.5) * 100);
  $("facesValue").textContent = `${$("facesStrength").value}%`;
  $("facesRemove").hidden = !strength;
  openTool("faces", list, trigger);
}

$("facesStrength").addEventListener("input", (e) => { $("facesValue").textContent = `${e.target.value}%`; });
$("facesCancel").addEventListener("click", () => cancelTool("faces"));
$("facesRemove").addEventListener("click", () => {
  closeTool("faces");
  for (const item of facesItems) if (item.edits?.faces) reprocess(item, "&undo=faces");
});
$("facesSave").addEventListener("click", () => {
  closeTool("faces");
  const strength = $("facesStrength").value;
  for (const item of facesItems) if (Math.round((item.edits?.faces ?? 0) * 100) !== Number(strength)) reprocess(item, `&faces=${strength}`);
});

// The date the photo was taken. Only the file's date changes, so the photo is not processed again.
let dateItems = null;

async function saveDate(item, text) {
  upsert(await api(`/api/date?stem=${encodeURIComponent(item.stem)}&date=${encodeURIComponent(text)}`), { error: null });
}

function openDate(list, trigger) {
  dateItems = list;
  $("dateName").textContent = titleOf(list);
  $("dateText").value = list.find((item) => item.edits?.date)?.edits.date ?? "";
  $("dateError").textContent = "";
  openDialog($("date"), trigger);
  $("dateText").focus();
}
$("dateCancel").addEventListener("click", () => $("date").close());
$("date").addEventListener("close", () => { dateItems = null; });
$("dateForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const list = dateItems, text = $("dateText").value;
  if (!list || $("dateSave").disabled) return;  // already closing or saving
  const dated = list.filter((item) => item.edits?.date && item.edits.date !== text.trim()).length;
  if (dated && !ask(`${dated} of these photos already ${dated === 1 ? "has" : "have"} a date. Replace it?`)) return;
  $("dateSave").disabled = true;
  $("dateError").textContent = "";
  try {
    await saveDate(list[0], text);  // tells whether the date is good; the rest can wait for its turn
    for (const item of list.slice(1)) addJob(item, `/api/date?stem=${encodeURIComponent(item.stem)}&date=${encodeURIComponent(text)}`);
    if (list.length > 1) jobsDone++;  // the first one counts too
    $("date").close();
  } catch (err) {
    $("dateError").textContent = t(`Not saved: ${err.message}.`);
  } finally {
    $("dateSave").disabled = false;
  }
});

// Brightness, warmth and contrast, with a live preview.
const toneInputs = [...document.querySelectorAll("#tone input")];
let toneItems = [];  // the first one is the preview

const toneValues = () => toneInputs.map((input) => Number(input.value));

// [red, green, blue] curves of 256 values 0..1: the same as adjust_tone in colours.py.
function toneCurves([brightness, warmth, contrast]) {
  return [-1, 0, 1].map((tint) => Array.from({ length: 256 }, (_, i) => {
    const y = (i / 255) ** 2 ** ((0.35 * tint * warmth - brightness) / 100);
    return y + 0.007 * contrast * (y * y * (3 - 2 * y) - y);
  }));
}

function previewTone() {
  toneInputs.forEach((input) => {
    input.parentElement.querySelector("output").textContent = input.value > 0 ? `+${input.value}` : input.value;
  });
  // the picture has the saved adjustment in it already: take that back first
  const saved = toneCurves(toneItems[0].edits?.tone ?? [0, 0, 0]), wanted = toneCurves(toneValues());
  document.querySelectorAll("#toneFilter feComponentTransfer > *").forEach((channel, c) => {
    let from = 0;
    channel.setAttribute("tableValues", wanted[c].map((_, i) => {
      while (from < 254 && saved[c][from + 1] < i / 255) from++;
      const [low, high] = [saved[c][from], saved[c][from + 1]];
      const part = Math.min(1, Math.max(0, (i / 255 - low) / (high - low)));
      return (wanted[c][from] + (wanted[c][from + 1] - wanted[c][from]) * part).toFixed(4);
    }).join(" "));
  });
}

function openTone(list, trigger) {
  const [item] = toneItems = list;
  $("toneName").textContent = list.length > 1 ? titleOf(list) : t("Adjust");
  toneInputs.forEach((input, i) => { input.value = item.edits?.tone?.[i] ?? 0; });
  if (list.length > 1) showImage($("toneImg"), imgUrl("result", item));
  previewTone();
  openTool("tone", list, trigger);
}
toneInputs.forEach((input) => input.addEventListener("input", previewTone));
$("toneReset").addEventListener("click", () => {
  toneInputs.forEach((input) => { input.value = 0; });
  previewTone();
});
$("toneCancel").addEventListener("click", () => cancelTool("tone"));
$("toneSave").addEventListener("click", () => {
  closeTool("tone");
  for (const item of toneItems) if (String(toneValues()) !== String(item.edits?.tone ?? [0, 0, 0])) reprocess(item, `&tone=${toneValues()}`);
  if ($("viewer").open) refreshViewer();
});

const drop = $("drop");
$("pickBtn").addEventListener("click", () => $("fileInput").click());
$("fileInput").addEventListener("change", (e) => { addFiles(e.target.files); e.target.value = ""; });
["dragenter", "dragover"].forEach((t) => document.addEventListener(t, (e) => {
  e.preventDefault(); drop.classList.add("over");
}));
["dragleave", "drop"].forEach((t) => document.addEventListener(t, (e) => {
  e.preventDefault();
  if (t === "drop" || !e.relatedTarget) drop.classList.remove("over");
}));
document.addEventListener("drop", (e) => addFiles(e.dataTransfer.files));

// Settings: model downloads and the choice of the colourising model.
let settingsTimer = 0;

async function saveSettings(change) {
  showSettings(await api("/api/settings", { body: JSON.stringify(change) }));
}

function settingsError(err) { $("settingsError").textContent = t(err?.message ?? err); }

// Redraws a model list only when it changed: a download asks for the state twice a second.
function setRows(box, html) {
  if (box.shownHtml === html) return;
  const focused = box.contains(document.activeElement) && selectorOf(document.activeElement);
  box.innerHTML = box.shownHtml = html;
  localise(box);
  if (focused) (box.querySelector(`${focused}:not(:disabled)`) || $("settingsClose")).focus();
}

const megabytes = (bytes) => `${Math.round(bytes / 1e6)} MB`;

function modelFacts(m) {
  return `Version ${esc(m.version)}${m.installed ? ` · ${megabytes(m.size)} · Installed` : ""}`;
}

function modelButton(m, working) {
  const [action, text] = m.installed ? ["remove", "Remove"] : ["download", `Download (${megabytes(m.size)})`];
  return `<button type="button" data-${action}="${m.id}" aria-label="${text}: ${esc(m.label)}" ${working ? "disabled" : ""}>${text}</button>`;
}

function showFolder({ path, is_default, free }, working) {
  const input = $("folderPath");
  if (input.shownPath !== path) input.value = input.shownPath = path;  // otherwise keep what is being typed
  $("folderFree").textContent = t(free === null ? "This drive is not available now." : `Free space: ${(free / 1e9).toFixed(1)} GB.`);
  $("folderMove").disabled = working;
  $("folderDefault").disabled = working;
  $("folderDefault").hidden = is_default;
}

function photoRow(kind, label, { count, size }, buttons) {
  return `<div class="model-row"><span>${label}<small>${count} ${count === 1 ? "photo" : "photos"} · ${megabytes(size)}</small></span>
    ${buttons.map(([act, text]) => `<button type="button" data-photos="${act}" data-kind="${kind}" aria-label="${text}: ${label}" ${count ? "" : "disabled"}>${text}</button>`).join("")}</div>`;
}

function showSettings({ colour, tools, folder, photos, progress }) {
  $("photosPath").textContent = photos.path;
  setRows($("photoRows"), photoRow("originals", "Originals", photos.originals, [["delete", "Delete all"]])
    + photoRow("enhanced", "Enhanced photos", photos.enhanced, [["delete", "Delete all"]])
    + photoRow("deleted", "Deleted photos", photos.deleted, [["restore", "Restore"], ["empty", "Delete for good"]]));
  const working = progress.state === "working";
  colourReady = colour.some((m) => m.selected && m.installed);
  setRows($("colourModels"), colour.map((m) => `
    <div class="model-row">
      <label><input type="radio" name="colourModel" value="${m.id}" ${m.selected && m.installed ? "checked" : ""} ${m.installed ? "" : "disabled"}>
        <span>${esc(m.label)}<small>${esc(m.note)}</small><small>${modelFacts(m)}</small></span></label>
      ${modelButton(m, working)}
    </div>`).join(""));
  toolReady = Object.fromEntries(tools.map((m) => [m.id, m.installed]));
  setRows($("toolModels"), tools.map((m) => `
    <div class="model-row">
      <span>${esc(m.label)}<small>${esc(m.note)}</small><small>${modelFacts(m)}</small></span>
      ${modelButton(m, working)}
    </div>`).join(""));
  showFolder(folder, working);
  $("downloadBox").hidden = !working;
  if (progress.state === "error") settingsError(progress.error);
  if (working) {
    const bar = $("downloadBar");
    if (progress.total) { bar.max = progress.total; bar.value = progress.done; } else bar.removeAttribute("value");
    if ($("downloadLabel").textContent !== t(progress.label)) $("downloadLabel").textContent = t(progress.label);  // read aloud once
    $("downloadAmount").textContent = progress.total ? t(`${Math.round(progress.done / 1e6)} of ${Math.round(progress.total / 1e6)} MB`) : "";
  }
  clearTimeout(settingsTimer);
  if (working) settingsTimer = setTimeout(refreshSettings, 500);
}

async function refreshSettings() {
  try {
    const status = await (await fetch("/api/settings")).json();
    showSettings(status);
  } catch { settingsError("Can't reach the server. Is the app running?"); }
}

async function openSettings(trigger, message = "") {
  settingsError(message);
  $("askDelete").checked = localStorage.getItem("askDelete") !== "no";
  openDialog($("settings"), trigger);
  await refreshSettings();
}

$("language").innerHTML = codes.map((code) => `<option value="${code}" lang="${code}">${esc(LANGUAGES[code]?.name ?? "English")}</option>`).join("");
$("language").value = language;
$("language").addEventListener("change", (e) => {
  if (busy) {  // the reload would drop the waiting photos
    e.target.value = language;
    return settingsError("Wait until the photos are processed, then change the language.");
  }
  localStorage.setItem("language", e.target.value);
  location.reload();
});
$("theme").value = document.documentElement.dataset.theme || "system";
$("theme").addEventListener("change", (e) => {
  localStorage.setItem("theme", e.target.value);
  document.documentElement.dataset.theme = e.target.value;
});
$("askDelete").addEventListener("change", (e) => localStorage.setItem("askDelete", e.target.checked ? "yes" : "no"));
const toolBoxes = [...$("cardTools").querySelectorAll("input")];
function showCardTools() {
  for (const box of toolBoxes) {
    box.checked = onCard.includes(box.value);
    box.disabled = !box.checked && onCard.length >= MOST_ON_CARD;
  }
}
showCardTools();
$("cardTools").addEventListener("change", () => {
  onCard = toolBoxes.filter((box) => box.checked).map((box) => box.value);
  localStorage.setItem("cardTools", onCard.join(","));
  showCardTools();
  inOrder().forEach(render);
});
$("settingsBtn").addEventListener("click", (e) => openSettings(e.currentTarget));
$("settingsClose").addEventListener("click", () => $("settings").close());
$("settings").addEventListener("click", async (e) => {
  const { download, remove } = e.target.closest("[data-download], [data-remove]")?.dataset ?? {};
  if (!download && !remove) return;
  if (remove && !ask("Remove this model? What needs it will not work until you download it again, and photos already edited with it can't be processed again until then. Their current results stay.")) return;
  changeModels(download ? `/api/download?model=${download}` : `/api/remove?model=${remove}`);
});

const PHOTO_QUESTIONS = {
  originals: "Delete all originals? The enhanced photos stay, but they can't be edited any more. You can bring the originals back until you press Delete for good.",
  enhanced: "Delete all enhanced photos? The originals and your edits stay, and Redo makes each photo again. You can bring them back until you press Delete for good.",
  deleted: "Delete these photos for good? They can't be brought back after this.",
};
$("photoRows").addEventListener("click", async (e) => {
  const { photos: act, kind } = e.target.closest("[data-photos]")?.dataset ?? {};
  if (!act) return;
  if (busy) return settingsError("Wait until the photos are processed, then try again.");
  if (act !== "restore" && !ask(PHOTO_QUESTIONS[kind])) return;
  settingsError("");
  try {
    const status = await api({ delete: `/api/delete?all=${kind}`, restore: "/api/restore", empty: "/api/empty-deleted" }[act]);
    $("toast").hidden = true;  // its photo may be back or gone by now
    if (status.items) showItems(status.items);
    showSettings(status);
    if (status.complete === false) settingsError("Some photos stayed among the deleted ones, because others have the same names now.");
  } catch (err) { settingsError(err); }
});

async function changeModels(url, body) {
  settingsError("");
  try { showSettings(await api(url, { body })); } catch (err) { settingsError(err); }
}
$("folderForm").addEventListener("submit", (e) => {
  e.preventDefault();
  changeModels("/api/folder", $("folderPath").value);
});
$("folderDefault").addEventListener("click", () => changeModels("/api/folder", ""));
$("colourModels").addEventListener("change", (e) => saveSettings({ colour_model: e.target.value }).catch((err) => {
  settingsError(err);
  $("colourModels").shownHtml = null;  // the choice was not saved: show the real one at the next refresh
}));

// Help: a part for each tool, with a before and after to drag like in the large view
const helpTabs = [...$("helpTabs").children];
helpTabs.forEach((tab) => {
  tab.insertAdjacentHTML("afterbegin", ICONS[{ helpRotate: "right", helpCrop: "crop", helpErase: "erase", helpScratches: "scratches", helpFaces: "faces", helpColour: "colour", helpTone: "tone", helpUndo: "undo", helpDownload: "down", helpTips: "tip" }[tab.dataset.part]]);
  tab.addEventListener("click", () => showHelp(tab.dataset.part));
});
function showHelp(part) {
  for (const tab of helpTabs) {
    const on = tab.dataset.part === part;
    tab.setAttribute("aria-pressed", on);
    $(tab.dataset.part).hidden = !on;
  }
  $("help").querySelectorAll("section:not([hidden]) .compare-stage input").forEach(moveLine);
}
document.querySelectorAll("#help .compare-stage input").forEach((line) => line.addEventListener("input", () => moveLine(line)));
document.querySelectorAll("#helpBtn, .how").forEach((button) => button.addEventListener("click", () => {
  showHelp(button.dataset.help ?? "helpRotate");
  openDialog($("help"), button);
}));
$("helpClose").addEventListener("click", () => $("help").close());

async function load() {
  try {
    const settings = refreshSettings();  // which models are there; also follows a download that is still running
    const data = await (await fetch("/api/items")).json();
    await settings;  // first: without it, a tool on a card would ask for a model that is there already
    $("version").textContent = data.version;
    for (const it of [...data.items].reverse()) upsert(it, { state: "idle" });  // cards are prepended
    $("empty").hidden = items.size > 0;
    $("albumBtn").disabled = false;
  } catch (err) {
    setStatus("Can't reach the server. Is the app running?", true);
  }
}
load();
