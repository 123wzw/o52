const clipHistory = [];
const MAX_HISTORY = 200;

const statusDot = document.getElementById("status-dot");
const statusText = document.getElementById("status-text");
const reconnectBtn = document.getElementById("reconnect-btn");
const historyContainer = document.getElementById("clip-history");
const searchInput = document.getElementById("search-input");
const searchBtn = document.getElementById("search-btn");
const searchResults = document.getElementById("search-results");

let meltChart = null;

function init() {
  setupTabs();
  setupEventListeners();
  setupIPCListeners();
  requestStatus();
  initMeltChart();
}

function setupTabs() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`tab-${tab.dataset.tab}`).classList.add("active");
    });
  });
}

function setupEventListeners() {
  reconnectBtn.addEventListener("click", () => {
    window.clipSync.reconnect();
  });

  searchBtn.addEventListener("click", doSearch);
  searchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") doSearch();
  });

  document.getElementById("melt-analyze-btn").addEventListener("click", analyzeMeltCurve);
  document.querySelectorAll(".demo-peak").forEach((btn) => {
    btn.addEventListener("click", () => {
      const peaks = parseInt(btn.dataset.peaks, 10);
      loadDemoData(peaks);
    });
  });
}

function setupIPCListeners() {
  window.clipSync.onConnectionStatus((status) => {
    updateConnectionStatus(status);
  });

  window.clipSync.onClipSent((clip) => {
    addToHistory(clip, "sent");
  });

  window.clipSync.onClipReceived((clip) => {
    addToHistory(clip, "received");
  });

  window.clipSync.onSyncAck((ack) => {
    const last = clipHistory[0];
    if (last) {
      last.categories = ack.categories || [];
      last.entryId = ack.entry_id;
      renderHistory();
    }
  });
}

async function requestStatus() {
  const status = await window.clipSync.getStatus();
  updateConnectionStatus(status);
  document.getElementById("setting-user-id").value = status.userId;
  document.getElementById("setting-device-id").value = status.deviceId;
}

function updateConnectionStatus(status) {
  if (status.connected) {
    statusDot.className = "status-dot connected";
    statusText.textContent = `Connected (${status.userId})`;
  } else {
    statusDot.className = "status-dot disconnected";
    statusText.textContent = "Disconnected";
  }
  document.getElementById("setting-status").textContent = status.connected
    ? "Connected"
    : "Disconnected";
  document.getElementById("setting-ws-url").value = status.wsUrl || "";
}

function addToHistory(clip, direction) {
  clipHistory.unshift({
    ...clip,
    direction,
    timestamp: new Date().toLocaleTimeString(),
    categories: clip.categories || [],
  });
  if (clipHistory.length > MAX_HISTORY) clipHistory.pop();
  renderHistory();
}

function renderHistory() {
  if (clipHistory.length === 0) {
    historyContainer.innerHTML = `
      <div class="empty-state">
        <p>No clipboard activity yet</p>
        <p>Copy something to get started!</p>
      </div>`;
    return;
  }

  historyContainer.innerHTML = clipHistory.map(renderClipItem).join("");
  historyContainer.querySelectorAll(".clip-item").forEach((el) => {
    el.addEventListener("click", () => {
      const content = el.dataset.content;
      if (content) {
        navigator.clipboard.writeText(content);
      }
    });
  });
}

function renderClipItem(clip, index) {
  const typeLabel =
    clip.content_type === "text"
      ? "Text"
      : clip.content_type === "image"
      ? "Image"
      : "File Path";

  const preview =
    clip.content_type === "image"
      ? clip.metadata?.image_data
        ? `<img src="${clip.metadata.image_data}" style="max-height:60px;border-radius:4px;" />`
        : clip.content
      : escapeHtml(clip.content || "").substring(0, 300);

  const tags = (clip.categories || [])
    .map(
      (c) =>
        `<span class="tag tag-${c}">${formatCategory(c)}</span>`
    )
    .join("");

  const dirIcon = clip.direction === "sent" ? "↑" : "↓";

  return `
    <div class="clip-item" data-content="${escapeAttr(clip.content || "")}" data-index="${index}">
      <div class="clip-meta">
        <span class="clip-type">${dirIcon} ${typeLabel}</span>
        <span class="clip-time">${clip.timestamp || ""}</span>
      </div>
      <div class="clip-content">${preview}</div>
      ${tags ? `<div class="clip-tags">${tags}</div>` : ""}
    </div>`;
}

function formatCategory(cat) {
  const map = {
    code: "Code",
    url: "URL",
    email: "Email",
    phone: "Phone",
    sensitive: "Sensitive",
    ip_address: "IP",
    plain_text: "Text",
    file_path: "FilePath",
  };
  return map[cat] || cat;
}

async function doSearch() {
  const query = searchInput.value.trim();
  if (!query) return;

  searchResults.innerHTML = '<div class="empty-state"><p>Searching...</p></div>';

  const result = await window.clipSync.searchClips(query);

  if (result.error) {
    searchResults.innerHTML = `<div class="empty-state"><p>Error: ${result.error}</p></div>`;
    return;
  }

  if (!result.entries || result.entries.length === 0) {
    searchResults.innerHTML =
      '<div class="empty-state"><p>No results found</p></div>';
    return;
  }

  searchResults.innerHTML = result.entries
    .map((entry) => {
      const typeLabel = entry.content_type || "text";
      const content = escapeHtml(entry.content || "").substring(0, 300);
      const tags = (entry.categories || [])
        .map(
          (c) =>
            `<span class="tag tag-${c}">${formatCategory(c)}</span>`
        )
        .join("");
      const time = entry.created_at
        ? new Date(entry.created_at).toLocaleString()
        : "";

      return `
        <div class="clip-item" data-content="${escapeAttr(entry.content || "")}">
          <div class="clip-meta">
            <span class="clip-type">${typeLabel}</span>
            <span class="clip-time">${time}</span>
          </div>
          <div class="clip-content">${content}</div>
          ${tags ? `<div class="clip-tags">${tags}</div>` : ""}
        </div>`;
    })
    .join("");

  searchResults.querySelectorAll(".clip-item").forEach((el) => {
    el.addEventListener("click", () => {
      const content = el.dataset.content;
      if (content) navigator.clipboard.writeText(content);
    });
  });
}

function escapeHtml(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeAttr(str) {
  return str
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\n/g, " ");
}

function initMeltChart() {
  const ctx = document.getElementById("melt-chart").getContext("2d");
  meltChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Raw Fluorescence",
          data: [],
          borderColor: "rgba(102, 187, 106, 0.6)",
          backgroundColor: "rgba(102, 187, 106, 0.1)",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.3,
          yAxisID: "y1",
        },
        {
          label: "-dF/dT (Smoothed)",
          data: [],
          borderColor: "rgba(79, 195, 247, 1)",
          backgroundColor: "rgba(79, 195, 247, 0.1)",
          borderWidth: 2,
          pointRadius: 0,
          tension: 0.3,
          yAxisID: "y",
        },
        {
          label: "-dF/dT (Raw)",
          data: [],
          borderColor: "rgba(160, 160, 176, 0.3)",
          backgroundColor: "transparent",
          borderWidth: 1,
          pointRadius: 0,
          tension: 0.3,
          yAxisID: "y",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: "index",
        intersect: false,
      },
      plugins: {
        legend: {
          labels: {
            color: "#a0a0b0",
            font: { size: 11 },
          },
        },
        tooltip: {
          backgroundColor: "rgba(22, 33, 62, 0.95)",
          titleColor: "#e0e0e0",
          bodyColor: "#a0a0b0",
          borderColor: "#2a2a3e",
          borderWidth: 1,
        },
      },
      scales: {
        x: {
          title: {
            display: true,
            text: "Temperature (°C)",
            color: "#a0a0b0",
          },
          ticks: { color: "#a0a0b0", font: { size: 10 } },
          grid: { color: "rgba(42, 42, 62, 0.5)" },
        },
        y: {
          type: "linear",
          position: "left",
          title: {
            display: true,
            text: "-dF/dT",
            color: "#4fc3f7",
          },
          ticks: { color: "#a0a0b0", font: { size: 10 } },
          grid: { color: "rgba(42, 42, 62, 0.5)" },
        },
        y1: {
          type: "linear",
          position: "right",
          title: {
            display: true,
            text: "Fluorescence",
            color: "#66bb6a",
          },
          ticks: { color: "#a0a0b0", font: { size: 10 } },
          grid: { drawOnChartArea: false },
        },
      },
    },
  });
}

function parseMeltData(text) {
  const lines = text.trim().split("\n");
  const temps = [];
  const fluors = [];

  for (const line of lines) {
    const parts = line.split(/[,\t\s]+/);
    if (parts.length >= 2) {
      const t = parseFloat(parts[0]);
      const f = parseFloat(parts[1]);
      if (!isNaN(t) && !isNaN(f)) {
        temps.push(t);
        fluors.push(f);
      }
    }
  }
  return { temperatures: temps, fluorescence: fluors };
}

async function analyzeMeltCurve() {
  const rawData = document.getElementById("melt-raw-data").value;
  if (!rawData.trim()) {
    alert("Please paste some data first or load demo data");
    return;
  }

  const parsed = parseMeltData(rawData);
  if (parsed.temperatures.length < 5) {
    alert("Need at least 5 valid data points");
    return;
  }

  const request = {
    temperatures: parsed.temperatures,
    fluorescence: parsed.fluorescence,
    sample_name: document.getElementById("melt-sample-name").value,
    smooth_window: parseInt(document.getElementById("melt-smooth").value, 10),
    prominence_threshold: parseFloat(document.getElementById("melt-prominence").value),
  };

  document.getElementById("melt-results").innerHTML =
    '<div class="empty-state"><p>Analyzing...</p></div>';

  const result = await window.clipSync.analyzeMeltCurve(request);

  if (result.error) {
    document.getElementById("melt-results").innerHTML =
      `<div class="empty-state"><p>Error: ${result.error}</p></div>`;
    return;
  }

  renderMeltResult(result);
}

async function loadDemoData(numPeaks) {
  const params = {
    num_peaks: numPeaks,
    noise: 0.02,
  };

  const result = await window.clipSync.generateMeltDemo(params);

  if (result.error) {
    alert("Failed to load demo data: " + result.error);
    return;
  }

  let csv = "";
  for (let i = 0; i < result.temperatures.length; i++) {
    csv += `${result.temperatures[i]},${result.raw_fluorescence[i]}\n`;
  }
  document.getElementById("melt-raw-data").value = csv;
  document.getElementById("melt-sample-name").value = result.sample_name;

  renderMeltResult(result);
}

function renderMeltResult(result) {
  const labels = result.temperatures.map((t) => t.toFixed(1));

  meltChart.data.labels = labels;
  meltChart.data.datasets[0].data = result.raw_fluorescence;
  meltChart.data.datasets[1].data = result.smoothed_derivative;
  meltChart.data.datasets[2].data = result.negative_derivative;
  meltChart.update();

  renderPeakTable(result.peaks, result.analysis_metadata);
}

function renderPeakTable(peaks, metadata) {
  const container = document.getElementById("melt-results");

  if (!peaks || peaks.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <p>No significant peaks detected</p>
        <p style="font-size: 11px;">Try adjusting the prominence threshold</p>
      </div>`;
    return;
  }

  const peakColors = [
    "#4fc3f7",
    "#66bb6a",
    "#ffa726",
    "#ab47bc",
    "#ef5350",
  ];

  let html = `<h4>Detected Peaks (${peaks.length})</h4>`;

  if (metadata) {
    html += `<div style="font-size:11px;color:#a0a0b0;margin-bottom:12px;">
      Data points: ${metadata.data_points || "N/A"} | 
      Temp range: ${metadata.temp_range?.min?.toFixed(1) || "N/A"} - ${metadata.temp_range?.max?.toFixed(1) || "N/A"}°C
    </div>`;
  }

  html += '<table class="peak-table"><thead><tr>';
  html += "<th>#</th>";
  html += "<th>Tm (°C)</th>";
  html += "<th>Peak Height</th>";
  html += "<th>Width (°C)</th>";
  html += "<th>Range (°C)</th>";
  html += "</tr></thead><tbody>";

  peaks.forEach((peak, idx) => {
    const color = peakColors[idx % peakColors.length];
    html += `<tr>
      <td><span class="peak-marker" style="background:${color}"></span>${idx + 1}</td>
      <td><span class="peak-tm">${peak.tm}</span></td>
      <td>${peak.peak_height?.toFixed(4) || "N/A"}</td>
      <td>${peak.peak_width || "N/A"}</td>
      <td>${peak.start_temp || "N/A"} - ${peak.end_temp || "N/A"}</td>
    </tr>`;
  });

  html += "</tbody></table>";
  container.innerHTML = html;
}

init();
