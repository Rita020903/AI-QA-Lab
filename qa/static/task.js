"use strict";
const sheet = $("sheet"),
  modal = $("modal");
const closeBtn = btn("close", "×", "quiet", "", 'aria-label="关闭"');
let task,
  info,
  events,
  imageId,
  taskTab = "work",
  ticket = 0,
  saving = false;
const currentImage = () => task.images.find((i) => i.id === imageId);
function present(title, body) {
  modal.innerHTML = `<div class="dialoghead bar"><h2 id="modalTitle">${title}</h2>${closeBtn}</div><div class="pad form">${body}<p id="modalError" class="message" role="alert"></p></div>`;
  modal.showModal();
}
function guide() {
  const cases = {
    "EN-01": "误杀申诉 → 仲裁 → 整单验收",
    "EN-02": "漏放 → 图稿返修 → 重新质检",
    "ES-01": "超时 → 模拟重跑",
    "EN-03": "缺少人工结论 → 独立人审",
    "FR-01": "查看待仲裁的争议图稿",
    "PT-02": "验收退回 → 指定图稿返修",
  };
  present(
    "操作指南",
    `<p>每单包含一组图稿，中文原稿和多语种成稿由文字排版模拟。A 是对照，B 参与交付。模型结果由样例预设或外部录入。</p>
 ${Object.entries(cases)
   .filter(([id]) => data.demos.includes(id))
   .map(([id, name]) => link("jump", id + "　" + name, id))
   .join("")}
 <p class="hint">Q 表示通过，UQ 表示拒绝，MR 表示转人工。误杀率只看已配对的模型拒绝，漏放率只看已配对的模型通过。</p>
 <p>同一工作区模拟多种角色。独立复核时请先看图稿。申诉通过后仍需同版人审合格，验收通过才会封存。修订会开启新版本，仍可回看旧记录。</p>
 <p class="sub">切换范围或刷新不会重置演示。想从头体验，可使用新的 --data 目录。完整口径见 docs/metrics.md。</p>`,
  );
}
function exportsDialog() {
  present(
    "导出当前范围",
    `<p>${esc(data.scopes[s.scope])} · ${esc(data.languages[s.lang] || "全部语种")} · ${esc(s.batch || "全部批次")} · ${summary.tasks} 单</p>
 ${csv("summary", "汇总与各自分母") + csv("images", "逐图判定与配对原因") + csv("issues", "A 或 B 存在误杀或漏放的图稿") + csv("appeals", "整单申诉与历次裁决") + csv("summary", "入库时 · 汇总与分母", true) + csv("images", "入库时 · 逐图原始判定", true)}
 <small>文件包含两个模型版本，不受明细页搜索、状态和分页影响。请仅分享可公开的数据。</small>`,
  );
}
function retryDialog(lang = "") {
  const items = retryItems(lang),
    model = s.model;
  const count = items.reduce((total, i) => total + i.images.length, 0);
  present(
    "批量补跑 " + model + (lang ? " · " + esc(data.languages[lang]) : ""),
    `<p><strong>${lang ? "仅补跑所选语种" : "补跑全部筛选结果"}</strong> · ${items.length} 单 · ${count} 张</p>
 <div class="hint">${items.map((i) => esc(i.id) + " · " + i.images.map(esc).join("、") + " 号").join("<br>")}</div>
 <small>使用预设译文核对，不读取人审。每张图保留运行前的记录，版本冲突时整批回滚。</small>
 ${btn("confirmRetry", "确认补跑 " + count + " 张", "primary")}`,
  );
  modal.querySelector("[data-op=confirmRetry]").onclick = async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const r = await request("retry", { model, items });
      modal.close();
      if (lang) selectedIndex = -1;
      resetList();
      await loadData();
      if (model === "B" && $("decision")) $("decision").scrollIntoView({block: "center"});
      else window.scrollTo(0, 0);
      flash("已补跑 " + r.tasks + " 单，共 " + r.images + " 张。");
    } catch (err) {
      if ($("modalError")) $("modalError").textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
}
function importDialog() {
  present(
    "导入质检任务",
    `<p>按模板填写，每行一张图稿，同一任务使用相同任务编号。每次最多 1,000 行，每单最多 12 张。</p>
 ${csv("template", "下载 UTF-8 模板")}<input type="file" id="upload" accept=".csv,text/csv" aria-label="选择 CSV 文件">
 <label>或粘贴 CSV，保留首行表头<textarea rows="6" id="csvtext"></textarea></label>
 <p class="sub">与建档原稿相同的任务会跳过。同编号内容冲突时整批取消。导入后可切换「常规抽检」或「专项复核」。</p>
 ${btn("doImport", "确认导入", "primary")}`,
  );
}
document.addEventListener("change", async (event) => {
  if (event.target.id !== "upload") return;
  const f = event.target.files[0],
    field = $("csvtext"),
    message = $("modalError");
  if (!f) return;
  field.value = "";
  message.textContent = "";
  try {
    if (f.size > 4000000) throw Error("请选择 4 MB 以内的文件。");
    field.value = new TextDecoder("utf-8", { fatal: true }).decode(await f.arrayBuffer());
  } catch (err) {
    message.textContent = "无法读入，请检查大小和 UTF-8 编码。";
  }
});
async function doImport(b) {
  b.disabled = true;
  try {
    const r = await request("import", { csv: $("csvtext").value });
    modal.close();
    resetList();
    s.page = "inspect";
    s.lang = "";
    s.batch = "";
    await loadData();
    if (!summary.tasks && data.scope_counts[s.scope === "weekly" ? "targeted" : "weekly"]) {
      s.scope = s.scope === "weekly" ? "targeted" : "weekly";
      await loadData();
    }
    flash(`新增 ${r.count} 单，跳过 ${r.skipped} 单。`);
  } catch (err) {
    if ($("modalError")) $("modalError").textContent = err.message;
  } finally {
    b.disabled = false;
  }
}
async function openTask(id, imId = "", message = "") {
  const current = ++ticket;
  try {
    const r = await request("task?id=" + encodeURIComponent(id));
    if (current !== ticket) return;
    ({ task, info, events } = r);
    const candidate =
      task.images.find((i) => i.id === imId) ||
      task.images.find((i) => i.repair || !i.resource) ||
      task.images.find((i) =>
        info.images[i.id].actions.some((a) => ["recordB", "review", "revise"].includes(a)),
      ) ||
      task.images[0];
    imageId = candidate.id;
    taskTab = "work";
    draw(message);
    if (!sheet.open) sheet.showModal();
  } catch (err) {
    if (sheet.open) $("taskError").textContent = err.message;
    else flash(err.message);
  }
}
sheet.addEventListener("close", () => ticket++);
const version = (n) => (n ? "v" + n : "版本未知");
function sign(im, localized) {
  const value = localized ? im.target : im.source,
    lang = localized ? task.lang : "zh";
  return `<div class="signLabel">${localized ? "待检成稿 · " + esc(data.languages[lang]) : "中文原稿"}</div>
 <div class="sign ${localized ? "localized" : ""}"><div class="top"><span>${esc(lang.toUpperCase())}　/　${esc(task.id)}　·　${esc(im.id)}</span>
 <svg width="25" height="25" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="16" cy="16" r="13"/><path d="M14 15h3v8m-4 0h8m-5-14v3"/></svg></div>
 <p lang="${esc(lang)}" dir="auto" ${value ? 'translate="no"' : ""}>${esc(value || "缺少成稿")}</p></div>`;
}
// Only canned demo rationales and event prefixes are UI text. Keep reviewer input literal.
function noteHtml(value) {
  if (!value) return "";
  if (["模拟任务建档", "从 CSV 导入", "外部导入"].includes(value) ||
      (value.endsWith("。") && Object.hasOwn(PortfolioEnglish.labels, value)) ||
      /^疑似存在.{1,10}偏差，请复核。$/.test(value))
    return esc(value);
  return `<span translate="no">${esc(value)}</span>`;
}
function historyNote(value) {
  const parts = value.split(" · ");
  const n = parts[0].startsWith("第 ") ? 1 : ["A", "B"].includes(parts[1]) ? 3 : 2;
  if (parts.length <= n) return noteHtml(value);
  return esc(parts.slice(0, n).join(" · ")) + " · " + noteHtml(parts.slice(n).join(" · "));
}
function decisionRow(title, run, code) {
  const meta = run
    ? [
        run.version ? version(run.version) : run.verdict === "pending" ? "" : "版本未知",
        run.origin === "assisted" ? "已参考人工" : "",
        code ? data.results[code] : "",
      ]
        .filter(Boolean)
        .join(" · ")
    : "";
  return `<div class="infoitem"><div class="bar"><b>${title}</b>${pill(run?.verdict)}</div><small>${meta}</small>${run?.note ? "<p>" + noteHtml(run.note) + "</p>" : ""}</div>`;
}
const act = (key, text, cls = "primary", model = "") =>
  btn("act", text, cls, key, `data-model="${model}"`);
const field = (name, label, placeholder = "") =>
  `<label>${label}<textarea name="${name}" rows="2" maxlength="500" placeholder="${esc(placeholder)}"></textarea></label>`;
function review(im) {
  const actions = info.images[im.id].actions;
  if (!actions.includes("review")) return "";
  return `<div class="card form"><h3>独立人审 · ${esc(im.id)} 号图</h3><small>对照上方两张图稿给出判定。模型说明默认折叠，提交后本版结论锁定。</small>
 ${field("note", "判定依据", "说明关键含义是否一致")}<div class="tools">${act("review", "人工 Q 通过", "primary", "Q")}${act("review", "人工 UQ 拒绝", "negative", "UQ")}</div></div>`;
}
function modelForm(m, actions) {
  if (!actions.includes("record" + m)) return "";
  return `<div class="card form"><div class="bar"><h3>补齐 ${m} 模型结果</h3>${actions.includes("replay" + m) ? act("replay", "模拟重跑 " + m, "primary", m) : ""}</div>
 ${actions.includes("replay" + m) ? "<small>模拟重跑仅匹配预设译文，其他表达转人工。</small>" : ""}
 <details ${actions.includes("replay" + m) ? "" : "open"}><summary>录入外部独立判定</summary><div class="form">
 <label>同版独立结果<select name="verdict"><option value="">请选择</option><option value="Q">Q 通过</option><option value="UQ">UQ 拒绝</option><option value="MR">MR 转人工</option><option value="timeout">超时</option></select></label>
 ${field("note", "来源与理由", "仅录入未参考人审的独立输出")}${act("record", "保存 " + m + " 独立结果", "", m)}</div></details></div>`;
}
function revise(im, actions) {
  if (!actions.includes("revise")) return "";
  const canFill = im.demo && im.demo.good !== im.target;
  return `<section class="card form"><div class="bar"><h3>${im.resource ? "提交修订稿" : "补充成稿"}</h3>${canFill ? btn("fill", "填入示例修订稿", "link") : ""}</div>
 ${im.repair ? `<p class="hint">${noteHtml(im.repair)}</p>` : ""}<label>新译文<textarea name="target" rows="3" maxlength="500">${esc(im.target)}</textarea></label>
 ${field("note", "修订说明", "本轮改动了什么？")}<small>该图版本加一，清空本图当前模型和人审结果。原记录在历史中保留。</small>${act("revise", "提交新版本", "")}</section>`;
}
const nextStep = {
  supply: "选中缺素材的图号，补充成稿。",
  model: "逐图补齐独立的同版 B 结果。A 只作对比。",
  review: "为尚无同版人审的图稿补充人工判定。",
  revise: "需修订未通过的图稿。申诉不能替代人审。",
  dispute: "人工通过与 B 拒绝冲突。核对原文后可发起申诉或修订。",
  ruling: "查看争议图稿及申诉理由，再对整次申诉裁决。",
  ready: "图稿均已通过同版人审，可以送验。",
  submitted: "请分别查看本轮全部图稿，再对整单验收。",
  returned: "请切换到被退回的图稿，按意见修订。",
  accepted: "本轮已通过验收，任务已封存。",
};
function whole() {
  const a = info.allowed,
    d = task.appeal,
    state = task.acceptance;
  let body = `<div class="bar"><h3>整单处理</h3>${status(info.stage)}</div><p class="brief">${nextStep[info.stage]}</p>`;
  if (d.state !== "none") {
    body += `<div class="hint">${tag(appealNames[d.state], "violet")}　${d.images.map((i) => esc(i.id) + " 号 v" + i.version).join("、")}<p>${noteHtml(d.reason)}</p>${d.ruling ? "<p>裁决意见　" + noteHtml(d.ruling) + "</p>" : ""}</div>`;
  }
  if (state.note) body += '<p class="hint">验收意见　' + noteHtml(state.note) + "</p>";
  if (a.includes("appeal")) {
    body += `<div class="form"><b>可申诉 · ${info.disputed.map(esc).join("、")} 号图</b>${field("note", "申诉依据", "结合原文解释 B 判定的争议点")}${act("appeal", "提交整单申诉", "primary")}</div>`;
  }
  if (a.includes("uphold")) {
    body += `<div class="form">${field("note", "仲裁意见", "说明是否支持该次申诉")}<div class="tools">${act("uphold", "支持申诉")}${act("deny", "驳回申诉", "negative")}</div></div>`;
  }
  if (a.includes("submit")) body += act("submit", "提交整单验收");
  if (a.includes("accept")) {
    body += `<div class="form"><small>只在退回时勾选问题图稿</small><div class="stack">${task.images.map((i) => `<label><input type="checkbox" name="flag" value="${esc(i.id)}"> ${esc(i.id)} 号 · v${i.version}</label>`).join("")}</div>
  ${field("note", "验收意见", "写明通过依据或需要修订的地方")}<div class="tools">${act("accept", "验收通过并封存")}${act("return", "退回修订", "negative")}</div></div>`;
  }
  return `<section class="card form">${body}</section>`;
}
function history() {
  return `<div class="card"><div class="bar"><h2>任务变更</h2><small>最新记录在前 · 创建时含导入或预置状态</small></div><div class="split"></div>${events
    .map((ev) => {
      const t = ev.task;
      return `<div class="history"><div class="bar"><b>${esc(data.actions[ev.action] || ev.action)} · r${ev.rev}</b><small>${new Date(ev.at).toLocaleString("zh-CN")}</small></div><p>${historyNote(ev.note)}</p>
  <details><summary>查看第 ${t.round} 轮快照</summary>
  <p>${appealNames[t.appeal.state]}　·　${inspectNames[t.acceptance.state]}</p>
  ${t.appeals.map((a) => `<p>第 ${a.round} 轮申诉　${noteHtml(a.reason)}　${appealNames[a.state]}　${noteHtml(a.ruling)}</p>`).join("")}
  ${t.inspections.map((o) => `<p>第 ${o.round} 轮验收　${inspectNames[o.state]}　${noteHtml(o.note)}</p>`).join("")}
  ${t.images
    .map(
      (
        i,
      ) => `<div class="event"><b>${esc(i.id)} 号 · v${i.version}</b><p translate="no">${esc(i.source)}</p><p translate="no">${esc(i.target)}</p>
  ${decisionRow("A", i.models.A)}${decisionRow("B", i.models.B)}${decisionRow("人审", i.human)}</div>`,
    )
    .join("")}</details></div>`;
    })
    .join("")}</div>`;
}
function workspace() {
  const im = currentImage(),
    entry = info.images[im.id],
    a = entry.actions;
  const votes = `<div>${decisionRow("B · 候选", im.models.B, entry.codes.B)}${decisionRow("A · 基准", im.models.A, entry.codes.A)}${decisionRow("人工复核", im.human)}</div>`;
  return `<div class="sheetTabs stack">${task.images
    .map((i) => {
      const acts = info.images[i.id].actions;
      const state = i.repair
        ? "返修"
        : !i.resource
          ? "缺素材"
          : acts.includes("recordB")
            ? "待跑 B"
            : acts.includes("review")
              ? "待人审"
              : i.human?.verdict === "UQ"
                ? "人审拒绝"
                : i.waiver
                  ? "争议解除"
                  : i.models.B.verdict === "UQ"
                    ? "模型拒绝"
                    : "已复核";
      return btn("image", esc(i.id) + " 号图 · " + state, i === im ? "primary" : "", i.id);
    })
    .join("")}</div>
 <div class="drawergrid"><div class="col"><section class="card"><div class="bar"><h3>图稿对照</h3>${tag(im.tag + " · v" + im.version)}</div>${sign(im, false)}${sign(im, true)}</section>
 ${review(im)}<div class="card">${a.includes("review") ? "<details><summary>查看已有判定与理由</summary>" + votes + "</details>" : "<h3>判定与理由</h3>" + votes}</div></div>
 <div class="col">${whole()}${modelForm("B", a)}${modelForm("A", a)}${revise(im, a)}</div></div>`;
}
function draw(message = "") {
  sheet.innerHTML = `<div class="dialoghead"><div class="bar"><div><h2>${esc(task.id)}　${esc(data.languages[task.lang])}</h2>
 <small>${esc(task.batch)} · ${esc(task.topic)} · 第 ${task.round} 轮 · r${task.rev}</small></div><div class="tools">${tabs("taskTab", taskTab, { work: "图稿处理", history: "历史 " + events.length })}${closeBtn}</div></div>
 <p id="taskError" role="alert" class="message"></p></div><div class="pad col">${message ? '<div class="hint">' + esc(message) + "</div>" : ""}${taskTab === "history" ? history() : workspace()}</div>`;
  sheet.scrollTop = 0;
}
async function actOn(b) {
  if (saving) return;
  const key = b.dataset.key,
    m = b.dataset.model,
    form = b.closest(".form"),
    read = (name) => form?.querySelector('[name="' + name + '"]')?.value;
  const payload = { id: task.id, rev: task.rev, action: key, note: read("note") };
  if (["record", "review", "replay", "revise"].includes(key)) payload.image = imageId;
  if (["record", "replay"].includes(key)) payload.model = m;
  if (key === "review") payload.verdict = m;
  if (key === "record") payload.verdict = read("verdict");
  if (key === "revise") payload.target = read("target");
  if (key === "accept" || key === "return")
    payload.images = [...form.querySelectorAll("input:checked")].map((x) => x.value);
  const seq = ticket,
    keepImage = imageId;
  saving = true;
  sheet.querySelectorAll("button").forEach((x) => (x.disabled = true));
  try {
    await request("act", payload);
    if (sheet.open && ticket === seq)
      await openTask(payload.id, keepImage, "已保存 · " + data.actions[key] + "。");
    await loadData();
  } catch (err) {
    if (sheet.open && ticket === seq) {
      $("taskError").textContent = err.message;
      if (err.status === 409)
        $("taskError").insertAdjacentHTML("beforeend", " " + btn("reload", "重新读取", "link"));
    } else flash(err.message);
  } finally {
    saving = false;
    sheet.querySelectorAll("button").forEach((x) => (x.disabled = false));
  }
}
document.addEventListener("click", async (event) => {
  const b = event.target.closest("[data-op]");
  if (!b || b.disabled) return;
  const k = b.dataset.key;
  switch (b.dataset.op) {
    case "doImport":
      await doImport(b);
      break;
    case "jump":
      modal.close();
      await openTask(k);
      break;
    case "image":
      imageId = k;
      draw();
      break;
    case "taskTab":
      taskTab = k;
      draw();
      break;
    case "fill":
      b.closest(".form").querySelector("[name=target]").value = currentImage().demo.good;
      break;
    case "act":
      await actOn(b);
      break;
    case "reload":
      await openTask(task.id, imageId);
      break;
  }
});

function decisionForm() {
  const filters = data.release_filters;
  const previous = data.decisions[0]?.id || 0;
  const revisions = Object.fromEntries(data.tasks.map(t => [t.id, t.rev]));
  const pilotOptions = data.release.pilots.map(lang =>
    `<option value="${esc(lang)}">${esc(data.languages[lang])}</option>`).join("");
  present("模型 B 发布决策", `<p>${esc(data.scopes[filters.scope])} · ${esc(data.languages[filters.lang] || "全部语种")} · ${esc(filters.batch || "全部批次")}</p>
    <div class="hint">${decisionSummary(data.release)}</div>
    ${pilotReadiness(data.release)}
    <label>评审建议<select id="advice">${Object.entries(advice).map(([key, title]) =>
      `<option value="${key}" ${key === "pilot" && !pilotOptions ? "disabled" : ""}>${title}</option>`).join("")}</select></label>
    <div id="pilotBox" hidden><label>试点语种<select id="pilot">${pilotOptions}</select></label>
      <small>仅限人工复核的影子试点。未配对图稿单独处理。</small></div>
    <label>决策依据和下一步<textarea id="reason" rows="3" maxlength="500" required
      placeholder="说明哪些图稿影响了判断，还需要谁补充什么证据。"></textarea></label>
    <small>仅保存本次建议与指标快照，不会发布模型或改变图稿判定。</small>
    <button class="primary" id="saveAdvice">保存决策</button>`);
  $("advice").onchange = () => { $("pilotBox").hidden = $("advice").value !== "pilot"; };
  $("saveAdvice").onclick = async event => {
    const button = event.currentTarget, decision = $("advice").value;
    if (!$("reason").value.trim()) {
      $("modalError").textContent = "请填写 1–500 字的有效文本。";
      $("reason").focus();
      return;
    }
    button.disabled = true;
    try {
      await request("decisions", {
        filters, revisions, previous, decision, reason: $("reason").value,
        pilot: decision === "pilot" ? $("pilot").value : "",
      });
      if (button.isConnected && modal.open) modal.close();
      await loadData();
      const history = $("decision")?.querySelector("details");
      if (history) {
        history.open = true;
        history.scrollIntoView({block:"nearest"});
      }
      flash("已保存决策与评测快照。");
    } catch (err) {
      if (button.isConnected) $("modalError").textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
}
