(function () {
  const table = document.getElementById("tabela");
  if (table) setupList(table);
  setupChartToggle("historico-indicador");
  setupChartToggle("comparar-indicador");

  function setupChartToggle(selectId) {
    const select = document.getElementById(selectId);
    if (!select) return;
    const panels = document.querySelectorAll(".chart-panel");
    select.addEventListener("change", function () {
      panels.forEach(function (panel) {
        panel.hidden = panel.dataset.indicador !== select.value;
      });
    });
  }

  function setupList(tableEl) {
    const rows = Array.from(tableEl.tBodies[0].rows);
    const search = document.getElementById("busca");
    const counter = document.getElementById("contador");
    const totalLabel = counter ? counter.textContent : "";
    const state = { tcb: "todos", sr: "todos", q: "" };

    document.querySelectorAll(".chip").forEach(function (chip) {
      chip.addEventListener("click", function () {
        const group = chip.dataset.filter;
        state[group] = chip.dataset.value;
        document.querySelectorAll('.chip[data-filter="' + group + '"]').forEach(function (peer) {
          peer.classList.toggle("is-on", peer === chip);
        });
        apply();
      });
    });
    if (search) {
      search.addEventListener("input", function () {
        state.q = norm(search.value);
        apply();
      });
    }

    tableEl.querySelectorAll("th button[data-sort]").forEach(function (button) {
      button.addEventListener("click", function () {
        const key = button.dataset.sort;
        const numeric = button.dataset.numeric === "1";
        const dir = button.dataset.dir === "asc" ? "desc" : "asc";
        tableEl.querySelectorAll("th button").forEach(function (other) {
          delete other.dataset.dir;
        });
        button.dataset.dir = dir;
        const factor = dir === "asc" ? 1 : -1;
        rows.sort(function (a, b) {
          const av = a.dataset[key] || "";
          const bv = b.dataset[key] || "";
          if (numeric) {
            const an = av === "" ? -Infinity : Number(av);
            const bn = bv === "" ? -Infinity : Number(bv);
            return (an - bn) * factor;
          }
          return av.localeCompare(bv, "pt") * factor;
        });
        rows.forEach(function (row) { tableEl.tBodies[0].appendChild(row); });
      });
    });

    const checks = tableEl.querySelectorAll(".cmp");
    checks.forEach(function (box) {
      box.addEventListener("change", function () {
        let selected = readSelection();
        if (box.checked) {
          if (!selected.includes(box.value)) selected.push(box.value);
          if (selected.length > 3) {
            selected = selected.slice(0, 3);
            box.checked = false;
          }
        } else {
          selected = selected.filter(function (code) { return code !== box.value; });
        }
        writeSelection(selected);
      });
    });
    restoreChecks();

    function apply() {
      let visible = 0;
      rows.forEach(function (row) {
        const okQ = !state.q || (row.dataset.search || "").indexOf(state.q) !== -1;
        const okT = state.tcb === "todos" || row.dataset.tcb === state.tcb;
        const okS = state.sr === "todos" || row.dataset.sr === state.sr;
        const show = okQ && okT && okS;
        row.hidden = !show;
        if (show) visible += 1;
      });
      if (counter) {
        counter.textContent = visible === rows.length ? totalLabel : visible + " de " + rows.length + " instituições";
      }
    }

    function norm(value) {
      return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    }
  }

  function readSelection() {
    try {
      const parsed = JSON.parse(sessionStorage.getItem("radar-comparar") || "[]");
      return Array.isArray(parsed) ? parsed.slice(0, 3) : [];
    } catch (err) {
      return [];
    }
  }

  function writeSelection(codes) {
    sessionStorage.setItem("radar-comparar", JSON.stringify(codes.slice(0, 3)));
    renderBar(codes);
    restoreChecks();
  }

  function restoreChecks() {
    const selected = readSelection();
    document.querySelectorAll(".cmp").forEach(function (box) {
      box.checked = selected.indexOf(box.value) !== -1;
    });
    renderBar(selected);
  }

  function renderBar(codes) {
    const bar = document.getElementById("compare-bar");
    if (!bar) return;
    const text = document.getElementById("compare-text");
    const link = document.getElementById("compare-go");
    if (!codes.length) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    text.textContent = codes.length + (codes.length === 1 ? " instituição selecionada" : " instituições selecionadas") + " (máximo 3)";
    link.href = "/comparar?" + codes.map(function (code) { return "c=" + encodeURIComponent(code); }).join("&");
  }
})();
