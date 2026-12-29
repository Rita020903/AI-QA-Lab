/* The guide only moves focus. Each change to the sample workspace is a user action. */
(() => {
  "use strict";
  const copy = {
    "en": {
      "title": "Can model B handle all six languages?",
      "steps": [
        [
          "Compare the same signs",
          "Find Agreement on shared signs. B matches reviewers on 26 of 29 signs. A matches on 23."
        ],
        [
          "Look for missing results",
          "Choose Check first gap. All eight Spanish signs timed out. None contributed to B’s agreement rate."
        ],
        [
          "Test the decision",
          "Retry B on Spanish. Only six signs have human judgments. What else would you check before rollout?"
        ]
      ],
      "locate": "Locate the gap"
    },
    "zh": {
      "title": "模型 B 能覆盖全部六个语种吗？",
      "steps": [
        [
          "比较同一批图稿",
          "看「共同样本一致率」。同样的 29 张图稿中，B 有 26 张与人审一致，A 有 23 张。"
        ],
        [
          "找出未计入的样本",
          "点「查看首个缺口」。西班牙语 8 张全部超时，一张也没计入 B 的一致率。"
        ],
        [
          "判断能否上线",
          "仅在西班牙语范围内补跑 B。只有 6 张可与人审配对。上线前还要补哪些证据？"
        ]
      ],
      "locate": "定位缺口"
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
    const target = document.querySelector("[data-op=\"gap\"]");
    if (!target) return;
    target.classList.add("demo-spotlight");
    target.addEventListener("blur", () => target.classList.remove("demo-spotlight"), { once: true });
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "center", inline: "nearest" });
  });
})();
