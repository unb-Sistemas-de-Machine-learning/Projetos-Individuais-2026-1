const API = "/api";
const STORAGE_KEY = "udaHabitacionalUiState";

const state = {
  rows: [],
  resumo: {},
  status: [],
  loading: false,
  chartBars: [],
  hiddenPdfs: new Set(),
  deletedPdfs: new Set(),
  hiddenStatus: new Set(),
  deletedStatus: new Set(),
};

const els = {
  apiStatus: document.getElementById("apiStatus"),
  refreshBtn: document.getElementById("refreshBtn"),
  empresaFilter: document.getElementById("empresaFilter"),
  periodoFilter: document.getElementById("periodoFilter"),
  trimestreFilter: document.getElementById("trimestreFilter"),
  scrapeEmpresa: document.getElementById("scrapeEmpresa"),
  scrapeMaxLinks: document.getElementById("scrapeMaxLinks"),
  discoverBtn: document.getElementById("discoverBtn"),
  processBtn: document.getElementById("processBtn"),
  scrapeBadge: document.getElementById("scrapeBadge"),
  scrapeOutput: document.getElementById("scrapeOutput"),
  pdfCacheDir: document.getElementById("pdfCacheDir"),
  pdfCacheCount: document.getElementById("pdfCacheCount"),
  pdfCacheList: document.getElementById("pdfCacheList"),
  kpiRegistros: document.getElementById("kpiRegistros"),
  kpiPdfsOk: document.getElementById("kpiPdfsOk"),
  kpiEmpresas: document.getElementById("kpiEmpresas"),
  kpiFalhas: document.getElementById("kpiFalhas"),
  resultCount: document.getElementById("resultCount"),
  pdfCount: document.getElementById("pdfCount"),
  statusList: document.getElementById("statusList"),
  dadosTable: document.getElementById("dadosTable"),
  metricBars: document.getElementById("metricBars"),
  overviewChart: document.getElementById("overviewChart"),
  chartTooltip: document.getElementById("chartTooltip"),
};

const numberFormat = new Intl.NumberFormat("pt-BR");
const decimalFormat = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function refreshIcons() {
  if (window.lucide) window.lucide.createIcons();
}

function loadUiState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);
    state.hiddenPdfs = new Set(saved.hiddenPdfs || []);
    state.deletedPdfs = new Set(saved.deletedPdfs || []);
    state.hiddenStatus = new Set(saved.hiddenStatus || []);
    state.deletedStatus = new Set(saved.deletedStatus || []);
  } catch {
    localStorage.removeItem(STORAGE_KEY);
  }
}

function saveUiState() {
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      hiddenPdfs: [...state.hiddenPdfs],
      deletedPdfs: [...state.deletedPdfs],
      hiddenStatus: [...state.hiddenStatus],
      deletedStatus: [...state.deletedStatus],
    })
  );
}

async function fetchJson(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.json();
}

async function postJson(path) {
  const response = await fetch(path, { method: "POST", cache: "no-store" });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`${response.status} ${response.statusText} ${detail}`.trim());
  }
  return response.json();
}

function setHealth(ok, message) {
  els.apiStatus.classList.toggle("ok", ok);
  els.apiStatus.classList.toggle("fail", !ok);
  els.apiStatus.innerHTML = `<span class="status-dot"></span>${message}`;
}

function formatNumber(value) {
  return value === null || value === undefined ? "N/A" : numberFormat.format(value);
}

function formatMoney(value) {
  return value === null || value === undefined ? "N/A" : `R$ ${decimalFormat.format(value)} mi`;
}

function formatPercent(value) {
  return value === null || value === undefined ? "N/A" : `${decimalFormat.format(value)}%`;
}

function formatBytes(value) {
  if (!value && value !== 0) return "N/A";
  const units = ["B", "KB", "MB", "GB"];
  let size = Number(value);
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  return `${decimalFormat.format(size)} ${units[unitIndex]}`;
}

function formatDate(value) {
  if (!value) return "sem data";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "sem data";
  return date.toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setOptions(select, items, firstLabel, getValue, getLabel) {
  const selected = select.value;
  select.innerHTML = `<option value="">${firstLabel}</option>`;
  for (const item of items) {
    const option = document.createElement("option");
    option.value = getValue(item);
    option.textContent = getLabel(item);
    select.appendChild(option);
  }
  if ([...select.options].some((option) => option.value === selected)) {
    select.value = selected;
  }
}

function buildConjunturaQuery() {
  const params = new URLSearchParams({ incluir_linhagem: "true" });
  const empresa = els.empresaFilter.value;
  const periodo = els.periodoFilter.value;
  const trimestre = els.trimestreFilter.value;

  if (empresa) params.set("empresa", empresa);
  if (periodo) {
    const [ano, tri] = periodo.split("-");
    params.set("ano", ano);
    params.set("trimestre", tri);
  } else if (trimestre) {
    params.set("trimestre", trimestre);
  }

  return params.toString();
}

async function loadFilters() {
  const [empresas, periodos] = await Promise.all([
    fetchJson(`${API}/conjuntura/empresas`),
    fetchJson(`${API}/conjuntura/periodos`),
  ]);

  setOptions(els.empresaFilter, empresas.empresas || [], "Todas", (empresa) => empresa, (empresa) => empresa);
  setOptions(
    els.periodoFilter,
    periodos.periodos || [],
    "Todos",
    (periodo) => `${periodo.ano}-${periodo.trimestre}`,
    (periodo) => periodo.label
  );
}

async function loadScrapingCompanies() {
  const payload = await fetchJson(`${API}/scraping/empresas`);
  setOptions(
    els.scrapeEmpresa,
    payload.empresas || [],
    "Todas",
    (empresa) => empresa.nome,
    (empresa) => empresa.nome
  );
}

function renderKpis(resumo) {
  els.kpiRegistros.textContent = formatNumber(resumo.registros_dados || 0);
  els.kpiPdfsOk.textContent = formatNumber(resumo.pdfs_sucesso || 0);
  els.kpiEmpresas.textContent = formatNumber(resumo.empresas || 0);
  els.kpiFalhas.textContent = formatNumber(resumo.pdfs_erro || 0);
}

function pdfKey(pdf) {
  return pdf.pdf_hash || pdf.arquivo || pdf.cache_url || "";
}

function statusKey(item) {
  return item.pdf_hash || `${item.empresa}-${item.pdf_url}-${item.data_processamento}`;
}

function renderPdfCache(payload) {
  els.pdfCacheDir.textContent = payload.cache_dir || "data/pdfs";
  const pdfs = (payload.pdfs || []).filter((pdf) => {
    const key = pdfKey(pdf);
    return !state.hiddenPdfs.has(key) && !state.deletedPdfs.has(key);
  });
  els.pdfCacheCount.textContent = `${formatNumber(pdfs.length)} arquivos`;

  if (!pdfs.length) {
    els.pdfCacheList.innerHTML = '<div class="empty-cell">Nenhum PDF salvo</div>';
    return;
  }

  els.pdfCacheList.innerHTML = pdfs
    .map((pdf) => {
      const key = escapeHtml(pdfKey(pdf));
      const href = escapeHtml(pdf.cache_url || "#");
      return `
        <div class="pdf-item" data-pdf-key="${key}">
          <div>
            <div class="pdf-name">${escapeHtml(pdf.arquivo)}</div>
            <div class="pdf-meta">${escapeHtml(pdf.empresa || "sem empresa")} - ${formatBytes(pdf.tamanho_bytes)}</div>
          </div>
          <div class="item-actions">
            <a class="mini-button" href="${href}" target="_blank" rel="noreferrer" title="Abrir PDF" aria-label="Abrir PDF">
              <i data-lucide="file-text"></i>
            </a>
            <button class="mini-button" type="button" data-action="hide-pdf" title="Ocultar PDF" aria-label="Ocultar PDF">
              <i data-lucide="eye-off"></i>
            </button>
            <button class="mini-button danger" type="button" data-action="delete-pdf" title="Excluir da lista" aria-label="Excluir da lista">
              <i data-lucide="trash-2"></i>
            </button>
          </div>
        </div>
      `;
    })
    .join("");
  refreshIcons();
}

async function loadPdfCache() {
  const payload = await fetchJson(`${API}/pdfs`);
  renderPdfCache(payload);
}

function renderMetricBars(payload) {
  const metrics = [
    { label: "Lancamentos", value: payload.total_lancamentos_unidades, text: `${formatNumber(payload.total_lancamentos_unidades)} un.`, group: "units", color: "" },
    { label: "Vendas", value: payload.total_vendas_unidades, text: `${formatNumber(payload.total_vendas_unidades)} un.`, group: "units", color: "blue" },
    { label: "VGV lanc.", value: payload.total_lancamentos_vgv_milhoes, text: formatMoney(payload.total_lancamentos_vgv_milhoes), group: "money", color: "amber" },
    { label: "VGV vendas", value: payload.total_vendas_vgv_milhoes, text: formatMoney(payload.total_vendas_vgv_milhoes), group: "money", color: "rose" },
  ];

  const hasValues = metrics.some((metric) => metric.value !== null && metric.value !== undefined);
  if (!hasValues) {
    els.metricBars.innerHTML = '<div class="empty-cell">Sem metricas absolutas para os filtros atuais</div>';
    return;
  }

  const maxByGroup = metrics.reduce((acc, metric) => {
    if (metric.value !== null && metric.value !== undefined) {
      acc[metric.group] = Math.max(acc[metric.group] || 0, metric.value);
    }
    return acc;
  }, {});

  els.metricBars.innerHTML = metrics
    .map((metric) => {
      const max = maxByGroup[metric.group] || 1;
      const width = metric.value ? Math.max(8, Math.round((metric.value / max) * 100)) : 0;
      return `
        <div class="bar-row">
          <span class="bar-label">${metric.label}</span>
          <span class="bar-track"><span class="bar-fill ${metric.color}" style="width:${width}%"></span></span>
          <span class="bar-value">${metric.text}</span>
        </div>
      `;
    })
    .join("");
}

function rowScore(row) {
  const values = [
    row.lancamentos_vgv_milhoes,
    row.vendas_vgv_milhoes,
    row.lancamentos_unidades,
    row.vendas_unidades,
  ].filter((value) => value !== null && value !== undefined);

  if (!values.length) return null;
  return values.reduce((sum, value) => sum + Number(value), 0);
}

function drawRoundedBar(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height);
  ctx.lineTo(x, y + height);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
  ctx.fill();
}

function drawChart(rows) {
  const canvas = els.overviewChart;
  const ctx = canvas.getContext("2d");
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(320, Math.floor(rect.width * dpr));
  canvas.height = Math.floor(280 * dpr);
  ctx.scale(dpr, dpr);

  const width = canvas.width / dpr;
  const height = canvas.height / dpr;
  ctx.clearRect(0, 0, width, height);
  state.chartBars = [];

  const styles = getComputedStyle(document.documentElement);
  const text = styles.getPropertyValue("--text").trim();
  const muted = styles.getPropertyValue("--muted").trim();
  const line = styles.getPropertyValue("--line").trim();
  const teal = styles.getPropertyValue("--teal").trim();
  const blue = styles.getPropertyValue("--blue").trim();

  const chartRows = rows
    .map((row) => ({ label: `${row.empresa} ${row.trimestre}`, value: rowScore(row) }))
    .filter((row) => row.value !== null)
    .slice(0, 8);

  const left = 28;
  const right = 18;
  const top = 24;
  const bottom = 56;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;

  ctx.strokeStyle = line;
  ctx.lineWidth = 1;
  for (let i = 0; i < 4; i += 1) {
    const y = top + (chartHeight / 3) * i;
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(width - right, y);
    ctx.stroke();
  }

  if (!chartRows.length) {
    ctx.fillStyle = muted;
    ctx.font = "14px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Sem metricas absolutas", width / 2, height / 2);
    return;
  }

  const max = Math.max(...chartRows.map((row) => row.value));
  const gap = Math.max(8, Math.min(16, chartWidth / 40));
  const barWidth = Math.max(18, (chartWidth - gap * (chartRows.length - 1)) / chartRows.length);

  chartRows.forEach((row, index) => {
    const barHeight = Math.max(12, (row.value / max) * (chartHeight - 8));
    const x = left + index * (barWidth + gap);
    const y = top + chartHeight - barHeight;
    ctx.fillStyle = index % 2 === 0 ? teal : blue;
    drawRoundedBar(ctx, x, y, barWidth, barHeight, 4);

    state.chartBars.push({ x, y, width: barWidth, height: barHeight, label: row.label, value: row.value });

    ctx.fillStyle = text;
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.textAlign = "center";
    const label = row.label.length > 15 ? `${row.label.slice(0, 14)}.` : row.label;
    ctx.fillText(label, x + barWidth / 2, height - 22);
  });
}

function handleChartPointer(event) {
  const canvas = els.overviewChart;
  const rect = canvas.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  const bar = state.chartBars.find(
    (item) => x >= item.x && x <= item.x + item.width && y >= item.y && y <= item.y + item.height
  );

  if (!bar) {
    els.chartTooltip.hidden = true;
    return;
  }

  els.chartTooltip.hidden = false;
  els.chartTooltip.style.left = `${Math.min(x + 18, rect.width - 180)}px`;
  els.chartTooltip.style.top = `${Math.max(48, y + 10)}px`;
  els.chartTooltip.innerHTML = `<strong>${escapeHtml(bar.label)}</strong><br />Score: ${formatNumber(Math.round(bar.value))}`;
}

function renderStatus(statusRows, resumo) {
  const visibleRows = statusRows.filter((item) => {
    const key = statusKey(item);
    return !state.hiddenStatus.has(key) && !state.deletedStatus.has(key);
  });
  els.pdfCount.textContent = `${formatNumber(visibleRows.length || resumo.pdfs_detectados || 0)} PDFs`;

  if (!visibleRows.length) {
    els.statusList.innerHTML = '<div class="empty-cell">Nenhum PDF no catalogo</div>';
    return;
  }

  els.statusList.innerHTML = visibleRows
    .map((item) => {
      const stateClass = item.sucesso === true ? "ok" : item.sucesso === false ? "fail" : "";
      const chipClass = item.sucesso === null || item.sucesso === undefined ? "processing" : stateClass;
      const label = item.sucesso === true ? "OK" : item.sucesso === false ? "Falha" : "Processando";
      const title = escapeHtml(item.empresa || "desconhecida");
      const url = escapeHtml(item.pdf_url || "");
      const hash = escapeHtml(item.pdf_hash || "");
      const key = escapeHtml(statusKey(item));
      const error = item.erro ? `<div class="status-error">${escapeHtml(item.erro)}</div>` : "";
      return `
        <div class="status-item" title="${url}" data-status-key="${key}">
          <span class="status-indicator ${stateClass}"></span>
          <div>
            <div class="status-title">${title}</div>
            <div class="status-meta">${hash} - ${formatDate(item.data_processamento)}</div>
            ${error}
          </div>
          <span class="status-chip ${chipClass}">${label}</span>
          <div class="item-actions">
            <button class="mini-button" type="button" data-action="hide-status" title="Ocultar item" aria-label="Ocultar item">
              <i data-lucide="eye-off"></i>
            </button>
            <button class="mini-button danger" type="button" data-action="delete-status" title="Excluir da lista" aria-label="Excluir da lista">
              <i data-lucide="trash-2"></i>
            </button>
          </div>
        </div>
      `;
    })
    .join("");
  refreshIcons();
}

function renderTable(rows) {
  els.resultCount.textContent = `${formatNumber(rows.length)} registros`;

  if (!rows.length) {
    els.dadosTable.innerHTML = '<tr><td colspan="9" class="empty-cell">Sem dados para os filtros atuais</td></tr>';
    return;
  }

  els.dadosTable.innerHTML = rows
    .map((row) => {
      const sourceHref = row.fonte_pdf_hash ? `${API}/pdfs/by-hash/${encodeURIComponent(row.fonte_pdf_hash)}` : row.fonte_pdf_url;
      const source = sourceHref
        ? `<a class="source-link" href="${escapeHtml(sourceHref)}" target="_blank" rel="noreferrer" title="Abrir fonte" aria-label="Abrir fonte"><i data-lucide="external-link"></i></a>`
        : '<span class="muted">N/A</span>';

      return `
        <tr>
          <td class="company-cell">${escapeHtml(row.empresa)}</td>
          <td>${escapeHtml(row.trimestre)}</td>
          <td>${formatNumber(row.lancamentos_unidades)}</td>
          <td>${formatMoney(row.lancamentos_vgv_milhoes)}</td>
          <td>${formatNumber(row.vendas_unidades)}</td>
          <td>${formatMoney(row.vendas_vgv_milhoes)}</td>
          <td>${formatPercent(row.vso_percentual)}</td>
          <td>${formatNumber(row.estoque_unidades)}</td>
          <td>${source}</td>
        </tr>
      `;
    })
    .join("");

  refreshIcons();
}

async function loadData() {
  if (state.loading) return;
  state.loading = true;
  els.refreshBtn.disabled = true;

  try {
    const query = buildConjunturaQuery();
    const [health, resumo, conjuntura, status] = await Promise.all([
      fetchJson(`${API}/health`),
      fetchJson(`${API}/pipeline/resumo`),
      fetchJson(`${API}/conjuntura?${query}`),
      fetchJson(`${API}/pipeline/status?limit=20`),
    ]);

    state.rows = conjuntura.dados || [];
    state.resumo = resumo || {};
    state.status = status || [];

    setHealth(health.status === "ok", "Online");
    renderKpis(state.resumo);
    renderMetricBars(conjuntura);
    renderStatus(state.status, state.resumo);
    renderTable(state.rows);
    drawChart(state.rows);
    await loadPdfCache();
  } catch (error) {
    setHealth(false, "Offline");
    els.dadosTable.innerHTML = `<tr><td colspan="9" class="empty-cell error-text">Falha ao carregar API: ${escapeHtml(error.message)}</td></tr>`;
    els.statusList.innerHTML = '<div class="empty-cell error-text">API indisponivel</div>';
    drawChart([]);
  } finally {
    state.loading = false;
    els.refreshBtn.disabled = false;
    refreshIcons();
  }
}

function scrapeQuery() {
  const params = new URLSearchParams();
  const empresa = els.scrapeEmpresa.value;
  const maxLinks = Math.min(5, Math.max(1, Number(els.scrapeMaxLinks.value || 1)));
  els.scrapeMaxLinks.value = String(maxLinks);
  params.set("max_links", String(maxLinks));
  if (empresa) params.set("empresa", empresa);
  return params.toString();
}

function setScrapeBusy(busy, label) {
  els.discoverBtn.disabled = busy;
  els.processBtn.disabled = busy;
  els.scrapeBadge.textContent = label;
}

function renderDiscovery(payload) {
  const lines = [];
  for (const group of payload.resultados || []) {
    lines.push(`[${group.empresa}] ${group.total} link(s)`);
    for (const url of group.urls || []) lines.push(`- ${url}`);
  }
  els.scrapeOutput.textContent = lines.length ? lines.join("\n") : "Nenhum link candidato encontrado";
}

function renderProcessing(payload) {
  const lines = [
    `Cache: ${payload.cache_dir}`,
    `Baixados: ${payload.total_baixados} | Processados: ${payload.total_processados} | Pulados: ${payload.total_pulados} | Erros: ${payload.total_erros}`,
  ];

  for (const group of payload.resultados || []) {
    lines.push(`\n[${group.empresa}]`);
    if (!group.pdfs.length) lines.push("- nenhum PDF baixado");
    for (const pdf of group.pdfs) {
      lines.push(`- ${pdf.status}: ${pdf.url}`);
      if (pdf.arquivo_local) lines.push(`  salvo em: ${pdf.arquivo_local}`);
      if (pdf.mensagem) lines.push(`  ${pdf.mensagem}`);
    }
  }

  els.scrapeOutput.textContent = lines.join("\n");
}

async function discoverScraping() {
  setScrapeBusy(true, "Buscando");
  els.scrapeOutput.textContent = "Buscando links nos portais RI...";
  try {
    const payload = await postJson(`${API}/scraping/descobrir?${scrapeQuery()}`);
    renderDiscovery(payload);
    setScrapeBusy(false, "Links");
  } catch (error) {
    els.scrapeOutput.textContent = `Falha no scraping: ${error.message}`;
    setScrapeBusy(false, "Erro");
  }
}

async function processScraping() {
  setScrapeBusy(true, "Processando");
  els.scrapeOutput.textContent = "Baixando PDFs e rodando o pipeline...";
  try {
    const payload = await postJson(`${API}/scraping/processar?${scrapeQuery()}`);
    renderProcessing(payload);
    setScrapeBusy(false, "Concluido");
    await loadFilters();
    await loadData();
  } catch (error) {
    els.scrapeOutput.textContent = `Falha ao processar: ${error.message}`;
    setScrapeBusy(false, "Erro");
  }
}

function handlePdfListClick(event) {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const item = button.closest("[data-pdf-key]");
  if (!item) return;
  const key = item.dataset.pdfKey;
  if (button.dataset.action === "hide-pdf") state.hiddenPdfs.add(key);
  if (button.dataset.action === "delete-pdf") state.deletedPdfs.add(key);
  saveUiState();
  loadPdfCache();
}

function handleStatusListClick(event) {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const item = button.closest("[data-status-key]");
  if (!item) return;
  const key = item.dataset.statusKey;
  if (button.dataset.action === "hide-status") state.hiddenStatus.add(key);
  if (button.dataset.action === "delete-status") state.deletedStatus.add(key);
  saveUiState();
  renderStatus(state.status, state.resumo);
}

async function init() {
  loadUiState();
  refreshIcons();
  await Promise.all([loadFilters(), loadScrapingCompanies(), loadPdfCache()]).catch(() => undefined);
  await loadData();

  els.refreshBtn.addEventListener("click", loadData);
  els.discoverBtn.addEventListener("click", discoverScraping);
  els.processBtn.addEventListener("click", processScraping);
  els.pdfCacheList.addEventListener("click", handlePdfListClick);
  els.statusList.addEventListener("click", handleStatusListClick);
  els.overviewChart.addEventListener("mousemove", handleChartPointer);
  els.overviewChart.addEventListener("mouseleave", () => {
    els.chartTooltip.hidden = true;
  });
  els.empresaFilter.addEventListener("change", loadData);
  els.periodoFilter.addEventListener("change", () => {
    if (els.periodoFilter.value) els.trimestreFilter.value = "";
    loadData();
  });
  els.trimestreFilter.addEventListener("change", () => {
    if (els.trimestreFilter.value) els.periodoFilter.value = "";
    loadData();
  });

  window.addEventListener("resize", () => drawChart(state.rows));
}

init();
