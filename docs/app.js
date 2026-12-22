const STORAGE_KEY = "subculture_schedule_done_v1";

const CATEGORY_LABELS = {
  event: "이벤트",
  pickup: "픽업·모집",
  endgame: "엔드컨텐츠",
  weekly: "주간 숙제",
  maintenance: "업데이트",
  notice: "공지",
};

const TIER_LABELS = {
  0: "고정 주기 계산",
  1: "T1 한국어 API",
  2: "T2 외국어 API",
  3: "T3 공지 본문 파싱",
  4: "T4 웹 HTML 파싱",
};

// High-contrast palette tailored for crisp light UI
const GAME_COLORS = {
  silver_palace: "#475569",
  genshin: "#0d9488",
  wuwa: "#0284c7",
  zzz: "#d97706",
  nte: "#7c3aed",
  azur_promilia: "#2563eb",
  endfield: "#ca8a04",
  ananta: "#e11d48",
};

const state = {
  data: null,
  selectedGame: "all",
  selectedCategory: "all",
  hideCompleted: false,
  onlyDated: false,
  search: "",
  view: "cards",
  doneMap: loadDoneMap(),
};

function getGameColor(game) {
  if (!game) return "#4f46e5";
  return GAME_COLORS[game.id] || game.accent_color || "#4f46e5";
}

function loadDoneMap() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

function saveDoneMap() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.doneMap));
}

function toggleDone(id) {
  if (state.doneMap[id]) {
    delete state.doneMap[id];
  } else {
    state.doneMap[id] = new Date().toISOString();
  }
  saveDoneMap();
  renderAll();
}

function formatKstShort(isoStr) {
  if (!isoStr) return "미정";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr;
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

function getDeadlineMeta(item, nowMs) {
  if (!item.end_at) {
    return { label: "기간 확인 필요", cls: "dday-none", hoursLeft: Infinity, progress: null };
  }
  const endMs = new Date(item.end_at).getTime();
  const startMs = item.start_at ? new Date(item.start_at).getTime() : endMs - 14 * 86400000;
  const diffMs = endMs - nowMs;
  const hoursLeft = diffMs / 3600000;

  let progress = null;
  if (endMs > startMs) {
    progress = Math.max(0, Math.min(100, ((nowMs - startMs) / (endMs - startMs)) * 100));
  }

  if (diffMs <= 0) {
    return { label: "종료됨", cls: "dday-none", hoursLeft, progress: 100 };
  }
  if (hoursLeft < 24) {
    return { label: `D-0 (${Math.ceil(hoursLeft)}시간)`, cls: "dday-urgent", hoursLeft, progress };
  }
  const days = Math.floor(hoursLeft / 24);
  if (hoursLeft <= 72) {
    return { label: `D-${days} (${Math.floor(hoursLeft)}h)`, cls: "dday-urgent", hoursLeft, progress };
  }
  if (days <= 7) {
    return { label: `D-${days}`, cls: "dday-soon", hoursLeft, progress };
  }
  return { label: `D-${days}`, cls: "dday-safe", hoursLeft, progress };
}

function renderKPIs(nowMs) {
  const items = state.data.items;
  let urgent48 = 0;
  let week7 = 0;
  let active = 0;
  let doneCount = 0;

  for (const item of items) {
    const meta = getDeadlineMeta(item, nowMs);
    if (meta.hoursLeft <= 0) continue;
    active++;
    if (state.doneMap[item.id]) {
      doneCount++;
      continue;
    }
    if (meta.hoursLeft <= 48) urgent48++;
    if (meta.hoursLeft <= 7 * 24) week7++;
  }

  document.getElementById("kpi-urgent").textContent = String(urgent48);
  document.getElementById("kpi-week").textContent = String(week7);
  document.getElementById("kpi-active").textContent = String(active);
  const pct = active > 0 ? Math.round((doneCount / active) * 100) : 0;
  document.getElementById("kpi-done-rate").textContent = `${pct}%`;
  document.getElementById("kpi-done-count").textContent = `${doneCount} / ${active} 완료`;
}

function renderGameIcon(game, sizeClass = "icon-sm") {
  const src = game && game.icon_url ? game.icon_url : `assets/icons/${(game && game.id) || "genshin"}.jpg`;
  const alt = escapeHtml((game && game.name_ko) || "게임");
  return `<img class="game-icon ${sizeClass}" src="${escapeHtml(src)}" alt="${alt}" loading="lazy" onerror="this.style.display='none'" />`;
}

function renderUrgentTriage(nowMs, gameMap) {
  const section = document.getElementById("urgent-section");
  const container = document.getElementById("urgent-list");
  const urgentItems = state.data.items.filter((item) => {
    if (state.doneMap[item.id]) return false;
    const meta = getDeadlineMeta(item, nowMs);
    return meta.hoursLeft > 0 && meta.hoursLeft <= 72;
  });

  if (urgentItems.length === 0) {
    section.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  section.classList.remove("hidden");
  container.innerHTML = urgentItems
    .slice(0, 8)
    .map((item) => {
      const g = gameMap[item.game_id] || {};
      const meta = getDeadlineMeta(item, nowMs);
      return `
        <div class="urgent-card">
          <div class="urgent-info">
            <div class="urgent-top">
              <span class="game-chip">
                ${renderGameIcon(g, "icon-xs")}
                ${escapeHtml(g.name_ko || item.game_id)}
              </span>
              <span class="dday-badge ${meta.cls}">${meta.label}</span>
              ${item.rewards_hint ? `<span class="reward-chip">${escapeHtml(item.rewards_hint)}</span>` : ""}
            </div>
            <div class="urgent-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</div>
          </div>
          <button class="check-btn" data-check-id="${escapeHtml(item.id)}" type="button">완료</button>
        </div>
      `;
    })
    .join("");
}

function renderGamePills(nowMs) {
  const container = document.getElementById("game-pills");
  const counts = {};
  let totalActive = 0;

  for (const item of state.data.items) {
    const meta = getDeadlineMeta(item, nowMs);
    if (meta.hoursLeft <= 0) continue;
    totalActive++;
    counts[item.game_id] = (counts[item.game_id] || 0) + 1;
  }

  const pills = [
    `<button class="game-pill ${state.selectedGame === "all" ? "active" : ""}" data-game="all" style="--game-color:#0f172a" type="button">
      <span>전체 게임</span><span class="pill-count">${totalActive}</span>
    </button>`,
  ];

  for (const g of state.data.games) {
    const cnt = counts[g.id] || 0;
    const activeCls = state.selectedGame === g.id ? "active" : "";
    const color = getGameColor(g);
    pills.push(`
      <button class="game-pill ${activeCls}" data-game="${escapeHtml(g.id)}" style="--game-color:${color}" type="button">
        ${renderGameIcon(g, "icon-xs")}
        <span>${escapeHtml(g.name_ko)}</span>
        <span class="pill-count">${cnt}</span>
      </button>
    `);
  }
  container.innerHTML = pills.join("");
}

function getFilteredItems(nowMs) {
  const q = state.search.trim().toLowerCase();
  return state.data.items.filter((item) => {
    const meta = getDeadlineMeta(item, nowMs);
    if (meta.hoursLeft <= 0) return false;
    if (state.selectedGame !== "all" && item.game_id !== state.selectedGame) return false;
    if (state.selectedCategory !== "all" && item.category !== state.selectedCategory) return false;
    if (state.hideCompleted && state.doneMap[item.id]) return false;
    if (state.onlyDated && !item.end_at) return false;
    if (q) {
      const hay = `${item.title} ${item.summary} ${item.rewards_hint}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderCards(items, nowMs, gameMap) {
  const container = document.getElementById("cards-view");
  const empty = document.getElementById("empty-state");
  if (items.length === 0) {
    container.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  container.innerHTML = items
    .map((item) => {
      const g = gameMap[item.game_id] || {};
      const color = getGameColor(g);
      const meta = getDeadlineMeta(item, nowMs);
      const isDone = Boolean(state.doneMap[item.id]);
      const estMark = item.is_estimated_end ? " · 추정 주기" : "";
      const dateText = item.end_at
        ? `${formatKstShort(item.start_at)} ~ ${formatKstShort(item.end_at)}${estMark}`
        : `게시: ${formatKstShort(item.start_at)} · 종료일 원문 확인`;
      const tierInfo = TIER_LABELS[item.source_tier] || "API";

      const bannerHtml = item.banner_url
        ? `<div class="card-banner-wrap"><img class="card-banner" src="${escapeHtml(item.banner_url)}" alt="${escapeHtml(item.title)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentElement.remove()" /></div>`
        : "";

      return `
        <article class="schedule-card ${isDone ? "is-done" : ""}" style="--game-color:${color}">
          ${bannerHtml}
          <div class="card-body">
            <div class="card-head">
              <div class="card-meta-left">
                <span class="game-chip">
                  ${renderGameIcon(g, "icon-sm")}
                  ${escapeHtml(g.name_ko || item.game_id)}
                </span>
                <span class="meta-sep">·</span>
                <span class="cat-text">${CATEGORY_LABELS[item.category] || item.category}</span>
              </div>
              <span class="dday-badge ${meta.cls}">${meta.label}</span>
            </div>

            <div class="card-title-group">
              <h3 class="card-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</h3>
              ${item.subtitle ? `<p class="card-subtitle">${escapeHtml(item.subtitle)}</p>` : ""}
            </div>

            <div class="card-date-block">
              <div class="card-dates">${escapeHtml(dateText)}</div>
              ${
                meta.progress !== null
                  ? `<div class="progress-track"><div class="progress-fill" style="width:${meta.progress.toFixed(1)}%"></div></div>`
                  : ""
              }
            </div>

            <div class="card-foot">
              ${item.rewards_hint ? `<span class="reward-chip">${escapeHtml(item.rewards_hint)}</span>` : "<span></span>"}
              <div class="card-actions">
                <a class="link-btn" href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer" title="출처: ${escapeHtml(tierInfo)}">원문 ↗</a>
                <button class="check-btn ${isDone ? "checked" : ""}" data-check-id="${escapeHtml(item.id)}" type="button">
                  ${isDone ? "✓ 완료됨" : "완료 체크"}
                </button>
              </div>
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

function renderTimeline(items, nowMs, gameMap) {
  const container = document.getElementById("timeline-view");
  const dated = items.filter((i) => i.end_at);
  if (dated.length === 0) {
    container.innerHTML = `<div class="empty-state">타임라인에 표시할 마감일 확정 일정이 없습니다.</div>`;
    return;
  }

  const windowStart = nowMs - 2 * 86400000;
  const windowEnd = nowMs + 28 * 86400000;
  const span = windowEnd - windowStart;
  const todayPct = ((nowMs - windowStart) / span) * 100;

  const header = `
    <div class="timeline-header-row">
      <div>일정 (게임 · 제목)</div>
      <div class="timeline-scale">
        <span>2일 전</span>
        <span>오늘</span>
        <span>+14일</span>
        <span>+28일</span>
      </div>
    </div>
  `;

  const rows = dated
    .slice(0, 40)
    .map((item) => {
      const g = gameMap[item.game_id] || {};
      const color = getGameColor(g);
      const s = item.start_at ? new Date(item.start_at).getTime() : windowStart;
      const e = new Date(item.end_at).getTime();
      const leftPct = Math.max(0, Math.min(98, ((Math.max(s, windowStart) - windowStart) / span) * 100));
      const rightPct = Math.max(leftPct + 2, Math.min(100, ((Math.min(e, windowEnd) - windowStart) / span) * 100));
      const widthPct = Math.max(4, rightPct - leftPct);
      const meta = getDeadlineMeta(item, nowMs);

      return `
        <div class="timeline-row">
          <div class="timeline-label" title="${escapeHtml(item.title)}">
            ${renderGameIcon(g, "icon-xs")}
            <span>${escapeHtml(item.title)}</span>
          </div>
          <div class="timeline-track">
            <div class="timeline-today" style="left:${todayPct.toFixed(1)}%"></div>
            <div class="timeline-bar" style="left:${leftPct.toFixed(1)}%;width:${widthPct.toFixed(1)}%;--game-color:${color}">
              ${meta.label}
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  container.innerHTML = header + rows;
}

function renderPipelineModal() {
  const list = document.getElementById("pipeline-report-list");
  list.innerHTML = state.data.reports
    .map((rep) => {
      const chips = rep.attempts
        .map(
          (a) =>
            `<span class="tier-chip ${a.status}" title="${escapeHtml(a.detail)}">T${a.tier} ${escapeHtml(a.label)}: ${a.status} (${a.items_found})</span>`
        )
        .join("");
      return `
        <div class="pipeline-row">
          <div class="pipeline-row-head">
            <span>${escapeHtml(rep.game_name)}</span>
            <span>실시간 ${rep.live_items}건 · 고정주기 ${rep.recurring_items}건</span>
          </div>
          <div class="tier-chips">${chips}</div>
        </div>
      `;
    })
    .join("");
}

function renderAll() {
  if (!state.data) return;
  const nowMs = Date.now();
  const gameMap = Object.fromEntries(state.data.games.map((g) => [g.id, g]));

  renderKPIs(nowMs);
  renderUrgentTriage(nowMs, gameMap);
  renderGamePills(nowMs);

  const filtered = getFilteredItems(nowMs);
  const cardsEl = document.getElementById("cards-view");
  const timelineEl = document.getElementById("timeline-view");

  if (state.view === "cards") {
    cardsEl.classList.remove("hidden");
    timelineEl.classList.add("hidden");
    renderCards(filtered, nowMs, gameMap);
  } else {
    cardsEl.classList.add("hidden");
    timelineEl.classList.remove("hidden");
    renderTimeline(filtered, nowMs, gameMap);
  }
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function bindEvents() {
  document.addEventListener("click", (ev) => {
    const checkBtn = ev.target.closest("[data-check-id]");
    if (checkBtn) {
      toggleDone(checkBtn.getAttribute("data-check-id"));
      return;
    }

    const gameBtn = ev.target.closest("[data-game]");
    if (gameBtn) {
      state.selectedGame = gameBtn.getAttribute("data-game");
      renderAll();
      return;
    }

    const catBtn = ev.target.closest("[data-cat]");
    if (catBtn) {
      state.selectedCategory = catBtn.getAttribute("data-cat");
      document.querySelectorAll(".cat-pill").forEach((el) => el.classList.remove("active"));
      catBtn.classList.add("active");
      renderAll();
      return;
    }

    const viewBtn = ev.target.closest("[data-view]");
    if (viewBtn) {
      state.view = viewBtn.getAttribute("data-view");
      document.querySelectorAll(".view-btn").forEach((el) => el.classList.remove("active"));
      viewBtn.classList.add("active");
      renderAll();
    }
  });

  document.getElementById("hide-completed").addEventListener("change", (ev) => {
    state.hideCompleted = ev.target.checked;
    renderAll();
  });

  document.getElementById("only-dated").addEventListener("change", (ev) => {
    state.onlyDated = ev.target.checked;
    renderAll();
  });

  document.getElementById("search-input").addEventListener("input", (ev) => {
    state.search = ev.target.value;
    renderAll();
  });

  const modal = document.getElementById("pipeline-modal");
  document.getElementById("open-pipeline-btn").addEventListener("click", () => {
    renderPipelineModal();
    modal.showModal();
  });
  document.getElementById("close-pipeline-btn").addEventListener("click", () => modal.close());
  document.getElementById("reset-checks-btn").addEventListener("click", () => {
    state.doneMap = {};
    saveDoneMap();
    renderAll();
    modal.close();
  });
}

async function init() {
  bindEvents();
  try {
    const resp = await fetch("./data/schedules.json", { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();
    document.getElementById("last-updated").textContent =
      `최근 수집 ${formatKstShort(state.data.generated_at)}`;
    renderAll();
  } catch (err) {
    document.getElementById("last-updated").textContent = "데이터 로드 실패";
    document.getElementById("empty-state").classList.remove("hidden");
    document.getElementById("empty-state").textContent =
      `일정 데이터(data/schedules.json)를 불러오지 못했습니다: ${err.message}`;
  }
}

init();
