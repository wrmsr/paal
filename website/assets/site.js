// @ts-check


"use strict";

document.documentElement.classList.add("js");
const menu = document.querySelector(".hamburger");
const nav = document.getElementById("menu");
if (menu instanceof HTMLButtonElement && nav) {
  /** @param {boolean} open */
  const setOpen = open => {
    menu.setAttribute("aria-expanded", String(open));
    nav.classList.toggle("open", open);
  };
  menu.addEventListener("click", () => {
    setOpen(!nav.classList.contains("open"));
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && nav.classList.contains("open")) {
      setOpen(false);
      menu.focus();
    }
  });
  document.addEventListener("click", event => {
    if (event.target instanceof Node && !menu.contains(event.target)) {
      setOpen(false);
    }
  });
  document.addEventListener("focusin", event => {
    if (event.target instanceof Node && !nav.contains(event.target) && !menu.contains(event.target)) {
      setOpen(false);
    }
  });
}


////


/**
 * @param {Element} root
 * @param {string} selector
 * @param {(index: number) => void} update
 */
function connectChoices(root, selector, update) {
  const buttons = root.querySelectorAll(selector);
  buttons.forEach((button, index) => {
    button.addEventListener("click", () => {
      buttons.forEach(other => {
        other.setAttribute("aria-pressed", String(other === button));
      });
      update(index);
    });
  });
}

const phases = [
  "Median of 12 warm pairs per workload. Higher is faster.",
  "Work in the first 30 seconds with an empty app cache. One run each.",
  "Work in the first 30 seconds after reopening the saved app cache. One run each.",
];
for (const chart of document.querySelectorAll(".chart")) {
  connectChoices(chart, ".switch button", index => {
    for (const row of chart.querySelectorAll("li[data-values]")) {
      const value = Number(row.getAttribute("data-values")?.split(",")[index]);
      const bar = row.querySelector("i");
      const label = row.querySelector("strong");
      if (bar) {
        bar.style.width = (value * 50) + "%";
      }
      if (label) {
        label.textContent = value.toFixed(2) + "×";
      }
    }
    const note = chart.querySelector(".chart-note");
    if (note) {
      note.textContent = phases[index];
    }
  });
}

for (const demo of document.querySelectorAll(".play")) {
  connectChoices(demo, ".tabs button", index => {
    demo.querySelectorAll("pre").forEach((pre, i) => {
      pre.hidden = i !== index;
    });
  });
  connectChoices(demo, ".switch button", index => {
    demo.querySelectorAll(".outcome > div").forEach((panel, i) => {
      panel.toggleAttribute("hidden", i !== index);
    });
    const output = demo.querySelector("output");
    if (output) {
      output.value = ["29", "29.5", "123"][index];
    }
  });
}


////


for (const button of document.querySelectorAll(".copy")) {
  const code = button.closest(".code")?.querySelector("code");
  const label = button.querySelector("span");
  if (!code || !label) {
    continue;
  }
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(code.textContent || "");
      label.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
      label.textContent = "Selected";
    }
    setTimeout(() => {
      label.textContent = "Copy";
    }, 2400);
  });
}

const chapters = [...document.querySelectorAll(".toc a")];
if (chapters.length) {
  const targets = chapters.map(link => document.getElementById((link.getAttribute("href") || "").slice(1)));
  function markChapter() {
    let current = 0;
    for (const [index, section] of targets.entries()) {
      if (section && section.getBoundingClientRect().top <= window.innerHeight * .25) {
        current = index;
      }
    }
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) {
      current = chapters.length - 1;
    }
    chapters.forEach((link, i) => {
      if (i === current) {
        link.setAttribute("aria-current", "location");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }
  window.addEventListener("scroll", markChapter, {passive: true});
  window.addEventListener("resize", markChapter);
  markChapter();
}

for (const plot of document.querySelectorAll(".plot")) {
  connectChoices(plot, ".pick button", index => {
    plot.querySelectorAll(".series").forEach((series, i) => {
      series.toggleAttribute("hidden", i !== index);
    });
  });
}
