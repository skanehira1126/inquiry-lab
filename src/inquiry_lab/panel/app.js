"use strict";

const $ = id => document.getElementById(id);
const sidebar = document.body.dataset.surface === "global";
const entrypoint = sidebar ? "show_library" : "show_panel";
const labels = {
  in_progress: "進行中", completed: "完了", stopped: "停止", blocked: "保留",
  Todo: "未着手", Active: "検証中", Fixed: "確定", Pruned: "見送り", Pending: "保留",
  Running: "実行中", Done: "完了", Blocked: "中断", linked: "参照", candidate: "採用候補", adopted: "採用"
};
let projects = [], analyses = [], project = null, current = null;
let view = "tree", selected = null;
const folded = new Set();
let timer, toastTimer, generation = 0;
const dateFormat = new Intl.DateTimeFormat("ja-JP", { timeStyle: "medium" });

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

function icon(id) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + id);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function action(label, fn, className = "secondary") {
  const button = element("button", className, label);
  button.onclick = fn;
  return button;
}

function badge(status) {
  const tag = element("span", "badge " + status, labels[status] || status);
  tag.title = status;
  return tag;
}

function empty(title, hint = "") {
  const box = element("div", "empty");
  box.append(icon("branch"), element("strong", "", title));
  if (hint) box.append(element("p", "", hint));
  return box;
}

function notify(message) {
  $("notice").textContent = message;
  $("notice").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("notice").hidden = true; }, 3500);
}

function failed(error) {
  $("sync").textContent = current ? "再試行待ち" : "更新停止";
  $("sync").className = "offline";
  $("error").hidden = false;
  $("error").textContent = error.message || "接続を確認してください。";
}

function synced() {
  $("error").hidden = true;
  $("sync").className = "live";
  $("sync").textContent = (current ? "同期中 " : "更新 ") + dateFormat.format(new Date());
}

function reset() {
  clearTimeout(timer);
  generation++;
  $("error").hidden = true;
  $("sync").className = "";
  $("sync").textContent = "読み込み中";
}

async function start(data, preferred) {
  reset();
  projects = data.projects;
  const selection = !sidebar && !preferred ? data.selection : null;
  const previous = project?.id;
  project = projects.find(p => p.id === (preferred || selection?.project)) || projects[0];
  if (project?.id !== previous) $("query").value = "";
  $("project").replaceChildren(...projects.map(p => new Option(p.name, p.id)));
  if (selection && selection.project === project?.id) {
    await openAnalysis(selection.workspace, selection.node);
  } else {
    await showLibrary();
  }
}

async function refreshProjects(preferred) {
  reset();
  const ticket = generation;
  try {
    const data = await host.tool(entrypoint);
    if (ticket === generation) await start(data, preferred);
  } catch (error) {
    if (ticket === generation) failed(error);
  }
}

async function showLibrary() {
  reset();
  current = null;
  analyses = [];
  document.title = sidebar ? "分析一覧 · Inquiry Lab" : "仮説ツリー · Inquiry Lab";
  $("analysis").hidden = true;
  $("library").hidden = false;
  $("picker").hidden = !project;
  $("list").replaceChildren();
  if (!project) {
    $("list").append(empty("登録されたプロジェクトはありません",
      sidebar ? "プロジェクトを登録して、分析フォルダを選んでください。" :
        "サイドバーの「分析一覧」でプロジェクトを登録し、この画面を更新してください。"));
    synced();
    return;
  }
  $("project").value = project.id;
  $("folder").textContent = project.directory;
  const ticket = generation;
  try {
    const data = await host.tool("list_analyses", { project: project.id });
    if (ticket !== generation) return;
    analyses = data.analyses;
    renderList();
    synced();
  } catch (error) {
    if (ticket === generation) failed(error);
  }
}

function renderList() {
  const list = $("list");
  list.replaceChildren();
  const term = $("query").value.toLowerCase().trim();
  for (const item of analyses) {
    if (![item.name, item.goal].some(text => text?.toLowerCase().includes(term))) continue;
    const card = action("", () => openAnalysis(item.name), "card");
    const head = element("div", "toolbar");
    head.append(element("code", "", item.name), item.status ? badge(item.status) : badge("未設定"));
    card.append(head, element("strong", "", item.goal || item.name));
    card.append(item.issue ? element("p", "hint", item.issue) : progress(item));
    list.append(card);
  }
  if (!list.children.length) {
    list.append(term ? empty("該当する分析がありません") :
      empty("分析がありません", "このフォルダの直下にある分析ワークスペースを表示します。"));
  }
}

function progress(item) {
  const box = element("div", "progress");
  const bar = element("progress");
  bar.max = item.studies || 1;
  bar.value = item.done;
  bar.setAttribute("aria-label", "調査の完了数");
  box.append(bar, element("span", "", "調査 " + item.done + " / " + item.studies + " 完了"));
  if (item.running) box.append(element("span", "running", "実行中 " + item.running));
  if (item.blocked) box.append(element("span", "blocked", "中断 " + item.blocked));
  return box;
}

async function openAnalysis(name, focus = null) {
  reset();
  selected = focus;
  view = "tree";
  folded.clear();
  current = { name };
  $("library").hidden = true;
  $("analysis").hidden = false;
  $("location").textContent = project.name + "  /  " + name;
  $("summary").replaceChildren();
  $("content").replaceChildren();
  document.title = name + " · Inquiry Lab";
  await refreshAnalysis();
}

function selectedWorkspace() {
  return { project: project.id, workspace: current.name };
}

async function refreshAnalysis() {
  clearTimeout(timer);
  if (!current || document.hidden) return;
  const ticket = ++generation;
  try {
    const data = await host.tool("get_analysis", {
      ...selectedWorkspace(), revision: current.revision || ""
    });
    if (ticket !== generation) return;
    if (data.name) {
      const firstLoad = !current.revision;
      current = data;
      if (current.nodes && !current.nodes.some(n => n.id === selected)) selected = null;
      renderSummary();
      renderView();
      if (firstLoad && selected != null) {
        $("content").querySelector(".selected")?.scrollIntoView({ block: "nearest" });
      }
    }
    synced();
  } catch (error) {
    if (ticket === generation) failed(error);
  } finally {
    if (ticket === generation) {
      timer = setTimeout(refreshAnalysis, $("error").hidden ? 2000 : 6000);
    }
  }
}

function renderSummary() {
  const box = $("summary");
  const heading = element("div", "heading");
  heading.append(element("h1", "", current.goal || current.name));
  if (current.status) heading.append(badge(current.status));
  box.replaceChildren(heading);
  if (current.core) box.append(progress(current));
  if (sidebar) {
    box.append(action("新しい会話で続ける", () => draft("この分析の現在地と根拠を確認して、続きから進めてください。"), "primary"));
  }
}

async function draft(instruction, node) {
  const folder = project.directory.replace(/[\\/]$/, "") + "/" + current.name;
  const focus = node ? " の " + node.id + "（" + nodeTitle(node) + "）" : "";
  const text = "Inquiry Lab の分析先「" + folder + "」" + focus + "について、" + instruction;
  try {
    if (await host.draft(text, sidebar ? "new" : "active")) {
      notify("下書きを作成しました。内容を確認してから送信してください。");
      return;
    }
  } catch { /* Leave an editable prompt even if the host cannot make a draft. */ }
  $("copy").value = text;
  $("fallback").showModal();
  $("copy").select();
}

function nodeTitle(node) {
  return node.hypothesis || node.question || node.goal || node.id;
}

function detail(box, title, text) {
  if (!text) return;
  box.append(element("h3", "", title), element("p", "prose", text));
}

function nodeDetails(node) {
  const box = element("div", "node-details");
  detail(box, "制約", node.constraints?.join("\n"));
  detail(box, "結果", node.result);
  if (node.type === "tree") {
    detail(box, "独立分析の出典", node.source_path);
    if (node.snapshot) {
      detail(box, "検証時に保存した結論", node.snapshot.evidence_items.map(e => e.id + "　" + e.finding).join("\n") || "知見の登録なし");
    }
    detail(box, "採用理由", node.adoption_reason);
  }
  for (const item of node.rechecks || []) {
    detail(box, "再検証 · " + [item.target_id, item.finding_id].filter(Boolean).join(" / "), item.conclusion);
  }
  for (const item of node.references || []) {
    if (current.documents.includes(item.content)) {
      box.append(element("h3", "", "参照 · " + item.id), documentLink(item.content));
    } else {
      detail(box, "参照 · " + item.id, item.content);
    }
  }
  const evidence = current.core.evidence_items.filter(e => e.node_ids.includes(node.id));
  for (const finding of evidence) detail(box, "知見 · " + finding.id, finding.finding);
  if (!box.children.length) box.append(element("p", "hint", "結果や根拠はまだ記録されていません。"));
  if (!sidebar) {
    const group = element("div", "actions");
    group.append(
      action("さらに調べる", () => draft("この枝をさらに調べてください。", node)),
      action("根拠を説明", () => draft("結果の根拠と限界を説明してください。", node))
    );
    box.append(group);
  }
  return box;
}

function treeView(box) {
  if (!current.core) {
    box.append(empty(current.issue, "分析先の tree.json を確認してください。"));
    return;
  }
  if (current.core.evidence_items.length) {
    const findings = element("details", "record");
    findings.dataset.record = "findings";
    findings.append(element("summary", "", "主な知見　" + current.core.evidence_items.length + " 件"));
    for (const item of current.core.evidence_items) {
      detail(findings, [item.id, ...item.node_ids].join(" · "), item.finding);
    }
    box.append(findings);
  }
  if (!current.nodes.length) {
    box.append(empty("仮説はまだ登録されていません"));
    return;
  }
  const children = new Map();
  for (const node of current.nodes) {
    if (!children.has(node.parent)) children.set(node.parent, []);
    children.get(node.parent).push(node);
  }

  function branch(parent, depth) {
    const list = element("ul", depth ? "subtree" : "tree");
    for (const node of children.get(parent) || []) {
      const item = element("li", node.type);
      const row = element("div", "row");
      const isOpen = selected === node.id;
      if (isOpen) row.classList.add("selected");
      if (children.has(node.id)) {
        const toggle = action("", () => {
          if (folded.has(node.id)) folded.delete(node.id);
          else folded.add(node.id);
          renderView();
        }, "icon fold");
        toggle.append(icon("arrow"));
        toggle.setAttribute("aria-expanded", !folded.has(node.id));
        toggle.setAttribute("aria-label", node.id + " の子を開閉");
        row.append(toggle);
      } else {
        row.append(element("span", "leaf"));
      }
      const button = action("", () => {
        selected = isOpen ? null : node.id;
        renderView();
      }, "node");
      button.dataset.node = node.id;
      button.setAttribute("aria-expanded", isOpen);
      button.append(element("code", "", node.id), element("span", "", nodeTitle(node)), badge(node.status));
      row.append(button);
      item.append(row);
      if (isOpen) item.append(nodeDetails(node));
      if (children.has(node.id) && !folded.has(node.id)) item.append(branch(node.id, depth + 1));
      list.append(item);
    }
    return list;
  }
  box.append(branch(current.core.id, 0));
}

function documentLink(path) {
  const button = action("", async () => {
    $("doc-title").textContent = path;
    $("document").textContent = "読み込み中";
    $("reader").showModal();
    try {
      const response = await host.tool("get_document", { ...selectedWorkspace(), document: path });
      if ($("doc-title").textContent === path) $("document").textContent = response.text;
    } catch (error) {
      if ($("doc-title").textContent === path) $("document").textContent = error.message;
    }
  }, "document");
  button.append(icon("file"), element("span", "", path), icon("arrow"));
  return button;
}

function historyView(box) {
  if (!current.history.length) box.append(empty("履歴はまだありません"));
  for (const entry of current.history) {
    const row = element("details", "record");
    row.dataset.record = entry.sequence;
    const head = element("summary");
    head.append(element("code", "", "#" + entry.sequence),
      element("span", "", entry.issue || entry.title || entry.run_id || "判断の記録"));
    row.append(head);
    detail(row, "概要", entry.summary);
    if (entry.run_id) detail(row, "試行", entry.run_id);
    if (entry.base_run) detail(row, "元の試行", "#" + entry.base_run);
    if (entry.depends_on?.length) detail(row, "依存元", "#" + entry.depends_on.join("、#"));
    const fields = { hypothesis: "仮説", verification: "検証", results: "結果", discussion: "考察", decision: "判断", reason: "理由" };
    for (const [key, label] of Object.entries(fields)) detail(row, label, entry[key]?.join("\n"));
    detail(row, "現在地", entry.current_state);
    for (const ref of entry.references || []) {
      if (current.documents.includes(ref.target)) row.append(documentLink(ref.target));
      else detail(row, ref.label, ref.target);
    }
    box.append(row);
  }
}

function renderView() {
  if (!current?.revision) return;
  for (const tab of document.querySelectorAll("[data-view]")) {
    tab.setAttribute("aria-pressed", tab.dataset.view === view);
  }
  const box = $("content");
  const expanded = new Set([...box.querySelectorAll("details[open]")].map(el => el.dataset.record));
  const focused = document.activeElement;
  const focusNode = focused.closest(".row")?.querySelector(".node").dataset.node;
  box.replaceChildren();
  if (view === "tree") treeView(box);
  if (view === "history") historyView(box);
  if (view === "runs") {
    if (!current.runs.length) box.append(empty("試行はまだありません"));
    for (const id of current.runs) {
      const path = "runs/" + id + "/result.md";
      box.append(current.documents.includes(path) ? documentLink(path) :
        element("p", "hint", "run-" + id + " · 結果ファイルなし"));
    }
  }
  if (view === "report") {
    box.append(current.documents.includes("output.md") ? documentLink("output.md") : empty("レポートはまだありません"));
  }
  for (const row of box.querySelectorAll("details")) row.open = expanded.has(row.dataset.record);
  if (focusNode != null) {
    const row = [...box.querySelectorAll(".node")].find(el => el.dataset.node === focusNode)?.parentElement;
    row?.querySelector(focused.matches(".fold") ? ".fold" : ".node")?.focus({ preventScroll: true });
  }
}

$("project").onchange = () => {
  project = projects.find(p => p.id === $("project").value);
  $("query").value = "";
  showLibrary();
};
$("query").oninput = renderList;
$("back").onclick = () => refreshProjects(project.id);
$("refresh").onclick = () => current ? refreshAnalysis() : refreshProjects(project?.id);
for (const tab of document.querySelectorAll("[data-view]")) {
  tab.onclick = () => { view = tab.dataset.view; renderView(); };
}
for (const button of document.querySelectorAll(".close")) {
  button.onclick = () => button.closest("dialog").close();
}

if (sidebar) {
  $("add").onclick = () => {
    $("form-error").hidden = true;
    $("register").reset();
    $("registration").showModal();
  };
  // MCP Apps can run without the iframe's allow-forms permission.
  $("register").onkeydown = event => {
    if (event.key === "Enter" && !event.isComposing && event.target.matches("input")) {
      event.preventDefault();
      $("save").click();
    }
  };
  $("save").onclick = async () => {
    if (!$("register").reportValidity()) return;
    const button = $("save");
    button.disabled = true;
    try {
      const args = Object.fromEntries(new FormData($("register")));
      const result = await host.tool("add_project", args);
      $("registration").close();
      await refreshProjects(result.project.id);
    } catch (error) {
      $("form-error").textContent = error.message;
      $("form-error").hidden = false;
    } finally {
      button.disabled = false;
    }
  };
  $("remove").onclick = () => {
    $("remove-name").textContent = project.name + " · " + project.directory;
    $("confirm").showModal();
  };
  $("forget").onclick = async () => {
    $("forget").disabled = true;
    try {
      await host.tool("remove_project", { project: project.id });
      $("confirm").close();
      await refreshProjects();
    } catch (error) {
      $("confirm").close();
      failed(error);
    } finally {
      $("forget").disabled = false;
    }
  };
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) clearTimeout(timer);
  else if (current) refreshAnalysis();
  else if (projects.length === 0) refreshProjects();
});

host.connect({ ready: data => start(data), failed, teardown: reset }).catch(failed);
