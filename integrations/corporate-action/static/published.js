const form = document.querySelector("[data-local-filter]");
if (form) {
  const eventPage = form.dataset.localFilter === "events";
  const filingPage = form.dataset.localFilter === "filings";
  const rows = [...document.querySelectorAll(eventPage ? "tr[data-event]" : filingPage ? "tr[data-filing]" : "tr[data-source]")];
  const count = document.querySelector("[data-row-count]");
  const url = new URL(window.location.href);
  const controls = [...form.elements].filter((control) => control.name);
  const tableBody = rows[0]?.parentElement;
  const empty = document.createElement("tr");
  const cell = document.createElement("td");
  empty.hidden = true;
  cell.className = "empty";
  cell.colSpan = eventPage ? 5 : 6;
  cell.textContent = "No records match the current filters.";
  empty.append(cell);
  tableBody?.append(empty);

  for (const control of controls) {
    if (url.searchParams.has(control.name)) control.value = url.searchParams.get(control.name);
  }

  function applyFilters(updateUrl = false) {
    const filters = new FormData(form);
    const query = String(filters.get("q") || "").trim().toLowerCase();
    const type = filters.get("type");
    const status = filters.get("status");
    const filingForm = filters.get("form");
    const tickers = new Set(rows.map((row) => row.dataset.ticker.toLowerCase()));
    const exact = tickers.has(query);
    const visible = rows.filter((row) => {
      const ticker = row.dataset.ticker.toLowerCase();
      const searchable = eventPage
        ? [ticker, row.dataset.issuer, row.dataset.date, row.cells[1].textContent].join(" ").toLowerCase()
        : filingPage ? row.dataset.search.toLowerCase() : ticker;
      const matches = (!query || (exact ? ticker === query : searchable.includes(query))) &&
        (!type || type === row.dataset.type) && (!status || status === row.dataset.status) &&
        (!filingForm || filingForm === row.dataset.form);
      row.hidden = !matches;
      return matches;
    });
    empty.hidden = visible.length > 0;
    count.textContent = eventPage || filingPage ? visible.length : new Set(visible.map((row) => row.dataset.ticker)).size;
    if (updateUrl) {
      url.search = "";
      for (const [name, value] of filters) {
        if (value) url.searchParams.set(name, value);
      }
      window.history.replaceState(null, "", url);
    }
    return visible;
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    applyFilters(true);
  });

  document.querySelector("[data-event-export]")?.addEventListener("click", (event) => {
    event.preventDefault();
    const header = ["ticker", "event_type", "event_type_label", "date", "status", "evidence_gap"];
    const values = applyFilters(true).map((row) => [
      row.dataset.ticker, row.dataset.type, row.cells[1].textContent.trim(), row.dataset.date,
      row.dataset.status, row.cells[4].textContent.trim(),
    ]);
    const csv = [header, ...values].map((line) => line.map((value) =>
      '"' + String(value).replaceAll('"', '""') + '"').join(",")).join("\r\n") + "\r\n";
    const download = document.createElement("a");
    download.href = URL.createObjectURL(new Blob([csv], {type: "text/csv;charset=utf-8"}));
    download.download = "ca-events.csv";
    download.click();
    setTimeout(() => URL.revokeObjectURL(download.href), 1000);
  });

  applyFilters();
}

