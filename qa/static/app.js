"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const pages = {
  overview: ["上线评审", "MULTILINGUAL QA"],
  inspect: ["图稿质检", "02　/　INSPECTION"],
  align: ["人机对齐", "03　/　ALIGNMENT"],
  appeals: ["申诉仲裁", "04　/　APPEALS"],
  acceptance: ["交付验收", "05　/　ACCEPTANCE"],
};
const navIcons = {
  overview: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  inspect: "M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M16 8h.2",
  align: "M3 5h18v14H3zM12 5v14M3 12h18",
  appeals: "M20 14a3 3 0 0 1-3 3H9l-6 4V6a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3z M7 9h9m-9 4h5",
  acceptance: "M12 2l8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM8 11l3 3 5-6",
};
const navLabel = (k, title) =>
  `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${navIcons[k]}"/></svg>${esc(title)}`;
const s = {
  page: "overview",
  scope: "weekly",
  lang: "",
  batch: "",
  model: "B",
  tab: "",
  q: "",
  n: 0,
  group: "languages",
};
const display = { Q: "Q 通过", UQ: "UQ 拒绝", MR: "MR 转人工", timeout: "超时", pending: "未执行" };
const appealNames = { none: "未申诉", pending: "待仲裁", upheld: "已支持申诉", denied: "已驳回申诉" };
const inspectNames = { open: "未送验", submitted: "待验收", returned: "退回", accepted: "通过" };
const pairs = ["QQ", "UQQ", "QUQ", "UQUQ"];
let data,
  summary,
  timer,
  serial = 0;
const pct = (a, b) => (b ? ((100 * a) / b).toFixed(1) + "%" : "—");
const frac = (a, b) => a + " / " + b;
const btn = (op, label, cls = "", value = "", extra = "") =>
  `<button data-op="${op}" class="${cls}" data-key="${esc(value)}" ${extra}>${label}</button>`;
const tag = (label, cls = "") => `<span class="badge ${cls}">${esc(label)}</span>`;
const pill = (v) =>
  tag(
    display[v] || "待人审",
    v === "Q" ? "good" : v === "UQ" ? "bad" : v === "MR" || v === "timeout" ? "warn" : "",
  );
const status = (k) =>
  tag(
    data.labels[k],
    {
      accepted: "good",
      revise: "bad",
      returned: "bad",
      ruling: "warn",
      dispute: "warn",
      ready: "good",
      submitted: "violet",
      review: "violet",
    }[k],
  );
const link = (op, title, key) => btn(op, esc(title), "link", key);
const track = (n, total, c = "") =>
  `<span class="track ${c}"><i style="width:${total ? (n * 100) / total : 0}%"></i></span>`;
const params = () => new URLSearchParams({ scope: s.scope, lang: s.lang, batch: s.batch });
const csv = (kind, label, initial = false) =>
  `<a class="button" download href="/api/export?kind=${kind}&amp;snapshot=${initial ? "initial" : "current"}&amp;${esc(params())}">↓　${label}</a>`;

function flash(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 3700);
}
async function request(path, payload) {
  let r;
  try {
    r = await fetch(
      "/api/" + path,
      payload
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-QA": "1" },
            body: JSON.stringify(payload),
          }
        : {},
    );
  } catch {
    throw Error("连接失败，请确认本机服务仍在运行。");
  }
  const value = await r.json();
  if (!r.ok) {
    const ex = Error(value.error || "操作失败。");
    ex.status = r.status;
    throw ex;
  }
  return value;
}
async function loadData() {
  const number = ++serial;
  try {
    const next = await request("view?compare=1&" + params());
    if (number !== serial) return;
    data = next;
    summary = next.summary;
    render();
  } catch (err) {
    if (number === serial) $("content").textContent = err.message;
  }
}
function select(field, name, keys, values = {}) {
  return `<select data-filter="${field}" aria-label="${name}"><option value="">全部${name}</option>${keys.map((k) => `<option ${k === s[field] ? "selected" : ""} value="${esc(k)}">${esc(Object.hasOwn(values, k) ? values[k] : k)}</option>`).join("")}</select>`;
}
function tabs(op, selected, labels, cls = "tabs") {
  return `<div class="${cls}">${Object.entries(labels)
    .map(([k, v]) =>
      btn(op, esc(v), k === selected ? "chosen" : "", k, `aria-pressed="${k === selected}"`),
    )
    .join("")}</div>`;
}
function table(headers, rows) {
  return `<div class="wrap"><table><thead><tr>${headers.map((x) => "<th>" + x + "</th>").join("")}</tr></thead><tbody>${rows.map((row) => "<tr>" + row.map((x) => "<td>" + x + "</td>").join("") + "</tr>").join("")}</tbody></table>${rows.length ? "" : '<p class="empty">没有匹配的记录。可以切换状态或清空筛选。</p>'}</div>`;
}
function stat(label, value, desc, filter = null, cls = "") {
  const inner = `<div class="bar">${label}${filter !== null ? '<span class="arr">↗</span>' : ""}</div><div class="val">${value}</div><small>${desc}</small>`;
  return filter === null
    ? `<div class="stat ${cls}">${inner}</div>`
    : btn("stat", inner, "stat " + cls, filter);
}
function metrics() {
  const m = summary.models[s.model];
  return (
    '<div class="kpis">' +
    stat(
      "独立返回率",
      pct(m.returned, summary.eligible),
      frac(m.returned, summary.eligible) + " 张有素材 · 含转人工",
      "valid",
    ) +
    stat(
      "人机一致率",
      pct(m.aligned, m.paired),
      frac(m.aligned, m.paired) + " 张有效配对",
      "aligned",
      "hit",
    ) +
    stat("误杀率", pct(m.overkill, m.uq), frac(m.overkill, m.uq) + " 张模型拒绝", "UQQ") +
    stat("漏放率", pct(m.leakage, m.q), frac(m.leakage, m.q) + " 张模型通过", "QUQ") +
    "</div>"
  );
}
function matrix() {
  const m = summary.models[s.model];
  function cell(k, cls) {
    const n = m.counts[k];
    return btn("stat", `<b>${n}</b><span>${data.results[k]} ↗</span>`, cls, k, n ? "" : "disabled");
  }
  return `<section class="card"><div class="bar"><h2>人机判定矩阵</h2>${tag(s.model + " · " + m.paired + " 张配对", "violet")}</div>
 <div class="matrix"><small>单位 · 张</small><small>人工通过 Q</small><small>人工拒绝 UQ</small><small>模型 Q</small>${cell("QQ", "good")}${cell("QUQ", "bad")}<small>模型 UQ</small>${cell("UQQ", "warn")}${cell("UQUQ", "good")}</div>
 <div class="sub">点击格子查看图稿。误杀与漏放分别以各自行的合计为分母。</div></section>`;
}
function common() {
  const c = summary.common;
  const row = (label, k, cls) =>
    `<b>${label}</b>${track(c[k], c.n, cls)}<div><strong>${pct(c[k], c.n)}</strong><small>${frac(c[k], c.n)} 张</small></div>`;
  return `<section class="card"><div class="bar"><h2>共同样本一致率</h2>${tag("同版交集 · " + c.n + " 张")}</div>
 <div class="compare">${row("A　基准", "a", "gray")}${row("B　候选", "b", "")}</div><div class="split"></div>
 <div class="bar"><div class="stack">${link("stat", "B 改善 " + c.gain + " 张", "gain")}${link("stat", "B 退步 " + c.loss + " 张", "loss")}</div>${link("stat", "查看共同样本 →", "common")}</div>
 <small class="sub">只比较两版都能与同一份人审配对的图稿。</small></section>`;
}
const advice = { hold: "暂缓全量上线", sample: "扩大抽检", pilot: "分语种试点" };

function decisionSummary(review) {
  const c = review.common;
  return `<span>同版交集</span>　A ${c.a}/${c.n}　B ${c.b}/${c.n} · ${pct(c.b,c.n)}
    · <span>退步图稿</span> ${c.loss} · <span>漏放</span> ${review.leaks}`;
}

function pilotReadiness(r) {
  const reasons = { batch: "切回全部批次", regular: "需常规抽检", sample: "共同样本不足",
    positive: "缺少人审通过例", challenge: "缺少关键错译拒绝例", regression: "有退步",
    false_pass: "有漏放", false_reject: "有误杀" };
  const lines = Object.entries(r.blocked).map(([lang, blockers]) => {
    const c = r.by_language[lang];
    const why = blockers.length ? blockers.map(k => '<span>'+reasons[k]+'</span>').join(' · ') : '<strong>可提名影子试点</strong>';
    return `<p><b>${esc(lang.toUpperCase())} · ${c.b}/${c.n}</b>　${why}</p>`;
  }).join("");
  return `<details ${Object.keys(r.blocked).length === 1 ? "open" : ""}><summary>${r.pilots.length ? "核对试点资格" : "暂不提名，建议扩大抽检"}</summary>
    <small>按语种检查常规抽检全部批次，至少 5 张同版共同样本，覆盖人审通过与关键错译拒绝。不得有退步、漏放或误杀。</small>
    ${lines}<small>仅限人工复核的影子试点。未配对图稿单独处理。</small></details>`;
}

function decisionPanel() {
  const r = data.release;
  const risks = Object.entries(r.by_language).filter(([, c]) => c.loss);
  const needsReview = Object.entries(r.missing).filter(([, n]) => n)
    .map(([lang, n]) => esc(lang.toUpperCase()) + " × " + n).join(" · ");
  const losses = r.losses.slice(0, 4).map(ref =>
    btn("open", esc(ref.id + " / " + ref.image) + " · " + esc(data.results[ref.code]) + " ↗", "link",
      ref.id, `data-image="${esc(ref.image)}"`)).join(" ");
  const history = data.decisions.map(note => {
    const ev = note.evidence;
    return `<article class="event"><strong>${advice[note.decision]} ${esc(note.pilot.toUpperCase())}</strong>
      <small>${esc(new Date(note.at).toLocaleString())} · <span>${note.outdated ? "此后样本记录有变化" : "与当前版本一致"}</span></small>
      <p translate="no">${esc(note.reason)}</p>
      <small>${decisionSummary(ev)}</small>
      <small translate="no">${ev.losses.map(i => esc(i.id + "/" + i.image + " v" + i.version)).join(" · ")}</small></article>`;
  }).join("");
  return `<section class="card decision" id="decision" tabindex="-1">
    <div class="bar"><h2>模型 B 发布决策</h2>
    <div class="tools">${data.decisions.length ? tag(advice[data.decisions[0].decision], data.decisions[0].outdated ? "warn" : "violet") : ""}
    ${btn("decide", "记录决策", "primary")}</div></div>
    <div class="decision-body"><div><strong>${decisionSummary(r)}</strong>
      ${summary.common.n !== data.initial.common.n ? `<p class="scope-shift"><span>样本交集有变化</span> · ${data.initial.common.n} → ${r.common.n} <span>不能由此判定模型提升。</span></p>` : ""}
      ${r.empty.length ? `<p><span>暂无共同样本</span> · ${esc(r.empty.join(", ").toUpperCase())}</p>` : ""}
      ${needsReview ? `<p><span>缺同版人审</span> · ${needsReview}</p>` : ""}</div>
      <div>${risks.map(([lang,c]) => `<strong>${esc(lang.toUpperCase())} · A ${c.a}/${c.n} → B ${c.b}/${c.n}</strong>`).join(" ")}
      ${losses ? `<div class="stack">${losses} ${r.losses.length>4 ? link("stat","查看全部退步","loss") : ""}</div>` : ""}
      <small>先核查退步和未配对图稿。小样本无法代表整个语种。</small></div></div>
    ${pilotReadiness(r)}
    ${history ? `<details><summary><span>本范围的决策记录</span> · ${data.decisions.length}
      ${data.decisions[0].outdated ? "<span>此后样本记录有变化</span>" : ""}</summary>${history}</details>` : ""}
  </section>`;
}
function grouped() {
  const lang = s.group === "languages";
  const rows = summary[s.group].map((g) => {
    const m = g.models[s.model],
      c = g.common;
    const metric = (n, total) => pct(n, total) + "<small>" + frac(n, total) + "</small>";
    return [
      link("drill", lang ? data.languages[g.name] + " · " + g.name.toUpperCase() : g.name, g.name),
      g.total,
      frac(m.returned, g.eligible) + track(m.returned, g.eligible),
      m.paired,
      metric(m.aligned, m.paired),
      metric(m.overkill, m.uq),
      metric(m.leakage, m.q),
      c.n
        ? pct(c.a, c.n) + " → " + pct(c.b, c.n) + "<small>共 " + c.n + " 张</small>"
        : tag("无共同样本", "warn"),
    ];
  });
  return `<section class="card"><div class="bar"><h2>${lang ? "语种" : "批次"}表现</h2>${tabs("group", s.group, { languages: "按语种", batches: "按批次" })}</div>${table([lang ? "语种 ↘" : "批次 ↘", "图稿", "独立返回 / 有素材", "已配对", "一致率", "误杀率", "漏放率", "共同样本 A → B"], rows)}<p class="sub">点组名查看该组图稿。横线表示分母为零。各抽样范围单独统计。</p></section>`;
}
function snapshot() {
  if (!data.changed || !data.initial) return "";
  const rows = [
    ["入库时", data.initial],
    ["当前", summary],
  ].map(([label, g]) => {
    const m = g.models[s.model],
      ratio = (x, y) => pct(x, y) + "　" + frac(x, y);
    return [
      label,
      ratio(m.returned, g.eligible),
      ratio(m.aligned, m.paired),
      ratio(m.overkill, m.uq),
      ratio(m.leakage, m.q),
    ];
  });
  return `<details class="card" open><summary>入库与当前 · ${s.model}　${data.changed} 单有操作，${data.revised} 张图稿已换版</summary>${table(["快照", "独立返回", "人机一致", "误杀", "漏放"], rows)}
 <p class="sub">按当前任务范围分别读取入库与最新版本。补跑、补判、换稿都会改变统计，差值不能直接归因于模型升级。</p></details>`;
}
function retryItems(lang = "") {
  return data.tasks
    .filter((t) => (!lang || t.lang === lang) && t.retries[s.model].length)
    .map((t) => ({ id: t.id, rev: t.rev, images: t.retries[s.model] }));
}
function retryButton() {
  const n = retryItems().reduce((total, row) => total + row.images.length, 0);
  return n ? btn("retry", "批量补跑 " + s.model + " · " + n + " 张", "") : "";
}
// The language preview is independent of the workspace filters. Only the
// explicit drill-down narrows the whole sample or changes CSV exports.
const resumeSpanish = $("demo-setup") && new URLSearchParams(location.search).get("scenario") === "es-retry";
let coverage = [], selectedLanguage = resumeSpanish ? "es" : "", selectedIndex = -1;
const signal = {
  agree: ["✓", "一致"],
  different: ["×", "分歧"],
  timeout: ["!", "超时"],
  other: ["–", "其他未配对"],
};
function resultKind(code) {
  if (code === "timeout") return "timeout";
  if (code === "QQ" || code === "UQUQ") return "agree";
  return pairs.includes(code) ? "different" : "other";
}
function prepareCoverage() {
  const groups = new Map(summary.languages.map((g) => [g.name, []]));
  for (const task of data.tasks) {
    for (const image of task.images) {
      groups.get(task.lang).push({ task, image, kind: resultKind(image.codes[s.model]) });
    }
  }
  coverage = summary.languages.map((g) => ({
    lang: g.name,
    signs: groups.get(g.name),
    model: g.models[s.model],
  }));
  if (!coverage.some((row) => row.lang === selectedLanguage)) {
    const focus = coverage.find((row) => !row.model.paired) ||
      coverage.find((row) => row.model.counts.timeout) ||
      coverage.find((row) => row.model.overkill + row.model.leakage) || coverage[0];
    selectedLanguage = focus.lang;
    selectedIndex = -1;
  }
}
function coveragePanel() {
  const active = coverage.find((row) => row.lang === selectedLanguage);
  const size = Math.min(8, Math.max(...coverage.map((row) => row.signs.length)));
  const paired = coverage.filter((row) => row.model.paired).length;
  // Prefer a missing result or disagreement when entering a new language.
  if (!active.signs[selectedIndex]) {
    selectedIndex = Math.max(0, active.signs.findIndex((item) => item.kind !== "agree"));
  }
  const rows = coverage.map(({ lang, signs, model }) => {
    const chosen = lang === selectedLanguage;
    const start = chosen ? Math.floor(selectedIndex / size) * size : 0;
    const tiles = signs.slice(start, start + size).map(({ task, image, kind }, i) => {
      const index = start + i;
      const current = chosen && selectedIndex === index;
      const title = esc([lang.toUpperCase(), task.id + " / " + image.id, data.results[image.codes[s.model]]].join(" · "));
      return btn("tile", signal[kind][0], "tile " + kind, lang,
        `data-index="${index}" tabindex="${current ? 0 : -1}" aria-pressed="${current}" aria-label="${title}" title="${title}"`);
    });
    return `<div class="language-line${chosen ? " selected" : ""}">
      ${btn("preview", `<b>${esc(lang.toUpperCase())}</b><span>${esc(data.languages[lang])}</span>`, "language-name", lang,
        `aria-pressed="${chosen}" aria-controls="sign-preview"`)}
      <div class="tiles" style="--slots:${size}">${tiles.join("")}</div>
      <span class="pair-count">${frac(model.paired, signs.length)}</span>
    </div>`;
  });
  const legend = Object.entries(signal).map(([cls, [mark, label]]) =>
    `<span><i aria-hidden="true" class="${cls}">${mark}</i>${label}</span>`).join("");
  return `<section class="release" aria-label="上线评审">
    <div class="coverage">
      <div class="bar"><h2>语种覆盖</h2><span class="coverage-count"><b>${frac(paired, coverage.length)}</b> <span>语种有可比样本</span></span></div>
      <div class="coverage-key"><span>语种</span><span>${coverage.some((row) => row.signs.length > size) ? "每页最多八张" : "每格一张图稿"} · ${s.model}</span><span>配对 / 总数</span></div>
      ${rows.join("")}
      <div class="legend">${legend}</div>
    </div>
    ${signPreview(active)}
  </section>`;
}
function signPreview({ lang, signs, model }) {
  const { task, image } = signs[selectedIndex];
  const pending = retryItems(lang).reduce((sum, item) => sum + item.images.length, 0);
  const missing = signs.length - model.paired;
  const title = model.counts.timeout
    ? tag("运行超时 · " + model.counts.timeout, "bad")
    : missing ? tag("未配对 · " + missing, "warn") : tag("已配对 · " + model.paired, "good");
  const open = btn("open", "核对图稿", pending ? "" : "primary", task.id, `data-image="${esc(image.id)}"`);
  const retry = pending ? btn("retryLanguage", "补跑 " + s.model + " · " + pending + " 张", "primary", lang) : "";
  return `<div id="sign-preview">
    <div class="bar"><h2>${esc(data.languages[lang])}</h2>${title}
      <div class="sign-nav">${btn("step", "‹", "", "-1", 'aria-label="上一张图稿"')}<span>${frac(selectedIndex + 1, signs.length)}</span>${btn("step", "›", "", "1", 'aria-label="下一张图稿"')}</div>
    </div>
    <div class="sample" aria-live="polite" aria-atomic="true">
      <div class="bar"><strong translate="no">${esc(task.id)} / ${esc(image.id)} · v${image.version}</strong>
        <span>${esc(data.results[image.codes[s.model]])}</span></div>
      <div class="translation"><b>ZH</b><p lang="zh-CN" translate="no" dir="auto">${esc(image.source)}</p></div>
      <div class="translation"><b>${esc(lang.toUpperCase())}</b><p lang="${esc(lang)}" dir="auto" ${image.target ? 'translate="no"' : ""}>${esc(image.target || "缺少成稿")}</p></div>
    </div>
    <div class="bar sample-actions">${link("languageSigns", "全部图稿 →", lang)}<div class="tools">${open}${retry}</div></div>
  </div>`;
}
function previewLanguage(lang, index, focus) {
  selectedLanguage = lang;
  selectedIndex = index;
  $("coverage").innerHTML = coveragePanel();
  const selected = $("coverage").querySelector(focus);
  selected?.focus({ preventScroll: true });
  selected?.scrollIntoView({ block: "nearest" });
}
function moveSign(delta, focus) {
  const n = coverage.find((row) => row.lang === selectedLanguage).signs.length;
  previewLanguage(selectedLanguage, (selectedIndex + delta + n) % n, focus);
}
// Only the selected sign is a tab stop. The arrow keys stay within the sample.
document.addEventListener("keydown", (event) => {
  if (event.target.dataset?.op !== "tile" || event.altKey || event.metaKey || event.ctrlKey) return;
  const focus = '.tile[aria-pressed="true"]';
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    event.preventDefault();
    moveSign(event.key === "ArrowLeft" ? -1 : 1, focus);
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const current = coverage.findIndex((row) => row.lang === selectedLanguage);
    const delta = event.key === "ArrowDown" ? 1 : -1;
    const next = coverage[(current + delta + coverage.length) % coverage.length];
    previewLanguage(next.lang, Math.min(selectedIndex, next.signs.length - 1), focus);
  }
});

function exceptions() {
  const counts = summary.models[s.model].counts;
  return `<section class="card"><div class="bar"><h2>未配对原因</h2><div class="tools"><small>逐图归入一个首要原因</small>${retryButton()}</div></div><div class="chips">${Object.keys(
    counts,
  )
    .filter((k) => !pairs.includes(k))
    .map((k) =>
      btn(
        "stat",
        data.results[k] + "　" + counts[k],
        s.tab === k ? "active" : "",
        k,
        counts[k] ? "" : "disabled",
      ),
    )
    .join("")}</div></section>`;
}
function workStats() {
  const a = data.stages,
    r = data.rulings,
    o = data.outcomes;
  const v = (key) => a[key] || 0;
  const kpi = (label, k, desc) => stat(label, v(k), desc, k);
  if (s.page === "appeals") {
    const yes = r.upheld || 0,
      no = r.denied || 0;
    return (
      stat("可发起申诉", data.tasks.filter((t) => t.can_appeal).length, "B 拒绝或转人工 · 单", "can") +
      kpi("待仲裁", "ruling", "当前待裁决 · 单") +
      stat("已裁决", yes + no, "支持 " + yes + " 次 · 驳回 " + no + " 次") +
      stat("申诉通过率", pct(yes, yes + no), frac(yes, yes + no) + " 次已裁决", null, "hit")
    );
  }
  if (s.page === "acceptance") {
    const yes = o.accepted || 0,
      no = o.returned || 0;
    return (
      kpi("可送验", "ready", "当前全单已满足条件 · 单") +
      kpi("待验收", "submitted", "已送验未结论 · 单") +
      kpi("验收通过", "accepted", "已封存 · 单") +
      stat("历史验收通过率", pct(yes, yes + no), frac(yes, yes + no) + " 次已结验收", null, "hit")
    );
  }
  return (
    stat("图稿总量", summary.total, summary.tasks + " 单 · 有素材 " + summary.eligible + " 张", "") +
    stat(
      "同版人审覆盖",
      pct(summary.human_valid, summary.eligible),
      frac(summary.human_valid, summary.eligible) + " 张有素材",
      null,
      "hit",
    ) +
    kpi("待模型处理", "model", "缺独立、同版的 B 结果 · 单") +
    kpi("待人审", "review", "候选版已返回 · 单")
  );
}
const categories = {
  valid: "独立返回",
  paired: "有效配对",
  aligned: "人机一致",
  error: "误杀与漏放",
  unpaired: "未配对",
  common: "两版均配对",
  gain: "B 改善",
  loss: "B 退步",
};
function matches(im, key) {
  const k = im.codes[s.model],
    paired = pairs.includes(k);
  switch (key) {
    case "":
      return true;
    case "valid":
      return paired || ["MR", "no_human", "human_version"].includes(k);
    case "paired":
      return paired;
    case "aligned":
      return k === "QQ" || k === "UQUQ";
    case "error":
      return k === "UQQ" || k === "QUQ";
    case "unpaired":
      return !paired;
    case "common":
      return pairs.includes(im.codes.A) && pairs.includes(im.codes.B);
    case "gain":
    case "loss":
      return im.delta === key;
    default:
      return k === key;
  }
}
function list() {
  const align = s.page === "align",
    ap = s.page === "appeals",
    ac = s.page === "acceptance";
  const dict = align
    ? { "": "全部图稿", ...categories, ...data.results }
    : ap
      ? { "": "全部任务", can: "可申诉", ruling: "待仲裁", upheld: "曾支持", denied: "曾驳回" }
      : ac
        ? {
            "": "全部任务",
            ready: "可送验",
            submitted: "待验收",
            accepted: "已验收",
            returned: "验收退回",
            prior: "曾退回",
          }
        : { "": "全部任务", ...data.labels };
  const visible = align
    ? ["", "paired", "UQQ", "QUQ", "unpaired", "common", "gain", "loss"]
    : Object.keys(dict);
  if (!visible.includes(s.tab)) visible.push(s.tab);
  return `<section class="card" id="list"><div class="bar"><h2>${align ? "逐图追溯" : ap ? "申诉记录" : ac ? "验收台账" : "任务队列"}</h2>
 <input id="find" type="search" aria-label="搜索" placeholder="搜索编号、原文或译文" value="${esc(s.q)}"></div>
 <div class="chips">${visible.map((key) => btn("tab", esc(dict[key]), key === s.tab ? "active" : "", key)).join("")}</div><div id="rows"></div></section>`;
}
function rows() {
  const align = s.page === "align",
    ap = s.page === "appeals",
    ac = s.page === "acceptance";
  const search = s.q.trim().toLowerCase(),
    items = [];
  for (const t of data.tasks) {
    const find = (im) =>
      [t.id, t.batch, t.lang, data.languages[t.lang], t.topic, im.id, im.source, im.target, im.tag]
        .join(" ")
        .toLowerCase()
        .includes(search);
    if (align) {
      for (const im of t.images) if (matches(im, s.tab) && find(im)) items.push([t, im]);
    } else if (
      t.images.some(find) &&
      (!s.tab ||
        t.stage === s.tab ||
        (s.tab === "can" && t.can_appeal) ||
        (["upheld", "denied"].includes(s.tab) && t.appeals.some((x) => x.state === s.tab)) ||
        (s.tab === "prior" && t.inspections.some((x) => x.state === "returned")))
    )
      items.push([t, null]);
  }
  const size = 10,
    max = Math.max(0, Math.ceil(items.length / size) - 1);
  s.n = Math.min(max, Math.max(s.n, 0));
  const heads = align
    ? ["图稿 / 版本", "原文 / 当前译文", "A 基准", "B 候选", "人工", "判定 · " + s.model, "操作"]
    : [
        "任务 / 批次",
        "语种 / 图稿",
        ap ? "争议图稿" : ac ? "当前轮次" : "候选版 B",
        ap ? "最近申诉" : ac ? "最近验收" : "人工",
        "任务状态",
        "操作",
      ];
  const values = items.slice(s.n * size, s.n * size + size).map(([t, im]) => {
    const open = (title) => btn("open", esc(title), "link", t.id, `data-image="${esc(im?.id)}"`);
    if (im) {
      const k = im.codes[s.model];
      return [
        open(t.id + " / " + im.id) +
          "<small>" +
          esc(data.languages[t.lang]) +
          " · v" +
          im.version +
          "</small>",
        `<div class="crop" translate="no" title="${esc(im.source)}">${esc(im.source)}</div><small class="crop" ${im.target ? 'translate="no"' : ""} title="${esc(im.target)}">${esc(im.target || "缺素材")}</small>`,
        pill(im.A),
        pill(im.B),
        pill(im.human),
        tag(
          data.results[k],
          k === "QUQ" ? "bad" : k === "UQQ" ? "warn" : pairs.includes(k) ? "good" : "",
        ) + (im.delta ? "<small>" + categories[im.delta] + "</small>" : ""),
        open("核对 →"),
      ];
    }
    const images = t.images,
      issue = t.appeals.at(-1),
      last = t.inspections.at(-1);
    const votes = (k) =>
      images
        .slice(0, 3)
        .map((i) => pill(i[k]))
        .join(" ") + (images.length > 3 ? " …" : "");
    return [
      open(t.id) + "<small>" + esc(t.batch) + "</small>",
      esc(data.languages[t.lang]) +
        " · " +
        images.length +
        ' 张<small class="crop">' +
        esc(t.topic) +
        "</small>",
      ap
        ? issue
          ? issue.images.map((i) => esc(i.id) + "@v" + i.version).join("、")
          : "—"
        : ac
          ? "第 " + t.round + " 轮"
          : votes("B"),
      ap
        ? issue
          ? appealNames[issue.state] + "<small>累计 " + t.appeals.length + " 次</small>"
          : "—"
        : ac
          ? last
            ? inspectNames[last.state] + "<small>累计 " + t.inspections.length + " 次</small>"
            : "—"
          : votes("human"),
      status(t.stage),
      open(t.stage === "accepted" ? "查看 →" : "处理 →"),
    ];
  });
  $("rows").innerHTML =
    table(heads, values) +
    `<div class="bar pager"><small>共 ${items.length} ${align ? "张" : "单"} · 搜索和状态只筛本表</small><div class="tools">${btn("prev", "上一页", "", "", s.n === 0 ? "disabled" : "")}${s.n + 1} / ${max + 1}${btn("next", "下一页", "", "", s.n === max ? "disabled" : "")}</div></div>`;
}
function render() {
  const p = s.page,
    stats = ["overview", "align"].includes(p);
  $("crumb").textContent = pages[p][1];
  $("title").textContent = pages[p][0];
  $("db").textContent = data.demos.length ? "本机 · 含模拟数据" : "本机工作区";
  $("nav").innerHTML = Object.entries(pages)
    .map(([k, v]) => btn("go", navLabel(k, k === "overview" ? "评测总览" : v[0]), "", k, `aria-current="${k === p}"`))
    .join("");
  $("filters").innerHTML =
    tabs("scope", s.scope, data.scopes, "scope") +
    select("lang", "语种", data.options.lang, data.languages) +
    select("batch", "批次", data.options.batch) +
    btn("reset", "清空筛选", "quiet") +
    `<div class="tools"><small>${summary.tasks} 单 · ${summary.total} 张</small>${stats ? tabs("model", s.model, { A: "A 基准", B: "B 候选" }) : tag("交付依据 · B")}</div>`;
  const empty = `<div class="card empty">当前范围没有任务。请切换抽样范围、清空筛选或导入 CSV。<div>${btn("import", "导入任务", "link")}</div></div>`;
  let body = "";
  if (p === "overview" && summary.tasks) {
    prepareCoverage();
    body = '<div id="coverage">' + coveragePanel() + '</div>' +
      decisionPanel() + '<div class="grid">' + common() + matrix() + '</div>' +
      '<div class="bar"><h2>模型指标 · ' + s.model + '</h2><div class="tools">' +
      retryButton() + link("stat", "查看未配对图稿", "unpaired") + link("stat", "查看分歧", "error") +
      '</div></div>' + metrics() + snapshot() + grouped();
  } else if (p === "align") {
    body = metrics() + '<div class="grid">' + matrix() + common() + '</div>' + exceptions() + list();
  } else {
    const note =
      p === "appeals"
        ? "同单候选版的争议图稿一起仲裁。支持申诉只解除争议，不改写模型首判和独立人审。"
        : p === "acceptance"
          ? "验收针对整单当前版本。已结送验次数包含历史退回，验收通过后封存。"
          : "查看两张或多张图稿的文本与版本。候选版 B 参与送验，基准版 A 仅用于对比。";
    body = `<div class="kpis">${workStats()}</div><div class="hint">${note}</div>` + list();
  }
  $("content").innerHTML = summary.tasks ? body : empty;
  if ($("rows")) rows();
  if ($("demo-tour")) {
    const visible = p === "overview" && s.scope === "weekly" && !s.lang && !s.batch && s.model === "B";
    window.dispatchEvent(new CustomEvent("qa-overview", {detail: {
      visible, retry: visible && retryItems("es").length > 0,
    }}));
  }
}
function resetList(key = "") {
  Object.assign(s, { n: 0, q: "", tab: key });
}
function go(page, key = "") {
  resetList(key);
  s.page = page;
  render();
  window.scrollTo(0, 0);
}
function focusRows() {
  $("list")?.scrollIntoView({ block: "start" });
}
document.addEventListener("input", (event) => {
  if (event.target.id === "find") {
    s.q = event.target.value;
    s.n = 0;
    rows();
  }
});
document.addEventListener("change", (event) => {
  const t = event.target;
  if (t.dataset.filter) {
    selectedLanguage = "";
    s[t.dataset.filter] = t.value;
    resetList();
    loadData();
  }
});
document.addEventListener("click", async (event) => {
  const b = event.target.closest("[data-op]");
  if (!b || b.disabled) return;
  const k = b.dataset.key;
  if (!data && !["refresh", "close"].includes(b.dataset.op)) {
    flash("请稍后刷新。");
    return;
  }
  switch (b.dataset.op) {
    case "refresh":
      await loadData();
      break;
    case "go":
      go(k);
      break;
    case "model":
      s.model = k;
      resetList();
      render();
      break;
    case "scope":
      selectedLanguage = "";
      Object.assign(s, { scope: k, lang: "", batch: "" });
      resetList();
      await loadData();
      break;
    case "reset":
      selectedLanguage = "";
      Object.assign(s, { lang: "", batch: "" });
      resetList();
      await loadData();
      break;
    case "tab":
      resetList(k);
      render();
      focusRows();
      break;
    case "stat":
      go(s.page === "overview" ? "align" : s.page, k);
      focusRows();
      break;
    case "group":
      s.group = k;
      render();
      break;
    case "preview":
    case "tile": {
      const isTile = b.dataset.op === "tile";
      previewLanguage(k, isTile ? Number(b.dataset.index) : -1,
        isTile ? '.tile[aria-pressed="true"]' : '.language-name[aria-pressed="true"]');
      if (event.detail && window.matchMedia("(max-width: 875px)").matches) {
        $("sign-preview").scrollIntoView({ block: "nearest" });
      }
      break;
    }
    case "step":
      moveSign(Number(k), '[data-op="step"][data-key="' + k + '"]');
      break;
    case "decide":
      decisionForm();
      break;
    case "retryLanguage":
      retryDialog(k);
      break;
    case "drill":
    case "languageSigns":
      s[b.dataset.op === "languageSigns" || s.group === "languages" ? "lang" : "batch"] = k;
      s.page = "align";
      resetList();
      await loadData();
      focusRows();
      break;
    case "prev":
      s.n--;
      rows();
      focusRows();
      break;
    case "next":
      s.n++;
      rows();
      focusRows();
      break;
    case "retry":
      retryDialog();
      break;
    case "guide":
      guide();
      break;
    case "export":
      exportsDialog();
      break;
    case "import":
      importDialog();
      break;
    case "close":
      b.closest("dialog").close();
      break;
    case "open":
      await openTask(k, b.dataset.image);
      break;
  }
});
loadData();
