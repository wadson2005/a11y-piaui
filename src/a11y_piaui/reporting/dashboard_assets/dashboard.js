// Melhoria progressiva: ordenacao de tabelas e filtro de municipios.
// Sem este script, todas as tabelas continuam completas e legiveis.
(function () {
  "use strict";
  var announcer = document.getElementById("anuncio");
  var collator = new Intl.Collator("pt-BR", { sensitivity: "base", numeric: true });

  function announce(text) {
    if (!announcer) return;
    announcer.textContent = "";
    window.setTimeout(function () { announcer.textContent = text; }, 50);
  }

  function cellValue(row, index) {
    var cell = row.cells[index];
    return cell ? (cell.getAttribute("data-sort") || cell.textContent.trim()) : "";
  }

  function sortTable(table, th, index) {
    var ascending = th.getAttribute("aria-sort") !== "ascending";
    var numeric = th.classList.contains("num");
    var tbody = table.tBodies[0];
    var rows = Array.prototype.slice.call(tbody.rows);
    rows.sort(function (a, b) {
      var x = cellValue(a, index), y = cellValue(b, index);
      var cmp = numeric ? Number(x) - Number(y) : collator.compare(x, y);
      return ascending ? cmp : -cmp;
    });
    rows.forEach(function (row) { tbody.appendChild(row); });
    table.querySelectorAll("thead th").forEach(function (other) {
      other.removeAttribute("aria-sort");
      var arrow = other.querySelector(".arrow");
      if (arrow) arrow.textContent = "↕";
    });
    th.setAttribute("aria-sort", ascending ? "ascending" : "descending");
    th.querySelector(".arrow").textContent = ascending ? "▲" : "▼";
    var caption = table.caption ? table.caption.textContent : "Tabela";
    announce(caption + ": ordenada por " + th.querySelector(".label").textContent +
      ", ordem " + (ascending ? "crescente" : "decrescente") + ".");
  }

  document.querySelectorAll("table[data-sortable]").forEach(function (table) {
    table.querySelectorAll("thead th").forEach(function (th, index) {
      var label = th.textContent;
      var button = document.createElement("button");
      button.type = "button";
      button.innerHTML = '<span class="label"></span><span class="arrow" aria-hidden="true">↕</span>';
      button.querySelector(".label").textContent = label;
      th.textContent = "";
      th.appendChild(button);
      button.addEventListener("click", function () { sortTable(table, th, index); });
    });
  });

  function normalize(text) {
    return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  document.querySelectorAll("form[data-filter-for]").forEach(function (form) {
    var table = document.getElementById(form.getAttribute("data-filter-for"));
    if (!table) return;
    var name = form.querySelector('input[type="search"]');
    var category = form.querySelector("select");
    var status = form.querySelector('[role="status"]');
    var rows = Array.prototype.slice.call(table.tBodies[0].rows);

    function apply() {
      var query = normalize(name.value.trim());
      var wanted = category.value;
      var shown = 0;
      rows.forEach(function (row) {
        var match = normalize(row.cells[0].textContent).indexOf(query) !== -1 &&
          (!wanted || row.cells[1].textContent.trim() === wanted);
        row.hidden = !match;
        if (match) shown += 1;
      });
      status.textContent = "Mostrando " + shown + " de " + rows.length + " municípios.";
    }

    form.addEventListener("submit", function (event) { event.preventDefault(); });
    name.addEventListener("input", apply);
    category.addEventListener("change", apply);
    form.hidden = false;
  });
})();
