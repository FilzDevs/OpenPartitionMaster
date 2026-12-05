"use strict";

const $ = id => document.getElementById(id);
const token = location.hash.slice(1) || sessionStorage.getItem("opm-session") || "";
if (location.hash) {
  sessionStorage.setItem("opm-session", token);
  history.replaceState(null, "", "/");
}

const state = {disks: [], disk: null, part: null, pending: null, busy: false, windows: false};
const palette = ["#73a6ff", "#64cfb9", "#c5a1ff", "#edbc78"];
const mib = 1024 ** 2;
const sizeField = ["size", "Größe (MiB)", "number"];
const startField = ["start", "Start (MiB)", "number"];
const clusterField = ["cluster", "Clustergröße (Bytes)", ["", "512", "1024", "2048", "4096", "8192", "16384", "32768", "65536"]];
const labelField = ["label", "Bezeichnung", "text"];
const toggleField = ["toggle", "Deaktivieren", "checkbox"];
const actions = [
  ["init", "Initialisieren", "disk", [["style", "Partitionstabelle", ["gpt", "mbr"]]]],
  ["table", "Leere GPT-/MBR-Tabelle wechseln", "disk", [["style", "Partitionstabelle", ["gpt", "mbr"]]]],
  ["create", "Partition erstellen", "disk", [startField, sizeField]],
  ["delete-all", "Alle Partitionen löschen", "disk"],
  ["format", "Formatieren", "part", [["fs", "Dateisystem", "filesystems"], labelField]],
  ["delete", "Partition löschen", "part"],
  ["resize", "Größe ändern", "part", [sizeField]],
  ["split", "Partition aufteilen", "part", [["size", "Größe der bestehenden Partition (MiB)", "number"]], "linux"],
  ["move", "In freien Bereich verschieben", "part", [startField], "linux"],
  ["label", "Bezeichnung ändern", "part", [labelField]],
  ["letter", "Laufwerksbuchstaben ändern", "part", [["letter", "Laufwerksbuchstabe", "text"]], "windows"],
  ["active", "MBR-Partition aktiv setzen", "part", [toggleField]],
  ["hide", "Partition ausblenden", "part", [toggleField]],
  ["convert-ntfs", "FAT in NTFS konvertieren", "part", [], "windows"],
  ["check", "Dateisystem prüfen", "part", [], null, true],
  ["repair", "Dateisystem reparieren", "part"],
  ["align", "4-KiB-Ausrichtung prüfen", "part", [], null, true],
  ["smart", "Datenträgerzustand abfragen", "disk", [], null, true],
  ["speed", "Lesegeschwindigkeit messen", "disk", [], "linux", true],
  ["surface", "Oberfläche prüfen", "disk", [], "linux", true],
  ["optimize", "Fragmentierung analysieren", "part", [], null, true],
  ["defrag", "Defragmentieren", "part", [], "windows"],
  ["spaces", "Speicherverbünde anzeigen", "disk", [], null, true],
  ["lock", "Schreibschutz setzen", "disk"],
  ["unlock", "Schreibschutz entfernen", "disk"],
  ["clone", "Datenträger klonen", "disk", [["target", "Zieldatenträger", "disks"]], "linux"],
  ["clone-part", "Partition klonen", "part", [["target", "Zielpartition", "partitions"]], "linux"],
  ["wipe", "Datenträger überschreiben", "disk", [], "linux"],
  ["wipe-part", "Partition überschreiben", "part", [], "linux"],
  ["browse", "Im Dateimanager öffnen", "part", [], null, true],
];

async function api(path, body) {
  const options = {headers: {"X-Session": token}};
  if (body) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (!response.headers.get("content-type")?.startsWith("application/json")) {
    throw new Error("Lokale Sitzung ungültig. Die URL aus der Konsole erneut öffnen.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function formatSize(bytes) {
  if (bytes == null) return "—";
  const exponent = Math.min(4, Math.floor(Math.log(Math.max(bytes, 1)) / Math.log(1024)));
  const value = new Intl.NumberFormat("de", {maximumFractionDigits: 2}).format(bytes / 1024 ** exponent);
  return value + " " + ["B", "KiB", "MiB", "GiB", "TiB"][exponent];
}

function element(tag, value = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  node.className = className;
  return node;
}

function button(value, onClick, className = "") {
  const node = element("button", value, className);
  node.type = "button";
  node.onclick = onClick;
  return node;
}

function notice(message = "") {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}

async function refresh(clearNotice = true) {
  if (clearNotice) notice();
  try {
    const data = await api("/api/disks");
    state.disks = data.disks;
    state.windows = data.windows;
    state.disk = state.disks.find(disk => disk.id === state.disk?.id) || state.disks[0] || null;
    state.part = state.disk?.partitions.find(part => part.id === state.part?.id) || null;
    render();
  } catch (error) {
    notice(error.message);
  }
}

function partitionName(part) {
  return part.label ? part.label + " · " + part.id : part.id;
}

function segments(disk) {
  let end = 0;
  const rows = [];
  for (const part of [...disk.partitions].sort((a, b) => a.start - b.start)) {
    if (part.start - end >= mib / 2) rows.push({size: part.start - end, start: end});
    rows.push(part);
    end = Math.max(end, part.start + part.size);
  }
  if (disk.size > end) rows.push({size: disk.size - end, start: end});
  return rows;
}

function render() {
  const {disk, part} = state;
  $("platform").textContent = state.windows ? "Windows" : "Linux";
  $("disks").replaceChildren(...state.disks.map(item => {
    const select = button(item.model || item.id, () => {
      state.disk = item;
      state.part = null;
      render();
    }, item === disk ? "selected" : "");
    select.append(element("small", item.id + " · " + formatSize(item.size)));
    return select;
  }));
  $("disk-title").textContent = disk ? disk.model || disk.id : "Keine Datenträger gefunden";
  $("disk-meta").textContent = disk ? [disk.id, disk.style.toUpperCase(), formatSize(disk.size),
    disk.protected ? "Aktiv / geschützt" : "", disk.readonly ? "Schreibgeschützt" : ""].filter(Boolean).join(" · ") : "";
  $("layout").hidden = !disk;
  if (disk) {
    const rows = segments(disk);
    $("map").replaceChildren(...rows.map((entry, index) => {
      const label = entry.id ? partitionName(entry) : "Nicht zugeordnet";
      const select = button(label, () => {
        state.part = entry.id ? entry : null;
        render();
      }, "segment " + (entry.id ? (entry === part ? "selected" : "") : "free"));
      select.style.flexGrow = String(Math.max(entry.size / disk.size, 0.015));
      select.style.setProperty("--segment-color", palette[index % palette.length]);
      select.title = label + " · " + formatSize(entry.size);
      select.setAttribute("aria-label", select.title);
      return select;
    }));
    $("partitions").replaceChildren(...rows.map(entry => {
      const row = element("tr");
      const first = element("td");
      if (entry.id) {
        first.append(button(partitionName(entry), () => { state.part = entry; render(); },
          entry === part ? "selected" : ""));
      } else {
        first.textContent = "Nicht zugeordnet";
      }
      row.append(first, ...[entry.fs || "—", formatSize(entry.size), formatSize(entry.free),
        entry.mount || "—"].map(value => element("td", value)));
      return row;
    }));
  }
  const platform = state.windows ? "windows" : "linux";
  $("actions").replaceChildren(...actions.filter(action => !action[4] || action[4] === platform)
    .map(action => {
      const [id, label, scope, , , readOnly] = action;
      const item = button(label, () => begin(action));
      item.disabled = state.busy || !disk || (scope === "part" && !part) ||
        (!readOnly && (disk?.protected || (disk?.readonly && id !== "unlock"))) ||
        (id === "init" && disk?.style !== "raw") ||
        (id === "table" && (disk?.style === "raw" || disk?.partitions.length)) || (id === "create" && disk?.style === "raw") ||
        (["active", "hide"].includes(id) && disk?.style !== "mbr" && (id === "active" || !state.windows));
      return item;
    }));
  $("refresh").disabled = state.busy;
  $("pending").textContent = state.pending?.description || "Keine Änderung vorgemerkt.";
  $("preview").textContent = state.pending?.preview || "";
  $("preview").hidden = !state.pending?.preview;
  $("cancel").hidden = !state.pending || state.busy;
  $("apply").disabled = !state.pending || state.busy;
  $("apply").textContent = state.busy ? "Aktion läuft …" : "Änderung anwenden";
}

function begin(action) {
  const [id, label, scope, fields = [], , readOnly] = action;
  const disk = state.disk;
  const part = scope === "part" ? state.part : null;
  const cloneTargets = state.disks.filter(item => item !== disk && !item.protected && !item.readonly);
  const targetOptions = id === "clone-part"
    ? cloneTargets.flatMap(item => item.partitions.filter(row => !row.busy && row.size >= part.size)
      .map(row => [item, row]))
    : cloneTargets.filter(item => item.size === disk.size).map(item => [item, null]);
  const operation = {action: id, disk: disk.id, identity: disk.identity, disk_size: disk.size,
    layout: disk.partitions.map(row => [row.id, row.start, row.size]),
    part: part?.id, geometry: part ? [part.start, part.size] : null, args: {}};
  $("action-title").textContent = label;
  $("action-target").textContent = part ? disk.id + " · " + partitionName(part) : disk.id;
  $("action-error").textContent = "";
  $("stage").textContent = readOnly ? "Ausführen" : "Vormerken";
  $("fields").replaceChildren();
  const inputs = new Map();
  const visibleFields = id === "format" && state.windows ? [...fields, clusterField] : fields;

  for (const [name, title, type] of visibleFields) {
    const options = Array.isArray(type) ? type : {
      filesystems: state.windows ? ["ntfs", "exfat", "fat32", "refs"] : ["ext4", "ext3", "ext2", "fat32", "exfat", "ntfs"],
      disks: targetOptions.map(([item]) => item.id),
      partitions: targetOptions.map(([item, row]) => item.id + " · " + row.id),
    }[type];
    const input = element(options ? "select" : "input");
    if (options) {
      options.forEach((value, index) => {
        const option = element("option", value || "Standard");
        option.value = ["disks", "partitions"].includes(type) ? String(index) : value;
        input.append(option);
      });
    } else {
      input.type = type;
      input.required = type === "number" || name === "letter";
      if (type === "number") {
        input.min = "1";
        input.step = "1";
        if (name === "start") input.value = String(Math.ceil((disk.partitions.length ?
          Math.max(...disk.partitions.map(row => row.start + row.size)) : mib) / mib));
        if (id === "resize") input.value = String(Math.floor(part.size / mib));
      }
    }
    const wrapper = element("label", title);
    wrapper.append(input);
    $("fields").append(wrapper);
    inputs.set(name, input);
  }

  $("form").onsubmit = event => {
    event.preventDefault();
    for (const [name, input] of inputs) operation.args[name] = input.type === "checkbox" ? input.checked : input.value;
    let targetText = $("action-target").textContent;
    if (["clone", "clone-part"].includes(id)) {
      const [target, row] = targetOptions[Number(operation.args.target)] || [];
      if (!target) {
        $("action-error").textContent = "Kein passendes unbenutztes Ziel verfügbar.";
        return;
      }
      Object.assign(operation.args, {target: target.id, target_identity: target.identity, target_size: target.size,
        target_part: row?.id, target_geometry: row ? [row.start, row.size] : null});
      targetText += " → " + (row?.id || target.id);
    }
    $("edit").close();
    if (readOnly) {
      execute(operation);
      return;
    }
    const changes = [];
    if (id === "split") changes.push("Bestehende Partition " + operation.args.size + " MiB, Rest als neue unformatierte Partition");
    if (id === "resize") changes.push(formatSize(part.size) + " → " + formatSize(Number(operation.args.size) * mib));
    if (id === "move") changes.push("Neuer Start bei " + operation.args.start + " MiB");
    if (id === "create") changes.push("Start " + operation.args.start + " MiB, Größe " + operation.args.size + " MiB");
    if (id === "format") changes.push("Dateisystem " + operation.args.fs.toUpperCase());
    if (id === "init" || id === "table") changes.push(operation.args.style.toUpperCase());
    state.pending = {operation, description: label + " · " + targetText,
      preview: changes.join(" · "), confirm: operation.args.target_part || operation.args.target || part?.id || disk.id};
    render();
  };
  $("edit").showModal();
}

async function execute(operation) {
  state.busy = true;
  $("result").hidden = true;
  notice();
  render();
  try {
    const data = await api("/api/apply", operation);
    $("result").textContent = data.output || "Aktion abgeschlossen.";
    $("result").hidden = false;
  } catch (error) {
    notice(error.message);
  } finally {
    state.busy = false;
    await refresh(false);
  }
}

$("refresh").onclick = () => refresh();
$("cancel").onclick = () => { state.pending = null; render(); };
$("dismiss").onclick = () => $("edit").close();
$("close-confirm").onclick = () => $("confirm").close();
$("apply").onclick = () => {
  const pending = state.pending;
  $("confirm-target").textContent = pending.description;
  $("confirm-label").firstChild.textContent = "Zur Bestätigung „" + pending.confirm + "“ eingeben";
  $("confirmation").value = "";
  $("confirmation").setCustomValidity("");
  $("confirm").showModal();
};
$("confirmation").oninput = () => $("confirmation").setCustomValidity("");
$("confirm-form").onsubmit = event => {
  event.preventDefault();
  const pending = state.pending;
  if ($("confirmation").value.trim() !== pending.confirm) {
    $("confirmation").setCustomValidity("Kennung stimmt nicht überein.");
    $("confirmation").reportValidity();
    return;
  }
  $("confirm").close();
  state.pending = null;
  execute(pending.operation);
};

refresh();
