/* The guide navigates the current workspace. Only the worker seeds a requested preset. */
(() => {
  "use strict";
  const copy = {
    "en": {
      "title": "Would you release B across all six languages?",
      "steps": [
        [
          "Find the missing language",
          "All eight Spanish signs timed out. The 26/29 agreement count excludes Spanish. Review the missing signs."
        ],
        [
          "Retry Spanish",
          "Confirm the retry for B. Eight results return, but two signs still lack a review of the same revision."
        ],
        [
          "Test the decision",
          "Compare English on the same five signs. Check EN-02 and record your recommendation with the evidence."
        ]
      ],
      "actions": ["Find Spanish ↓", "Review retry →", "Review decision ↓"]
    },
    "zh": {
      "title": "六个语种可以一起上线吗？",
      "steps": [
        [
          "找到缺口",
          "西语 8 张全部超时。一致率 26/29 没有计入西语。查看超时图稿。"
        ],
        [
          "补跑西班牙语",
          "确认补跑 B。8 张都有了结果，但其中 2 张仍缺同版人审。"
        ],
        [
          "判断能否上线",
          "在同一组 5 张英语图稿上比较 A 和 B。打开 EN-02 核对漏放，再记录你的决策依据。"
        ]
      ],
      "actions": ["查看西语 ↓", "查看补跑范围 →", "查看决策依据 ↓"]
    }
  };
  const tour = document.createElement("details");
  tour.id = "demo-tour";
  tour.setAttribute("translate", "no");
  tour.open = new URLSearchParams(location.search).get("tour") === "1";

  const summary = document.createElement("summary");
  const label = document.createElement("span");
  const title = document.createElement("span");
  summary.append(label, title);
  const steps = document.createElement("ol");
  for (let i = 0; i < copy.en.steps.length; i++) {
    const item = document.createElement("li");
    item.append(document.createElement("strong"), document.createElement("span"));
    steps.append(item);
  }

  const actions = Array.from(steps.children, (item, i) => {
    const action = document.createElement("button");
    action.type = "button";
    action.onclick = () => {
      if (i === 1) {
        document.querySelector('[data-op="preview"][data-key="es"]')?.click();
        document.querySelector('[data-op="retryLanguage"][data-key="es"]')?.click();
        return;
      }
      const target = document.querySelector(i === 0 ? '[data-op="preview"][data-key="es"]' : '#decision');
      if (!target) return;
      if (i === 0) target.click();
      const active = i === 0 ? document.querySelector('[data-op="preview"][data-key="es"]') : target;
      active.focus({preventScroll:true});
      active.scrollIntoView({block:"center"});
      if (i === 0) setStep(1);
    };
    item.append(action);
    return action;
  });
  let step = 0, expanded = false;
  const toggleAll = document.createElement("button");
  toggleAll.type = "button";
  toggleAll.className = "show-guide";
  toggleAll.onclick = () => { expanded = !expanded; translate(); };
  tour.append(summary, steps);
  const study = document.createElement("a");
  study.id = "study-link";
  study.setAttribute("translate","no");
  // Keep the live checkpoint study separate from the mutable A/B simulation.
  document.querySelector("main").prepend(tour, study);

  function setStep(next) {
    step = next;
    translate();
  }
  function translate() {
    const english = window.Lang?.en !== false;
    const content = english ? copy.en : copy.zh;
    study.href = "./docs/study.html?lang=" + (english ? "en" : "zh");
    study.textContent = english ? "Local Qwen study · Review 144 translations ↗" : "Qwen 本机实测 · 查看 144 条译文与分歧 ↗";
    label.textContent = (english ? "60-second tour" : "60 秒上手") + " · " + (step + 1) + "/3";
    title.textContent = content.title;
    Array.from(steps.children).forEach((item, i) => {
      const [heading, instruction] = content.steps[i];
      item.children[0].textContent = heading;
      item.children[1].textContent = instruction;
      item.hidden = !expanded && i !== step;
      item.dataset.step = "0" + (i+1);
      actions[i].textContent = content.actions[i];
      actions[i].hidden = i === 1 && step === 2;
    });
    steps.children[expanded ? 2 : step].append(toggleAll);
    toggleAll.textContent = expanded ? (english ? "Current step" : "只看当前步骤") : (english ? "Show all steps" : "查看全部步骤");
    toggleAll.setAttribute("aria-expanded", String(expanded));
  }
  window.addEventListener("qa-overview", ({detail}) => {
    tour.hidden = study.hidden = !detail.visible;
    if (detail.visible) setStep(detail.retry ? (step === 2 ? 0 : step) : 2);
  });
  document.addEventListener("click", event => {
    if (step === 0 && event.target.closest('[data-op="preview"][data-key="es"],[data-op="tile"][data-key="es"]')) setStep(1);
  });
  window.addEventListener("langchange", translate);
  translate();
})();
