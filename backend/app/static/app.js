// ProspectAI Dashboard Client Application
const API_BASE = "";

// Global State
let currentTab = "overview";
let allLeads = [];
let allCampaigns = [];
let allEmails = [];
let allConversations = [];
let currentProduct = null;
let performanceChart = null;

// Initialization
document.addEventListener("DOMContentLoaded", () => {
  lucide.createIcons();
  initSystem();
});

async function initSystem() {
  await checkHealth();
  await loadCurrentProduct();
  await loadOverviewData();
}

// ---------------- Toast Notifications ----------------
function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `pointer-events-auto flex items-center gap-2.5 px-4 py-3 rounded-xl text-xs font-semibold shadow-xl border backdrop-blur-md transition-all duration-300 transform translate-y-2 opacity-0 ${
    type === "success" ? "bg-emerald-950/90 text-emerald-300 border-emerald-500/30" :
    type === "error" ? "bg-rose-950/90 text-rose-300 border-rose-500/30" :
    type === "warning" ? "bg-amber-950/90 text-amber-300 border-amber-500/30" :
    "bg-slate-900/90 text-cyan-300 border-cyan-500/30"
  }`;

  toast.innerHTML = `
    <span class="w-2 h-2 rounded-full ${type === 'success' ? 'bg-emerald-400' : type === 'error' ? 'bg-rose-400' : type === 'warning' ? 'bg-amber-400' : 'bg-cyan-400'}"></span>
    <span>${message}</span>
  `;

  container.appendChild(toast);
  setTimeout(() => {
    toast.classList.remove("translate-y-2", "opacity-0");
  }, 10);

  setTimeout(() => {
    toast.classList.add("opacity-0", "translate-y-2");
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

// ---------------- Navigation ----------------
function switchTab(tabName) {
  currentTab = tabName;

  // Toggle active button
  document.querySelectorAll(".nav-btn").forEach(btn => {
    if (btn.dataset.tab === tabName) {
      btn.classList.add("bg-white/10", "text-white");
      btn.classList.remove("text-slate-300");
    } else {
      btn.classList.remove("bg-white/10", "text-white");
      btn.classList.add("text-slate-300");
    }
  });

  // Toggle section visibility
  const sections = ["overview", "leads", "discovery", "campaigns", "inbox", "interested", "monitor", "settings"];
  sections.forEach(s => {
    const el = document.getElementById(`tab-${s}`);
    if (el) {
      if (s === tabName) {
        el.classList.remove("hidden");
      } else {
        el.classList.add("hidden");
      }
    }
  });

  // Re-render icons and load tab data
  lucide.createIcons();

  if (tabName === "overview") loadOverviewData();
  else if (tabName === "leads") loadLeads();
  else if (tabName === "campaigns") loadCampaigns();
  else if (tabName === "inbox") loadInbox();
  else if (tabName === "interested") loadInterestedLeads();
  else if (tabName === "monitor") loadAgentsMonitor();
  else if (tabName === "settings") loadSettings();
}

// ---------------- Health & Config ----------------
async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    const data = await res.json();

    const dot = document.getElementById("ollama-dot");
    const label = document.getElementById("ollama-label");
    const testBadge = document.getElementById("test-mode-badge");

    if (data.ollama.status === "ok") {
      dot.className = "w-2 h-2 rounded-full bg-emerald-400 shadow-sm shadow-emerald-400";
      label.innerText = `Ollama Online (${data.active_model})`;
    } else {
      dot.className = "w-2 h-2 rounded-full bg-amber-400 shadow-sm shadow-amber-400";
      label.innerText = `AI Mock Fallback Active (${data.active_model})`;
    }

    if (data.test_mode) {
      testBadge.classList.remove("hidden");
    } else {
      testBadge.classList.add("hidden");
    }
  } catch (err) {
    console.error("Health check error:", err);
  }
}

// ---------------- Product Offering ----------------
async function loadCurrentProduct() {
  try {
    const res = await fetch(`${API_BASE}/api/products`);
    const products = await res.json();
    if (products.length > 0) {
      currentProduct = products[0];
      document.getElementById("sidebar-product-name").innerText = currentProduct.product_name;
      document.getElementById("sidebar-product-vp").innerText = currentProduct.value_proposition;
    }
  } catch (err) {
    console.error("Failed to load product:", err);
  }
}

function openProductModal() {
  if (currentProduct) {
    document.getElementById("prod-modal-id").value = currentProduct.id;
    document.getElementById("prod-modal-name").value = currentProduct.product_name;
    document.getElementById("prod-modal-desc").value = currentProduct.description;
    document.getElementById("prod-modal-vp").value = currentProduct.value_proposition;
    document.getElementById("prod-modal-industries").value = currentProduct.target_industries || "";
  }
  openModal("product-modal");
}

async function submitProductSave() {
  const id = document.getElementById("prod-modal-id").value;
  const payload = {
    product_name: document.getElementById("prod-modal-name").value,
    description: document.getElementById("prod-modal-desc").value,
    value_proposition: document.getElementById("prod-modal-vp").value,
    target_industries: document.getElementById("prod-modal-industries").value
  };

  try {
    const url = id ? `${API_BASE}/api/products/${id}` : `${API_BASE}/api/products`;
    const method = id ? "PUT" : "POST";
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      showToast("Product saved successfully!", "success");
      closeModal("product-modal");
      loadCurrentProduct();
    }
  } catch (err) {
    showToast("Error saving product: " + err, "error");
  }
}

// ---------------- Overview Analytics ----------------
async function loadOverviewData() {
  try {
    const res = await fetch(`${API_BASE}/api/analytics/overview`);
    const data = await res.json();

    const m = data.metrics;
    document.getElementById("metric-total-leads").innerText = m.total_leads;
    document.getElementById("metric-qualified-leads").innerText = m.qualified_leads;
    document.getElementById("metric-sent-emails").innerText = m.emails_sent;
    document.getElementById("metric-delivered-emails").innerText = m.emails_delivered;
    document.getElementById("metric-total-replies").innerText = m.replies_received;
    document.getElementById("metric-reply-rate").innerText = `${m.reply_rate}%`;
    document.getElementById("metric-positive-rate").innerText = `${m.positive_response_rate}%`;
    document.getElementById("metric-meetings").innerText = m.meetings_requested;
    document.getElementById("metric-bounce-rate").innerText = `${m.bounce_rate}%`;
    document.getElementById("metric-opt-outs").innerText = m.opt_outs;

    document.getElementById("sidebar-lead-count").innerText = m.total_leads;
    document.getElementById("sidebar-interested-count").innerText = m.meetings_requested;

    // Render Conversion Funnel
    const funnelContainer = document.getElementById("funnel-container");
    funnelContainer.innerHTML = data.funnel.map(f => `
      <div>
        <div class="flex items-center justify-between text-xs mb-1.5">
          <span class="text-[#a3a9b8] font-medium">${f.stage}</span>
          <span class="font-mono tabular-nums text-[#7a8296]">${f.count} (${f.percentage}%)</span>
        </div>
        <div class="w-full h-1.5 bg-[#1a1e28] rounded-full overflow-hidden">
          <div class="h-full bg-[#3b82f6] rounded-full" style="width: ${Math.min(100, Math.max(4, f.percentage))}%"></div>
        </div>
      </div>
    `).join("");

    // Render Performance Trend Chart
    renderChart(data.chart_data);

    // Render Recent Activity
    const activityContainer = document.getElementById("overview-activity-list");
    if (data.recent_activity.length === 0) {
      activityContainer.innerHTML = `<div class="p-4 text-center text-[#7a8296] text-xs">No recent agent actions</div>`;
    } else {
      activityContainer.innerHTML = data.recent_activity.map(a => `
        <div class="p-3 rounded-lg bg-[#1a1e28]/70 border border-white/[0.06] flex items-start gap-3 text-xs">
          <div class="w-1.5 h-1.5 rounded-full bg-[#3b82f6] mt-1.5 flex-shrink-0"></div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center justify-between gap-2">
              <span class="font-medium text-[#eef0f5] truncate">${a.title}</span>
              <span class="text-[11px] font-mono tabular-nums text-[#7a8296] flex-shrink-0">${a.timestamp}</span>
            </div>
            <p class="text-[12px] text-[#a3a9b8] mt-0.5 line-clamp-2">${a.description}</p>
          </div>
        </div>
      `).join("");
    }

    // Load active agents snapshot
    loadAgentsSnapshot();
  } catch (err) {
    console.error("Failed to load overview data:", err);
  }
}

function renderChart(chartData) {
  const ctx = document.getElementById("performanceChart");
  if (!ctx) return;

  if (performanceChart) {
    performanceChart.destroy();
  }

  const labels = chartData.map(d => d.date);
  const sentData = chartData.map(d => d.sent);
  const deliveredData = chartData.map(d => d.delivered);
  const positiveData = chartData.map(d => d.positive);

  performanceChart = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Sent",
          data: sentData,
          backgroundColor: "#3b82f6",
          borderRadius: 4
        },
        {
          label: "Delivered",
          data: deliveredData,
          backgroundColor: "#263147",
          borderRadius: 4
        },
        {
          label: "Positive Reply",
          data: positiveData,
          backgroundColor: "#4cc38a",
          borderRadius: 4
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false }
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: "#7a8296", font: { family: "JetBrains Mono", size: 11 } }
        },
        y: {
          grid: { color: "rgba(238, 240, 245, 0.06)" },
          ticks: { color: "#7a8296", font: { family: "JetBrains Mono", size: 11 }, stepSize: 1 }
        }
      }
    }
  });
}

async function loadAgentsSnapshot() {
  try {
    const res = await fetch(`${API_BASE}/api/agents/status`);
    const agents = await res.json();
    const container = document.getElementById("overview-agents-list");
    container.innerHTML = agents.slice(0, 5).map(a => `
      <div class="flex items-center justify-between p-2.5 rounded-xl bg-slate-900/50 border border-white/5 text-xs">
        <span class="font-medium text-slate-300">${a.display_name}</span>
        <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold ${
          a.status === 'running' ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/30' :
          a.status === 'error' ? 'bg-rose-500/10 text-rose-400 border border-rose-500/30' :
          'bg-slate-800 text-slate-400 border border-white/5'
        }">${a.status.toUpperCase()}</span>
      </div>
    `).join("");
  } catch (err) {
    console.error("Agents snapshot error:", err);
  }
}

// ---------------- Lead Database ----------------
async function loadLeads() {
  try {
    const res = await fetch(`${API_BASE}/api/leads?limit=200`);
    allLeads = await res.json();
    filterLeads();
  } catch (err) {
    console.error("Failed to load leads:", err);
  }
}

function filterLeads() {
  const search = document.getElementById("lead-search-input").value.toLowerCase();
  const industry = document.getElementById("lead-industry-filter").value;
  const status = document.getElementById("lead-status-filter").value;
  const minScore = parseFloat(document.getElementById("lead-min-score").value) || 0;

  const filtered = allLeads.filter(l => {
    const matchSearch = !search || 
      l.company_name.toLowerCase().includes(search) || 
      (l.business_email && l.business_email.toLowerCase().includes(search)) ||
      (l.contact_name && l.contact_name.toLowerCase().includes(search));
    const matchInd = industry === "All" || (l.industry && l.industry.toLowerCase().includes(industry.toLowerCase()));
    const matchStatus = status === "All" || l.lead_status === status;
    const matchScore = l.qualification_score >= minScore;
    return matchSearch && matchInd && matchStatus && matchScore;
  });

  renderLeadsTable(filtered);
}

function renderLeadsTable(leads) {
  const tbody = document.getElementById("leads-table-body");
  if (leads.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-8 text-center text-slate-500">No matching leads found.</td></tr>`;
    return;
  }

  tbody.innerHTML = leads.map(l => `
    <tr class="hover:bg-white/[0.02] transition">
      <td class="p-4">
        <div class="font-semibold text-slate-200">${l.company_name}</div>
        ${l.website ? `<a href="${l.website}" target="_blank" class="text-[11px] text-cyan-400 hover:underline flex items-center gap-1">${l.website.replace('https://','')} <i data-lucide="external-link" class="w-3 h-3"></i></a>` : ''}
      </td>
      <td class="p-4">
        <div class="text-slate-300">${l.industry || 'General'}</div>
        <div class="text-[11px] text-slate-500">${l.location || 'N/A'}</div>
      </td>
      <td class="p-4">
        <div class="text-slate-200">${l.contact_name || 'Operations Lead'}</div>
        <div class="text-[11px] text-slate-400">${l.business_email || 'No public email'}</div>
      </td>
      <td class="p-4">
        <span class="px-2.5 py-1 rounded-lg text-xs font-mono font-bold ${
          l.qualification_score >= 80 ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30' :
          l.qualification_score >= 50 ? 'bg-amber-500/10 text-amber-400 border border-amber-500/30' :
          'bg-slate-800 text-slate-400'
        }">${l.qualification_score.toFixed(1)}</span>
      </td>
      <td class="p-4">
        <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${
          l.lead_status === 'interested' ? 'bg-rose-500/20 text-rose-300' :
          l.lead_status === 'contacted' ? 'bg-blue-500/20 text-blue-300' :
          l.lead_status === 'qualified' ? 'bg-emerald-500/20 text-emerald-300' :
          'bg-slate-800 text-slate-400'
        }">${l.lead_status}</span>
      </td>
      <td class="p-4 text-right space-x-1">
        <button onclick="viewDossier(${l.id})" class="px-2.5 py-1 rounded-lg text-[11px] font-medium bg-white/5 hover:bg-white/10 text-slate-300 transition">Dossier</button>
        <button onclick="triggerResearch(${l.id})" class="px-2 py-1 rounded-lg text-[11px] font-medium text-cyan-400 hover:bg-cyan-500/10 transition" title="Run Company Research Agent">Research</button>
        <button onclick="triggerQualify(${l.id})" class="px-2 py-1 rounded-lg text-[11px] font-medium text-emerald-400 hover:bg-emerald-500/10 transition" title="Run Lead Qualification Agent">Score</button>
      </td>
    </tr>
  `).join("");
  lucide.createIcons();
}

async function viewDossier(leadId) {
  const lead = allLeads.find(l => l.id === leadId);
  if (!lead) return;

  document.getElementById("dossier-company-name").innerText = lead.company_name;
  document.getElementById("dossier-meta").innerText = `${lead.industry || 'General Industry'} • ${lead.location || 'Regional'}`;
  document.getElementById("dossier-summary").innerText = lead.research_summary || "No automated research summary generated yet. Click 'Research' to run the agent.";

  const painContainer = document.getElementById("dossier-pain-points");
  let points = [];
  try {
    points = JSON.parse(lead.pain_points || "[]");
  } catch (e) {
    points = lead.pain_points ? [lead.pain_points] : [];
  }

  if (points.length === 0) {
    painContainer.innerHTML = "<li>No specific pain points identified yet.</li>";
  } else {
    painContainer.innerHTML = points.map(p => `<li>${p}</li>`).join("");
  }

  document.getElementById("dossier-qualification-reason").innerText = lead.qualification_reason || `Qualification score: ${lead.qualification_score}/100`;

  openModal("dossier-modal");
}

async function triggerResearch(leadId) {
  showToast("Running Company Research Agent...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/leads/${leadId}/research`, { method: "POST" });
    if (res.ok) {
      showToast("Company Research completed!", "success");
      await loadLeads();
    }
  } catch (err) {
    showToast("Research failed: " + err, "error");
  }
}

async function triggerQualify(leadId) {
  showToast("Running Lead Qualification Agent...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/leads/${leadId}/qualify`, { method: "POST" });
    if (res.ok) {
      const q = await res.json();
      showToast(`Qualified! Score: ${q.qualification_score}/100 (${q.qualification_category})`, "success");
      await loadLeads();
    }
  } catch (err) {
    showToast("Qualification failed: " + err, "error");
  }
}

async function handleCSVUpload(event) {
  const file = event.target.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append("file", file);

  showToast("Uploading and parsing CSV prospects...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/leads/import`, {
      method: "POST",
      body: formData
    });
    const data = await res.json();
    if (res.ok) {
      showToast(`Successfully imported ${data.imported_count} leads (${data.total_parsed} parsed)!`, "success");
      loadLeads();
    } else {
      showToast(data.detail || "Upload error", "error");
    }
  } catch (err) {
    showToast("CSV import error: " + err, "error");
  }
}

function downloadLeadsCSV() {
  window.location.href = `${API_BASE}/api/leads/export/csv`;
}

// ---------------- Lead Discovery ----------------
function setDiscoveryPrompt(text) {
  document.getElementById("disc-query").value = text;
}

async function launchDiscoveryPipeline() {
  const query = document.getElementById("disc-query").value;
  if (!query || query.length < 3) {
    showToast("Please provide a search prompt describing your target audience.", "warning");
    return;
  }

  const payload = {
    query: query,
    industry: document.getElementById("disc-industry").value,
    location: document.getElementById("disc-location").value,
    target_role: document.getElementById("disc-role").value,
    max_results: parseInt(document.getElementById("disc-limit").value) || 5
  };

  const btn = document.getElementById("btn-launch-discovery");
  const pill = document.getElementById("discovery-status-pill");
  const pbar = document.getElementById("discovery-progress-bar");
  const stepText = document.getElementById("discovery-step-text");

  btn.disabled = true;
  btn.classList.add("opacity-50");
  pill.innerText = "Agents Active";
  pill.className = "text-xs px-2.5 py-1 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 animate-pulse";
  pbar.classList.remove("hidden");
  stepText.innerText = "1/3 Lead Discovery Agent searching public directories...";

  showToast("Autonomous SDR agents searching for matching prospects...", "info");

  try {
    const res = await fetch(`${API_BASE}/api/leads/discover`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();

    if (res.ok) {
      stepText.innerText = "Complete! Saving dossiers & qualification scores.";
      showToast(`Discovered and qualified ${data.discovered_count} prospects!`, "success");

      // Render results in discovery feed
      const container = document.getElementById("discovery-results-container");
      container.innerHTML = data.leads.map(l => `
        <div class="glass-card p-4 rounded-xl flex items-center justify-between">
          <div>
            <div class="font-bold text-slate-200 text-sm">${l.company_name}</div>
            <div class="text-xs text-slate-400">${l.industry} &bull; ${l.location} &bull; <span class="text-cyan-400">${l.business_email || 'Public Directory'}</span></div>
          </div>
          <div class="flex items-center gap-3">
            <span class="px-2.5 py-1 rounded-lg text-xs font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">Score: ${l.qualification_score.toFixed(1)}</span>
            <button onclick="viewDossier(${l.id})" class="px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-600/30 text-blue-300 hover:bg-blue-600/40">Dossier</button>
          </div>
        </div>
      `).join("");
      lucide.createIcons();
    } else {
      showToast("Discovery error: " + (data.detail || "Server error"), "error");
    }
  } catch (err) {
    showToast("Discovery error: " + err, "error");
  } finally {
    btn.disabled = false;
    btn.classList.remove("opacity-50");
    pill.innerText = "Idle";
    pill.className = "text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-400 border border-white/10";
    setTimeout(() => pbar.classList.add("hidden"), 3000);
  }
}

// ---------------- Campaign Manager ----------------
async function loadCampaigns() {
  try {
    const res = await fetch(`${API_BASE}/api/campaigns`);
    allCampaigns = await res.json();
    renderCampaignsGrid(allCampaigns);
    loadEmails();
  } catch (err) {
    console.error("Failed to load campaigns:", err);
  }
}

function renderCampaignsGrid(campaigns) {
  const container = document.getElementById("campaigns-grid");
  if (campaigns.length === 0) {
    container.innerHTML = `<div class="p-8 text-center text-slate-500 text-xs col-span-3">No campaigns configured. Click 'Create Campaign' to start.</div>`;
    return;
  }

  container.innerHTML = campaigns.map(c => `
    <div class="glass-panel p-6 rounded-xl flex flex-col justify-between space-y-4">
      <div>
        <div class="flex items-center justify-between mb-2">
          <span class="inline-flex items-center gap-1.5 text-xs font-mono ${
            c.campaign_status === 'active' ? 'text-[#4cc38a]' :
            c.campaign_status === 'approved' ? 'text-[#3b82f6]' :
            c.campaign_status === 'paused' ? 'text-[#e5a93c]' :
            'text-[#7a8296]'
          }">
            <span class="w-1.5 h-1.5 rounded-full ${
              c.campaign_status === 'active' ? 'bg-[#4cc38a]' :
              c.campaign_status === 'approved' ? 'bg-[#3b82f6]' :
              c.campaign_status === 'paused' ? 'bg-[#e5a93c]' :
              'bg-[#7a8296]'
            }"></span>
            ${c.campaign_status.replace('_', ' ')}
          </span>
          <span class="text-xs font-mono tabular-nums text-[#7a8296]">${c.daily_limit}/day</span>
        </div>
        <h3 class="font-medium text-[15px] text-[#eef0f5] leading-snug">${c.campaign_name}</h3>
        <p class="text-xs text-[#a3a9b8] mt-1.5 line-clamp-2">${c.target_description}</p>
        <div class="mt-3 text-xs text-[#7a8296] truncate">${c.product ? c.product.product_name : 'General'}</div>
      </div>

      <!-- Action Buttons -->
      <div class="border-t border-white/[0.08] pt-4 space-y-2">
        <div class="grid grid-cols-2 gap-2">
          ${c.campaign_status === 'pending_approval' || c.campaign_status === 'draft' ? 
            `<button onclick="approveCampaign(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#3b82f6] hover:bg-blue-500 text-white transition-colors">Approve campaign</button>` :
            c.campaign_status === 'active' ?
            `<button onclick="pauseCampaign(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#1a1e28] hover:bg-[#222736] text-[#e5a93c] border border-white/[0.08] transition-colors">Pause</button>` :
            `<button onclick="startCampaign(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#4cc38a] hover:opacity-90 text-[#07080d] transition-opacity">Start outreach</button>`
          }
          <button onclick="generateCampaignEmails(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#1a1e28] hover:bg-[#222736] text-[#eef0f5] border border-white/[0.08] transition-colors">Generate drafts</button>
        </div>

        <div class="grid grid-cols-2 gap-2">
          <button onclick="dispatchCampaignBatch(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#eef0f5] hover:bg-white text-[#0b0d14] transition-colors">Dispatch batch</button>
          <button onclick="approveAllCampaignEmails(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-[#1a1e28] hover:bg-[#222736] text-[#a3a9b8] hover:text-[#eef0f5] border border-white/[0.08] transition-colors">Approve all drafts</button>
        </div>

        <button onclick="scanFollowups(${c.id})" class="w-full h-8 rounded-lg text-xs font-medium bg-transparent hover:bg-white/[0.04] text-[#7a8296] hover:text-[#a3a9b8] transition-colors">Scan follow-ups</button>
      </div>
    </div>
  `).join("");
  lucide.createIcons();
}

async function approveAllCampaignEmails(id) {
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/approve-all-emails`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Approved ${data.approved_count} email drafts! Ready to dispatch.`, "success");
      loadEmailQueue();
      loadCampaigns();
    }
  } catch (err) {
    showToast("Error approving drafts: " + err, "error");
  }
}

async function runAutopilotNow() {
  showToast("Autopilot cycle started: generating, rating, approving & dispatching...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/agents/autopilot/run`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Autopilot finished: ${data.total_generated || 0} drafted, ${data.total_dispatched || 0} dispatched.`, "success");
      loadCampaigns();
      loadEmailQueue();
      loadOverviewData();
    } else {
      showToast("Autopilot error: " + (data.detail || "Unknown error"), "error");
    }
  } catch (err) {
    showToast("Autopilot error: " + err, "error");
  }
}

async function approveCampaign(id) {
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/approve`, { method: "POST" });
    if (res.ok) {
      showToast("Campaign approved for outreach!", "success");
      loadCampaigns();
    }
  } catch (err) {
    showToast("Approval failed: " + err, "error");
  }
}

async function startCampaign(id) {
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/start`, { method: "POST" });
    if (res.ok) {
      showToast("Campaign started! Outreach active.", "success");
      loadCampaigns();
    }
  } catch (err) {
    showToast("Error starting campaign: " + err, "error");
  }
}

async function pauseCampaign(id) {
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/pause`, { method: "POST" });
    if (res.ok) {
      showToast("Campaign paused.", "info");
      loadCampaigns();
    }
  } catch (err) {
    showToast("Error pausing: " + err, "error");
  }
}

async function generateCampaignEmails(id) {
  showToast("Email Generation Agent writing personalized drafts...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/generate-emails?max_drafts=10`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Generated ${data.drafts_generated} personalized drafts for review!`, "success");
      loadEmails();
    }
  } catch (err) {
    showToast("Generation failed: " + err, "error");
  }
}

async function dispatchCampaignBatch(id) {
  showToast("Email Outreach Agent dispatching approved emails...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/dispatch`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Dispatched ${data.dispatched} approved emails!`, "success");
      loadOverviewData();
      loadEmails();
    }
  } catch (err) {
    showToast("Dispatch error: " + err, "error");
  }
}

async function scanFollowups(id) {
  showToast("Follow-up Agent checking interval and response history...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/campaigns/${id}/scan-followups`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Created ${data.follow_ups_created} follow-up drafts!`, "success");
      loadEmails();
    }
  } catch (err) {
    showToast("Follow-up error: " + err, "error");
  }
}

function openCampaignModal() {
  const select = document.getElementById("new-camp-product");
  if (currentProduct) {
    select.innerHTML = `<option value="${currentProduct.id}">${currentProduct.product_name}</option>`;
  }
  openModal("campaign-modal");
}

async function submitNewCampaign() {
  const payload = {
    campaign_name: document.getElementById("new-camp-name").value,
    product_id: parseInt(document.getElementById("new-camp-product").value),
    target_description: document.getElementById("new-camp-target").value,
    daily_limit: parseInt(document.getElementById("new-camp-limit").value) || 20,
    min_qualification_score: parseFloat(document.getElementById("new-camp-score").value) || 50.0,
    test_mode: true
  };

  try {
    const res = await fetch(`${API_BASE}/api/campaigns`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      showToast("Campaign created successfully!", "success");
      closeModal("campaign-modal");
      loadCampaigns();
    }
  } catch (err) {
    showToast("Error creating campaign: " + err, "error");
  }
}

// ---------------- Email Drafts & Approvals ----------------
async function loadEmails() {
  try {
    const status = document.getElementById("emails-status-filter").value;
    const url = status === "All" ? `${API_BASE}/api/emails` : `${API_BASE}/api/emails?sending_status=${status}`;
    const res = await fetch(url);
    allEmails = await res.json();
    renderEmailsTable(allEmails);
  } catch (err) {
    console.error("Failed to load emails:", err);
  }
}

function renderEmailsTable(emails) {
  const tbody = document.getElementById("emails-table-body");
  if (emails.length === 0) {
    tbody.innerHTML = `<tr><td colspan="4" class="p-6 text-center text-slate-500 text-xs">No email drafts matching this status.</td></tr>`;
    return;
  }

  tbody.innerHTML = emails.map(e => `
    <tr class="hover:bg-white/[0.02] transition">
      <td class="p-3.5">
        <div class="font-semibold text-slate-200">${e.company_name || 'Prospect'}</div>
        <div class="text-[11px] text-slate-400 font-mono">${e.recipient_email || 'N/A'}</div>
      </td>
      <td class="p-3.5">
        <div class="text-slate-200 truncate max-w-xs">${e.subject}</div>
        <div class="text-[11px] text-slate-500 capitalize">${e.email_type.replace('_', ' ')}</div>
      </td>
      <td class="p-3.5">
        <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${
          e.sending_status === 'sent' ? 'bg-emerald-500/20 text-emerald-300' :
          e.sending_status === 'approved' ? 'bg-blue-500/20 text-blue-300' :
          e.sending_status === 'pending_approval' ? 'bg-amber-500/20 text-amber-300' :
          'bg-rose-500/20 text-rose-300'
        }">${e.sending_status.replace('_', ' ')}</span>
      </td>
      <td class="p-3.5 text-right space-x-1">
        <button onclick="previewEmailDraft(${e.id})" class="px-2.5 py-1 rounded-lg text-[11px] font-medium bg-white/5 hover:bg-white/10 text-cyan-300">Review</button>
        ${e.sending_status !== 'sent' ? `
          <button onclick="approveSingleEmail(${e.id})" class="px-2 py-1 rounded-lg text-[11px] font-medium text-emerald-400 hover:bg-emerald-500/10">Approve</button>
          <button onclick="sendSingleEmail(${e.id})" class="px-2 py-1 rounded-lg text-[11px] font-medium text-blue-400 hover:bg-blue-500/10">Send</button>
        ` : ''}
      </td>
    </tr>
  `).join("");
  lucide.createIcons();
}

function previewEmailDraft(id) {
  const em = allEmails.find(e => e.id === id);
  if (!em) return;

  document.getElementById("preview-email-id").value = em.id;
  document.getElementById("preview-email-recipient").innerText = `To: ${em.recipient_email || 'prospect@example.com'} (${em.company_name || 'Company'})`;
  document.getElementById("preview-email-subject").value = em.subject;
  document.getElementById("preview-email-body").value = em.body;

  openModal("email-preview-modal");
}

async function saveAndApproveDraft() {
  const id = document.getElementById("preview-email-id").value;
  const payload = {
    subject: document.getElementById("preview-email-subject").value,
    body: document.getElementById("preview-email-body").value,
    sending_status: "approved"
  };

  try {
    const res = await fetch(`${API_BASE}/api/emails/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      showToast("Email draft approved for outreach!", "success");
      closeModal("email-preview-modal");
      loadEmails();
    }
  } catch (err) {
    showToast("Update error: " + err, "error");
  }
}

async function sendDraftDirectly() {
  const id = document.getElementById("preview-email-id").value;
  await saveAndApproveDraft();
  await sendSingleEmail(id);
}

async function approveSingleEmail(id) {
  try {
    const res = await fetch(`${API_BASE}/api/emails/${id}/approve`, { method: "POST" });
    if (res.ok) {
      showToast("Email approved!", "success");
      loadEmails();
    }
  } catch (err) {
    showToast("Approval error: " + err, "error");
  }
}

async function rejectEmailDraft() {
  const id = document.getElementById("preview-email-id").value;
  try {
    const res = await fetch(`${API_BASE}/api/emails/${id}/reject`, { method: "POST" });
    if (res.ok) {
      showToast("Draft rejected and archived.", "info");
      closeModal("email-preview-modal");
      loadEmails();
    }
  } catch (err) {
    showToast("Rejection error: " + err, "error");
  }
}

async function sendSingleEmail(id) {
  showToast("Dispatching email (Safe Test Mode)...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/emails/${id}/send`, { method: "POST" });
    if (res.ok) {
      showToast("Email dispatched successfully!", "success");
      loadEmails();
      loadOverviewData();
    }
  } catch (err) {
    showToast("Send error: " + err, "error");
  }
}

// ---------------- Smart Email Inbox ----------------
async function loadInbox() {
  try {
    const res = await fetch(`${API_BASE}/api/conversations`);
    allConversations = await res.json();
    renderConversationsList(allConversations);

    // If active conversation, re-render thread
    if (allConversations.length > 0) {
      renderActiveThread(allConversations[0].id);
    }
  } catch (err) {
    console.error("Inbox load error:", err);
  }
}

function renderConversationsList(conversations) {
  const listEl = document.getElementById("conversations-list");
  if (conversations.length === 0) {
    listEl.innerHTML = `<div class="p-6 text-center text-slate-500 text-xs">No active conversations. Simulate a reply to test.</div>`;
    return;
  }

  listEl.innerHTML = conversations.map(c => `
    <div onclick="renderActiveThread(${c.id})" class="p-4 hover:bg-white/5 cursor-pointer transition">
      <div class="flex items-center justify-between mb-1">
        <span class="font-bold text-slate-200 text-xs truncate">${c.company_name || 'Prospect Company'}</span>
        <span class="text-[10px] font-mono text-slate-500">${new Date(c.latest_message_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
      </div>
      <div class="text-[11px] text-slate-400 truncate">${c.contact_name || c.business_email || 'Contact'}</div>
      <div class="mt-2 flex items-center justify-between">
        <span class="px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider ${
          c.conversation_status === 'interested' ? 'bg-rose-500/20 text-rose-300' :
          c.conversation_status === 'opt_out' ? 'bg-slate-800 text-slate-400' :
          'bg-cyan-500/20 text-cyan-300'
        }">${c.conversation_status}</span>
        <span class="text-[10px] text-slate-500">${c.messages.length} msgs</span>
      </div>
    </div>
  `).join("");
}

function renderActiveThread(convId) {
  const conv = allConversations.find(c => c.id === convId);
  const container = document.getElementById("thread-view-container");
  if (!conv) return;

  const msgs = conv.messages || [];
  const latestInbound = [...msgs].reverse().find(m => m.direction === "inbound");

  container.innerHTML = `
    <!-- Thread Header -->
    <div class="p-4 border-b border-white/10 bg-slate-900/50 flex items-center justify-between">
      <div>
        <h3 class="font-bold text-sm text-white">${conv.company_name || 'Company'}</h3>
        <p class="text-xs text-slate-400">${conv.contact_name || 'Contact'} &bull; <span class="font-mono text-cyan-300">${conv.business_email || ''}</span></p>
      </div>
      <div class="flex items-center gap-2">
        <button onclick="suppressFromThread('${conv.business_email}')" class="px-3 py-1 rounded-lg text-xs font-medium text-rose-400 hover:bg-rose-500/10 border border-rose-500/20">Suppress Prospect</button>
      </div>
    </div>

    <!-- Message Bubbles -->
    <div class="flex-1 overflow-y-auto p-4 space-y-4">
      ${msgs.map(m => `
        <div class="flex flex-col ${m.direction === 'outbound' ? 'items-end' : 'items-start'}">
          <div class="max-w-[80%] p-4 rounded-2xl text-xs leading-relaxed ${
            m.direction === 'outbound' ? 'bg-blue-600/90 text-white rounded-tr-none' : 'glass-card text-slate-200 rounded-tl-none border border-white/10'
          }">
            <div class="font-bold text-[11px] mb-1 opacity-80">${m.direction === 'outbound' ? 'You (Outbound)' : 'Prospect (Inbound)'}</div>
            <div class="whitespace-pre-wrap">${m.body}</div>
            ${m.classification ? `
              <div class="mt-2 pt-2 border-t border-white/10 flex items-center justify-between text-[10px]">
                <span class="font-semibold text-cyan-300">AI Intent: ${m.classification.toUpperCase()}</span>
                <span class="opacity-70">Confidence: ${m.classification_confidence || 'high'}</span>
              </div>
            ` : ''}
          </div>
        </div>
      `).join("")}

      <!-- AI Suggested Response Box -->
      ${latestInbound && latestInbound.ai_draft_reply && !latestInbound.reply_approved ? `
        <div class="p-4 rounded-xl bg-purple-950/40 border border-purple-500/30 space-y-2 mt-4">
          <div class="flex items-center justify-between text-xs text-purple-300 font-semibold">
            <span class="flex items-center gap-1.5"><i data-lucide="bot" class="w-4 h-4"></i> AI SDR Recommended Response</span>
            <span class="text-[10px] text-purple-400 font-mono">Requires Approval</span>
          </div>
          <p class="text-xs text-slate-200 leading-relaxed bg-slate-900/60 p-3 rounded-lg border border-purple-500/20">${latestInbound.ai_draft_reply}</p>
          <div class="flex justify-end gap-2 pt-1">
            <button onclick="approveAIDraftReply(${conv.id}, ${latestInbound.id})" class="px-4 py-1.5 rounded-lg text-xs font-semibold bg-purple-600 hover:bg-purple-500 text-white shadow-sm">
              Approve & Send Draft
            </button>
          </div>
        </div>
      ` : ''}
    </div>

    <!-- Manual Composer -->
    <div class="p-3.5 border-t border-white/10 bg-slate-900/50 flex gap-2">
      <input type="text" id="manual-reply-input" placeholder="Type a response to this prospect..." class="flex-1 glass-input px-3.5 py-2 rounded-xl text-xs">
      <button onclick="sendManualReply(${conv.id})" class="px-4 py-2 rounded-xl text-xs font-semibold bg-blue-600 hover:bg-blue-500 text-white flex items-center gap-1.5">
        <i data-lucide="send" class="w-3.5 h-3.5"></i>
        <span>Send</span>
      </button>
    </div>
  `;
  lucide.createIcons();
}

async function sendManualReply(convId) {
  const input = document.getElementById("manual-reply-input");
  const body = input.value;
  if (!body) return;

  try {
    const res = await fetch(`${API_BASE}/api/conversations/${convId}/reply`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body })
    });
    if (res.ok) {
      showToast("Reply sent to prospect!", "success");
      loadInbox();
    }
  } catch (err) {
    showToast("Error sending reply: " + err, "error");
  }
}

async function approveAIDraftReply(convId, messageId) {
  showToast("Approving and dispatching AI-suggested reply...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/conversations/${convId}/approve-draft/${messageId}`, { method: "POST" });
    if (res.ok) {
      showToast("Response approved & dispatched!", "success");
      loadInbox();
    }
  } catch (err) {
    showToast("Approval error: " + err, "error");
  }
}

async function syncGmailInbox() {
  showToast("Syncing Gmail inbox for new replies...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/conversations/sync-inbox`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      if (data.status === "error") {
        showToast("Inbox sync error: " + data.message, "error");
      } else {
        showToast(`Synced ${data.scanned || 0} emails: ${data.processed || 0} new replies, ${data.auto_replied || 0} auto-replied!`, "success");
        loadInbox();
        loadOverview();
      }
    } else {
      showToast("Inbox sync failed: " + (data.detail || "Unknown error"), "error");
    }
  } catch (err) {
    showToast("Inbox sync error: " + err, "error");
  }
}

async function suppressFromThread(email) {
  if (!email) return;
  await addSuppressedEmailExplicit(email, "Suppressed from conversation thread");
}

// ---------------- Inbound Reply Simulator ----------------
function openSimulateInboundModal() {
  const select = document.getElementById("simulate-conv-select");
  if (allConversations.length === 0) {
    showToast("No active conversations exist yet. Dispatch a campaign first.", "warning");
    return;
  }

  select.innerHTML = allConversations.map(c => `
    <option value="${c.id}">${c.company_name} (${c.contact_name || c.business_email})</option>
  `).join("");

  applySimulatePreset();
  openModal("simulate-modal");
}

function applySimulatePreset() {
  const preset = document.getElementById("simulate-preset-select").value;
  const bodyEl = document.getElementById("simulate-body");

  if (preset === "interested") {
    bodyEl.value = "Hi, this sounds very relevant to our facility operations. We run into peak energy penalties regularly. Do you have 15 minutes for a call this Thursday at 2:00 PM EST?";
  } else if (preset === "info") {
    bodyEl.value = "Thanks for reaching out. Could you share your technical datasheet and pricing overview for our engineering team to review?";
  } else if (preset === "not_interested") {
    bodyEl.value = "Thank you for the note, but we are not currently evaluating any new energy monitoring systems this year.";
  } else if (preset === "unsubscribe") {
    bodyEl.value = "Please remove our company from your contact list and unsubscribe this email.";
  } else {
    bodyEl.value = "";
  }
}

async function submitInboundSimulation() {
  const convId = document.getElementById("simulate-conv-select").value;
  const body = document.getElementById("simulate-body").value;
  if (!body) return;

  showToast("Reply Management Agent reading and classifying sentiment...", "info");
  try {
    const res = await fetch(`${API_BASE}/api/conversations/${convId}/simulate-inbound?body=${encodeURIComponent(body)}`, {
      method: "POST"
    });
    const data = await res.json();
    if (res.ok) {
      showToast(`Reply classified as '${data.classification}'!`, "success");
      closeModal("simulate-modal");
      loadInbox();
      loadOverviewData();
    }
  } catch (err) {
    showToast("Simulation error: " + err, "error");
  }
}

// ---------------- Interested Leads ----------------
async function loadInterestedLeads() {
  try {
    const res = await fetch(`${API_BASE}/api/leads?lead_status=interested`);
    const leads = await res.json();
    renderInterestedLeadsGrid(leads);
  } catch (err) {
    console.error("Failed to load interested leads:", err);
  }
}

function renderInterestedLeadsGrid(leads) {
  const container = document.getElementById("interested-leads-grid");
  if (leads.length === 0) {
    container.innerHTML = `<div class="p-8 text-center text-slate-500 text-xs col-span-3">No leads currently classified as interested. Incoming positive responses appear here automatically.</div>`;
    return;
  }

  container.innerHTML = leads.map(l => `
    <div class="glass-panel p-6 rounded-2xl border border-rose-500/25 space-y-4">
      <div class="flex items-center justify-between">
        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-rose-500/20 text-rose-300 border border-rose-500/30">High Priority Opportunity</span>
        <span class="text-xs font-mono font-bold text-emerald-400">Score: ${l.qualification_score.toFixed(1)}</span>
      </div>
      <div>
        <h3 class="font-bold text-base text-white">${l.company_name}</h3>
        <p class="text-xs text-slate-400 mt-0.5">${l.industry} &bull; ${l.location}</p>
        <div class="text-xs text-cyan-300 font-mono mt-2">${l.contact_name || 'Executive'} &bull; ${l.business_email || 'Email verified'}</div>
      </div>
      <div class="p-3 rounded-xl bg-slate-900/60 border border-white/5 text-xs text-slate-300">
        <strong class="text-slate-400 block text-[11px] mb-1">Recommended Next Action:</strong>
        ${l.lead_status === 'interested' ? 'Send calendar link and prepare tailored industrial ROI proposal.' : 'Follow up with executive brief.'}
      </div>
      <div class="pt-2">
        <button onclick="switchTab('inbox')" class="w-full py-2 rounded-xl text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white shadow-md shadow-rose-600/20 transition">
          Open Conversation Thread
        </button>
      </div>
    </div>
  `).join("");
}

// ---------------- AI Agent Monitor ----------------
async function loadAgentsMonitor() {
  try {
    const res = await fetch(`${API_BASE}/api/agents/status`);
    const agents = await res.json();

    const grid = document.getElementById("agents-monitor-grid");
    grid.innerHTML = agents.map(a => `
      <div class="glass-panel p-5 rounded-2xl border border-white/10 flex flex-col justify-between space-y-4">
        <div>
          <div class="flex items-center justify-between mb-2">
            <span class="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400 font-semibold uppercase">Agent</span>
            <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
              a.status === 'running' ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 animate-pulse' :
              a.status === 'error' ? 'bg-rose-500/20 text-rose-300' :
              'bg-slate-800 text-slate-400'
            }">${a.status}</span>
          </div>
          <h3 class="font-bold text-sm text-white">${a.display_name}</h3>
          <p class="text-[11px] text-slate-400 mt-1 line-clamp-2">${a.role}</p>
        </div>

        <div class="p-2.5 rounded-xl bg-slate-900/60 border border-white/5 text-[11px] space-y-1 font-mono">
          <div class="text-slate-500">Task: <span class="text-slate-300">${a.current_task || 'Idle'}</span></div>
          <div class="text-slate-500">Success Rate: <span class="text-emerald-400">${a.success_rate}%</span> (${a.total_runs} runs)</div>
        </div>
      </div>
    `).join("");

    loadAgentLogs();
  } catch (err) {
    console.error("Agents monitor load error:", err);
  }
}

async function loadAgentLogs() {
  try {
    const filter = document.getElementById("agent-log-filter").value;
    const res = await fetch(`${API_BASE}/api/agents/logs?agent_name=${encodeURIComponent(filter)}&limit=50`);
    const logs = await res.json();

    const tbody = document.getElementById("agent-logs-table-body");
    if (logs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-slate-500 text-xs">No audit logs recorded for this agent.</td></tr>`;
      return;
    }

    tbody.innerHTML = logs.map(l => `
      <tr class="hover:bg-white/[0.02] transition font-mono text-[11px]">
        <td class="p-3 text-slate-500 whitespace-nowrap">${new Date(l.created_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit', second:'2-digit'})}</td>
        <td class="p-3 text-cyan-400 font-semibold">${l.agent_name}</td>
        <td class="p-3 text-slate-200">${l.action}</td>
        <td class="p-3">
          <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
            l.status === 'success' ? 'bg-emerald-500/10 text-emerald-400' :
            l.status === 'failed' ? 'bg-rose-500/10 text-rose-400' :
            'bg-slate-800 text-slate-400'
          }">${l.status}</span>
        </td>
        <td class="p-3 text-slate-400 max-w-xs truncate">${l.details || ''}</td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Agent logs load error:", err);
  }
}

// ---------------- Settings & Suppression ----------------
async function loadSettings() {
  try {
    const res = await fetch(`${API_BASE}/api/settings`);
    const cfg = await res.json();

    document.getElementById("settings-ollama-url").innerText = cfg.ollama_base_url;
    document.getElementById("settings-ollama-model").innerText = cfg.ollama_model;
    document.getElementById("input-ollama-model").value = cfg.ollama_model;
    document.getElementById("input-daily-limit").value = cfg.default_daily_limit;
    document.getElementById("input-min-days").value = cfg.min_follow_up_days;
    document.getElementById("input-max-followups").value = cfg.max_follow_ups_per_lead;
    document.getElementById("input-email-provider").value = cfg.email_provider;
    document.getElementById("input-safe-test-mode").checked = Boolean(cfg.safe_test_mode);
    const autoReplyEl = document.getElementById("input-auto-reply");
    if (autoReplyEl) autoReplyEl.checked = cfg.auto_reply_enabled !== false;
    const autopilotEl = document.getElementById("input-autopilot-enabled");
    if (autopilotEl) autopilotEl.checked = cfg.autopilot_enabled !== false;
    document.getElementById("input-smtp-host").value = cfg.smtp_host || "";
    document.getElementById("input-smtp-port").value = cfg.smtp_port || 587;
    document.getElementById("input-smtp-user").value = cfg.smtp_user || "";
    document.getElementById("input-smtp-from").value = cfg.smtp_from_email || "";
    document.getElementById("input-smtp-password").value = "";

    const badge = document.getElementById("smtp-status-badge");
    if (badge) {
      if (cfg.smtp_configured) {
        badge.innerText = "Credentials Set";
        badge.className = "text-[10px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300";
      } else {
        badge.innerText = "Password Needed";
        badge.className = "text-[10px] px-2 py-0.5 rounded bg-amber-500/20 text-amber-300";
      }
    }

    loadSuppressionList();
  } catch (err) {
    console.error("Failed to load settings:", err);
  }
}

async function saveAISettings() {
  const model = document.getElementById("input-ollama-model").value;
  try {
    const res = await fetch(`${API_BASE}/api/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ollama_model: model })
    });
    if (res.ok) {
      showToast("AI Model preference updated!", "success");
      checkHealth();
    }
  } catch (err) {
    showToast("Error updating settings: " + err, "error");
  }
}

async function saveOutreachSettings() {
  const payload = {
    default_daily_limit: parseInt(document.getElementById("input-daily-limit").value),
    min_follow_up_days: parseInt(document.getElementById("input-min-days").value),
    max_follow_ups_per_lead: parseInt(document.getElementById("input-max-followups").value),
    email_provider: document.getElementById("input-email-provider").value,
    safe_test_mode: document.getElementById("input-safe-test-mode").checked,
    auto_reply_enabled: document.getElementById("input-auto-reply") ? document.getElementById("input-auto-reply").checked : true,
    autopilot_enabled: document.getElementById("input-autopilot-enabled") ? document.getElementById("input-autopilot-enabled").checked : true,
    smtp_host: document.getElementById("input-smtp-host").value.trim(),
    smtp_port: parseInt(document.getElementById("input-smtp-port").value) || 587,
    smtp_user: document.getElementById("input-smtp-user").value.trim(),
    smtp_from_email: document.getElementById("input-smtp-from").value.trim()
  };

  const pwd = document.getElementById("input-smtp-password").value.trim();
  if (pwd) {
    payload.smtp_password = pwd;
  }

  try {
    const res = await fetch(`${API_BASE}/api/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      showToast("Outreach & SMTP settings saved!", "success");
      await loadSettings();
      checkHealth();
    } else {
      const err = await res.json();
      showToast("Error: " + (err.detail || "Failed to save"), "error");
    }
  } catch (err) {
    showToast("Error saving outreach rules: " + err, "error");
  }
}

async function testSmtpConnection() {
  const badge = document.getElementById("smtp-status-badge");
  if (badge) {
    badge.innerText = "Testing...";
    badge.className = "text-[10px] px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300";
  }
  try {
    const res = await fetch(`${API_BASE}/api/settings/test-smtp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({})
    });
    const data = await res.json();
    if (res.ok) {
      showToast(data.message || "SMTP login verified!", "success");
      if (badge) {
        badge.innerText = "Connected";
        badge.className = "text-[10px] px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300";
      }
    } else {
      showToast(data.detail || "SMTP verification failed", "error");
      if (badge) {
        badge.innerText = "Auth Failed";
        badge.className = "text-[10px] px-2 py-0.5 rounded bg-rose-500/20 text-rose-300";
      }
    }
  } catch (err) {
    showToast("Error testing SMTP: " + err, "error");
  }
}

async function loadSuppressionList() {
  try {
    const res = await fetch(`${API_BASE}/api/settings/suppression`);
    const list = await res.json();
    const tbody = document.getElementById("suppression-table-body");

    if (list.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="p-4 text-center text-slate-500 text-xs">No emails in global suppression list.</td></tr>`;
      return;
    }

    tbody.innerHTML = list.map(s => `
      <tr class="hover:bg-white/[0.02] transition">
        <td class="p-3 font-mono text-rose-300">${s.email_address}</td>
        <td class="p-3 text-slate-400 capitalize">${s.reason.replace('_', ' ')}</td>
        <td class="p-3 text-slate-500 font-mono text-[11px]">${new Date(s.created_at).toLocaleDateString()}</td>
        <td class="p-3 text-right">
          <button onclick="removeSuppressedEmail('${s.email_address}')" class="text-xs text-slate-400 hover:text-white hover:underline">Unblock</button>
        </td>
      </tr>
    `).join("");
  } catch (err) {
    console.error("Suppression load error:", err);
  }
}

async function addSuppressedEmail() {
  const email = document.getElementById("input-suppress-email").value;
  if (!email || !email.includes("@")) {
    showToast("Please enter a valid email to block.", "warning");
    return;
  }
  await addSuppressedEmailExplicit(email, "manual_admin_block");
  document.getElementById("input-suppress-email").value = "";
}

async function addSuppressedEmailExplicit(email, reason) {
  try {
    const res = await fetch(`${API_BASE}/api/settings/suppression?email=${encodeURIComponent(email)}&reason=${encodeURIComponent(reason)}`, {
      method: "POST"
    });
    if (res.ok) {
      showToast(`Added ${email} to suppression list!`, "success");
      loadSuppressionList();
    }
  } catch (err) {
    showToast("Suppression error: " + err, "error");
  }
}

async function removeSuppressedEmail(email) {
  try {
    const res = await fetch(`${API_BASE}/api/settings/suppression/${encodeURIComponent(email)}`, {
      method: "DELETE"
    });
    if (res.ok) {
      showToast(`Removed ${email} from suppression list!`, "info");
      loadSuppressionList();
    }
  } catch (err) {
    showToast("Error removing suppression: " + err, "error");
  }
}

// ---------------- Modal Helpers ----------------
function openModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.remove("hidden");
  lucide.createIcons();
}

function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.add("hidden");
}
