/* The guide only moves focus. Each change to the sample workspace is a user action. */
(() => {
  "use strict";
  const copy = {
    "en": {
      "title": "Can model B handle all six languages?",
      "steps": [
        [
          "Find the missing language",
          "Select ES. All eight Spanish signs timed out. Choose a cell to compare the original and its translation."
        ],
        [
          "Compare the same signs",
          "Check the shared sample below. B matched reviewers on 26 of 29 signs and A on 23. Neither score includes Spanish."
        ],
        [
          "Test the decision",
          "Select Retry B for Spanish. Only six signs have a human judgment for this revision. Inspect a missing review."
        ]
      ],
      "locate": "Find Spanish"
    },
    "zh": {
      "title": "模型 B 能覆盖全部六个语种吗？",
      "steps": [
        [
          "找到缺口",
          "选择 ES。西班牙语 8 张图稿全部超时。点任意一格，对照中文原文和译文。"
        ],
        [
          "比较同一批图稿",
          "下方 29 张共同样本中，B 有 26 张与人审一致，A 有 23 张。两者都未计入西班牙语。"
        ],
        [
          "判断能否上线",
          "在西班牙语点「补跑 B」。返回后只有 6 张可与同版人审配对，点「核对图稿」查看缺失的人审。"
        ]
      ],
      "locate": "定位西班牙语"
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
  const locate = document.createElement("button");
  locate.type = "button";
  steps.firstElementChild.append(locate);
  tour.append(summary, steps);
  document.querySelector("main").prepend(tour);

  function translate() {
    const english = window.Lang?.en !== false;
    const content = english ? copy.en : copy.zh;
    label.textContent = english ? "60-second tour" : "60 秒上手";
    title.textContent = content.title;
    Array.from(steps.children).forEach((item, i) => {
      const [heading, instruction] = content.steps[i];
      item.children[0].textContent = heading;
      item.children[1].textContent = instruction;
    });
    locate.textContent = content.locate + " ↓";
  }
  window.addEventListener("langchange", translate);
  translate();

  locate.addEventListener("click", () => {
    const target = document.querySelector('[data-op="preview"][data-key="es"]');
    if (!target) return;
    target.classList.add("demo-spotlight");
    target.addEventListener("blur", () => target.classList.remove("demo-spotlight"), { once: true });
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "center", inline: "nearest" });
  });
})();
