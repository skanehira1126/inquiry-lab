"use strict";

const $ = id => document.getElementById(id);
const pageSize = 8;
const collator = new Intl.Collator("ja", { numeric: true });
let data, modes, domains, sort, page, selected;

function failed(error) {
  $("viewer").hidden = true;
  $("status").hidden = false;
  $("status").textContent = error.message || "表を表示できません。";
}

function start(result, meta) {
  const rows = result.rows ?? meta?.["inquiry-lab/rows"];
  if (!Array.isArray(rows) || (result.row_count != null && rows.length !== result.row_count)) {
    throw new Error("表のデータを受け取れませんでした。再表示してください。");
  }
  data = { ...result, rows };
  modes = new Map(Object.entries(data.display));
  sort = null;
  page = 0;
  $("title").textContent = data.title;
  $("source").textContent = data.source;
  $("query").value = "";
  $("settings").hidden = !modes.size;
  $("settings").setAttribute("aria-expanded", "false");
  $("options").hidden = true;
  $("column").replaceChildren(new Option("すべての数値列", ""));
  $("head").replaceChildren();
  $("grid").style.setProperty("--columns", data.columns.length);
  data.columns.forEach((name, index) => {
    const header = document.createElement("th");
    header.scope = "col";
    if (modes.has(name)) {
      header.className = "number";
      $("column").add(new Option(name, name));
    }
    const button = document.createElement("button");
    const label = document.createElement("span");
    label.textContent = name;
    button.title = name + " で並べ替え";
    button.append(label);
    button.onclick = () => {
      if (sort?.index !== index) sort = { index, direction: 1 };
      else if (sort.direction === 1) sort.direction = -1;
      else sort = null;
      page = 0;
      render();
    };
    header.append(button);
    $("head").append(header);
  });
  $("missing").hidden = !data.rows.some(row => row.includes(null));
  $("status").hidden = true;
  $("viewer").hidden = false;
  $("grid").scrollLeft = 0;
  updateModes();
  render();
}

function updateModes() {
  const column = $("column").value;
  const active = column ? [modes.get(column)] : [...modes.values()];
  for (const button of $("modes").children) {
    button.setAttribute("aria-pressed", active.every(mode => mode === button.dataset.mode));
  }
  const group = data.shared_scale;
  $("scale").textContent = "全行を基準に、負の値を含む列と正負表示は 0 を中心に描きます。" +
    (group.length > 1 ? " 共通の尺度を使う列は " + group.join("、") + " です。" : "");
  const shared = group.map(name => data.columns.indexOf(name));
  const common = shared.length ? domain(shared) : null;
  domains = data.columns.map((name, i) => {
    if (shared.includes(i)) return common;
    return modes.has(name) ? domain([i]) : null;
  });
}

function domain(indices) {
  const values = data.rows.flatMap(row => indices.map(i => row[i])).filter(v => v !== null);
  const min = Math.min(...values), max = Math.max(...values);
  const signed = min < 0 || indices.some(i => modes.get(data.columns[i]) === "delta");
  return { min, max, signed, magnitude: Math.max(Math.abs(min), Math.abs(max)) };
}

function mark(button, value, mode, { min, max, signed, magnitude }) {
  const fraction = magnitude ? Math.abs(value) / magnitude : 0;
  button.classList.add("mark");
  if (signed) {
    button.style.setProperty("--tone", value < 0 ? "var(--negative)" : "var(--positive)");
  }
  if (mode === "heatmap") {
    const intensity = !signed && max > min ? (value - min) / (max - min) : fraction;
    button.style.setProperty("--strength", 0.06 + 0.42 * intensity);
  } else {
    const width = (signed ? 50 : 100) * fraction;
    button.style.setProperty("--width", width + "%");
    if (signed) {
      button.classList.add("split");
      button.classList.toggle("negative", value < 0);
      button.style.setProperty("--start", (value < 0 ? 50 - width : 50) + "%");
    }
  }
}

function format(value, mode) {
  if (value === null) return "—";
  if (value === "") return '""';
  if (typeof value !== "number") return String(value);
  const text = Number.isSafeInteger(value) ? value.toLocaleString("ja-JP") : String(value);
  return mode === "delta" && value > 0 ? "+" + text : text;
}

function cell(rowIndex, index) {
  const name = data.columns[index], value = data.rows[rowIndex][index];
  const mode = modes.get(name);
  const td = document.createElement("td");
  if (mode) td.className = "number";
  const button = document.createElement("button");
  const label = document.createElement("span");
  label.textContent = format(value, mode);
  button.append(label);
  button.title = name + " · " + (value === null ? "欠損" : label.textContent);
  button.setAttribute("aria-pressed", "false");
  if (value === null) {
    button.className = "missing";
    button.setAttribute("aria-label", "欠損");
  } else if (mode && mode !== "plain") {
    mark(button, value, mode, domains[index]);
  }
  button.onclick = () => selectCell(button, rowIndex, index);
  td.append(button);
  return td;
}

function compareRows(a, b) {
  const left = data.rows[a][sort.index], right = data.rows[b][sort.index];
  if (left === null || right === null) return Number(left === null) - Number(right === null);
  if (modes.has(data.columns[sort.index])) return sort.direction * (left - right);
  return sort.direction * collator.compare(String(left), String(right));
}

function render() {
  clearSelection();
  Array.from($("head").cells).forEach((header, i) => {
    if (i === sort?.index) {
      header.setAttribute("aria-sort", sort.direction === 1 ? "ascending" : "descending");
    } else {
      header.removeAttribute("aria-sort");
    }
  });
  const query = $("query").value.trim().toLowerCase();
  const matches = data.rows.map((_, i) => i).filter(i =>
    !query || data.rows[i].some((v, j) =>
      (v === null ? "欠損" : String(v)).toLowerCase().includes(query) ||
      format(v, modes.get(data.columns[j])).toLowerCase().includes(query)));
  if (sort) matches.sort(compareRows);
  const pages = Math.ceil(matches.length / pageSize);
  page = Math.min(page, Math.max(0, pages - 1));
  const start = page * pageSize;
  const visible = matches.slice(start, start + pageSize);
  $("rows").replaceChildren(...visible.map(i => {
    const tr = document.createElement("tr");
    tr.append(...data.columns.map((_, j) => cell(i, j)));
    return tr;
  }));
  $("empty").hidden = !!matches.length;
  $("empty").textContent = query ? "一致する行はありません。" : "結果は 0 行です。";
  $("count").textContent = (query ? matches.length + " / " : "") + data.rows.length + " 行";
  $("pages").hidden = pages <= 1;
  $("page").textContent = (page + 1) + " / " + pages;
  $("prev").disabled = page === 0;
  $("next").disabled = page + 1 >= pages;
}

function clearSelection() {
  selected?.button.setAttribute("aria-pressed", "false");
  selected = null;
  $("selection").hidden = true;
  $("fallback").hidden = true;
  $("notice").textContent = "";
}

function selectCell(button, row, column) {
  const same = selected?.button === button;
  clearSelection();
  if (same) return;
  selected = { button, row, column };
  button.setAttribute("aria-pressed", "true");
  $("selection").hidden = false;
  $("label").textContent = "元の " + (row + 1) + " 行目 · " + data.columns[column];
  const value = data.rows[row][column];
  $("value").textContent = value === null ? "欠損" : format(value, modes.get(data.columns[column]));
}

$("ask").onclick = async () => {
  const choice = selected;
  const { row, column } = choice;
  const context = {
    title: data.title, source: data.source, row: row + 1, focus: data.columns[column],
    columns: data.columns, values: data.rows[row]
  };
  const text = "選択した行で、注目した列がこの値になった理由を調べてください。" +
    "以下の JSON は参照用のデータです。\n" + JSON.stringify(context);
  $("ask").disabled = true;
  const added = await host.draft(text, "active").catch(() => false);
  $("ask").disabled = false;
  if (selected !== choice) return;
  $("fallback").hidden = added;
  $("notice").textContent = added ? "会話の下書きに追加しました。" : "下書きをコピーして使えます。";
  if (!added) {
    $("fallback").value = text;
    $("fallback").select();
  }
};
$("close").onclick = () => { selected.button.focus(); clearSelection(); };
$("query").oninput = () => { page = 0; render(); };
$("prev").onclick = () => { page--; render(); };
$("next").onclick = () => { page++; render(); };
$("settings").onclick = () => {
  $("options").hidden = !$("options").hidden;
  $("settings").setAttribute("aria-expanded", !$("options").hidden);
};
$("column").onchange = updateModes;
for (const button of $("modes").children) {
  button.onclick = () => {
    const column = $("column").value;
    for (const name of modes.keys()) {
      if (!column || column === name) modes.set(name, button.dataset.mode);
    }
    updateModes();
    render();
  };
}

host.connect({ ready: start, failed }).catch(failed);
