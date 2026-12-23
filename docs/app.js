const STORAGE_KEY = "subculture_schedule_done_v1";
const PREFS_KEY = "subculture_schedule_prefs_v1";

const CATEGORY_LABELS = {
  event: "이벤트",
  pickup: "픽업·모집",
  endgame: "엔드컨텐츠",
  weekly: "주간 숙제",
  maintenance: "업데이트",
  livestream: "공식 방송",
  notice: "공지",
};

const TIER_LABELS = {
  0: "고정 주기 / 큐레이션",
  1: "T1 한국어 API",
  2: "T2 외국어 API",
  3: "T3 공지 본문 파싱",
  4: "T4 웹 HTML 파싱",
};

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

const nowInit = new Date();
const savedPrefs = loadPrefs();
const state = {
  data: null,
  selectedGame: "all",
  selectedCategory: "all",
  onlyMyGames: Boolean(savedPrefs.onlyMyGames),
  myGames: Array.isArray(savedPrefs.myGames) ? savedPrefs.myGames : null,
  hideCompleted: Boolean(savedPrefs.hideCompleted),
  hidePredictions: Boolean(savedPrefs.hidePredictions),
  onlyDated: Boolean(savedPrefs.onlyDated),
  showUndated: false,
  search: "",
  view: "cards",
  calYear: nowInit.getFullYear(),
  calMonth: nowInit.getMonth(), // 0-indexed
  selectedDateKey: toKstDateKey(nowInit.toISOString()),
  doneMap: loadDoneMap(),
};

function loadPrefs() {
  try {
    return JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
  } catch {
    return {};
  }
}

function savePrefs() {
  localStorage.setItem(
    PREFS_KEY,
    JSON.stringify({
      onlyMyGames: state.onlyMyGames,
      myGames: state.myGames,
      hideCompleted: state.hideCompleted,
      hidePredictions: state.hidePredictions,
      onlyDated: state.onlyDated,
    })
  );
}

function isMyGame(gameId) {
  if (!state.onlyMyGames || !state.myGames || state.myGames.length === 0) return true;
  return state.myGames.includes(gameId);
}

function pruneDoneMap(items) {
  const validIds = new Set(items.map((it) => it.id));
  let changed = false;
  for (const id of Object.keys(state.doneMap)) {
    if (!validIds.has(id)) {
      delete state.doneMap[id];
      changed = true;
    }
  }
  if (changed) saveDoneMap();
}

let toastTimer = null;
function showToast(message, isWarn = false) {
  const el = document.getElementById("toast-banner");
  if (!el) return;
  el.textContent = message;
  el.classList.toggle("warn", Boolean(isWarn));
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.classList.add("hidden");
  }, 4200);
}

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

function toKstDateKey(isoStr) {
  if (!isoStr) return "";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(d);
  return parts; // YYYY-MM-DD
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
    return {
      label: "기간 확인 필요",
      cls: "dday-none",
      hoursLeft: Infinity,
      isUpcoming: false,
      isExpired: false,
      progress: null,
    };
  }
  const endMs = new Date(item.end_at).getTime();
  const startMs = item.start_at ? new Date(item.start_at).getTime() : endMs - 14 * 86400000;
  const diffMs = endMs - nowMs;
  const hoursLeft = diffMs / 3600000;

  if (diffMs <= 0) {
    return {
      label: "종료됨",
      cls: "dday-none",
      hoursLeft,
      isUpcoming: false,
      isExpired: true,
      progress: 100,
    };
  }

  // Not started yet (future banner / livestream / upcoming phase)
  if (item.start_at && startMs > nowMs) {
    const hoursToStart = (startMs - nowMs) / 3600000;
    const daysToStart = Math.floor(hoursToStart / 24);
    const label = hoursToStart < 24 ? `${Math.ceil(hoursToStart)}시간 후 시작` : `${daysToStart}일 후 시작`;
    return {
      label,
      cls: "dday-upcoming",
      hoursLeft,
      hoursToStart,
      isUpcoming: true,
      isExpired: false,
      progress: 0,
    };
  }

  let progress = null;
  if (endMs > startMs) {
    progress = Math.max(0, Math.min(100, ((nowMs - startMs) / (endMs - startMs)) * 100));
  }

  if (hoursLeft <= 24) {
    return { label: `D-0 (${Math.ceil(hoursLeft)}시간)`, cls: "dday-urgent", hoursLeft, isUpcoming: false, isExpired: false, progress };
  }
  const days = Math.floor(hoursLeft / 24);
  if (hoursLeft <= 72) {
    return { label: `D-${days} (${Math.floor(hoursLeft)}h)`, cls: "dday-urgent", hoursLeft, isUpcoming: false, isExpired: false, progress };
  }
  if (days <= 7) {
    return { label: `D-${days}`, cls: "dday-soon", hoursLeft, isUpcoming: false, isExpired: false, progress };
  }
  return { label: `D-${days}`, cls: "dday-safe", hoursLeft, isUpcoming: false, isExpired: false, progress };
}

function renderGameIcon(game, sizeClass = "icon-sm") {
  const src = game && game.icon_url ? game.icon_url : `assets/icons/${(game && game.id) || "genshin"}.jpg`;
  const alt = escapeHtml((game && game.name_ko) || "게임");
  return `<img class="game-icon ${sizeClass}" src="${escapeHtml(src)}" alt="${alt}" loading="lazy" onerror="this.style.display='none'" />`;
}

function renderKPIs(nowMs) {
  const items = state.data.items;
  let urgent24 = 0;
  let soon3 = 0;
  let week7 = 0;
  let active = 0;
  let doneCount = 0;

  for (const item of items) {
    if (item.category === "livestream") continue;
    if (!isMyGame(item.game_id)) continue;
    if (state.hidePredictions && item.is_prediction) continue;
    const meta = getDeadlineMeta(item, nowMs);
    if (meta.isExpired) continue;
    active++;
    if (state.doneMap[item.id]) {
      doneCount++;
      continue;
    }
    if (meta.isUpcoming) continue;
    if (meta.hoursLeft <= 24) urgent24++;
    else if (meta.hoursLeft <= 72) soon3++;
    if (meta.hoursLeft <= 7 * 24) week7++;
  }

  document.getElementById("kpi-urgent").textContent = String(urgent24);
  document.getElementById("kpi-soon3").textContent = String(soon3);
  document.getElementById("kpi-week").textContent = String(week7);
  document.getElementById("kpi-active").textContent = String(active);
  const pct = active > 0 ? Math.round((doneCount / active) * 100) : 0;
  document.getElementById("kpi-done-rate").textContent = `${pct}%`;
  document.getElementById("kpi-done-count").textContent = `${doneCount} / ${active} 완료`;
}

function renderGamePills(nowMs) {
  const container = document.getElementById("game-pills");
  const counts = {};
  let totalActive = 0;

  if (state.selectedGame !== "all" && !isMyGame(state.selectedGame)) {
    state.selectedGame = "all";
  }

  for (const item of state.data.items) {
    if (!isMyGame(item.game_id)) continue;
    if (state.hidePredictions && item.is_prediction) continue;
    if (state.selectedCategory !== "livestream" && item.category === "livestream") continue;
    if (state.selectedCategory === "livestream" && item.category !== "livestream") continue;
    const meta = getDeadlineMeta(item, nowMs);
    if (meta.isExpired && item.category !== "livestream") continue;
    totalActive++;
    counts[item.game_id] = (counts[item.game_id] || 0) + 1;
  }

  const pills = [
    `<button class="game-pill ${state.selectedGame === "all" ? "active" : ""}" data-game="all" style="--game-color:#0f172a" type="button">
      <span>전체 게임</span><span class="pill-count">${totalActive}</span>
    </button>`,
  ];

  for (const g of state.data.games) {
    if (!isMyGame(g.id)) continue;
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
    if (item.category === "livestream" && state.selectedCategory !== "livestream" && state.view !== "calendar") {
      return false;
    }
    if (meta.isExpired && item.category !== "livestream") return false;
    if (!isMyGame(item.game_id)) return false;
    if (state.selectedGame !== "all" && item.game_id !== state.selectedGame) return false;
    if (state.selectedCategory !== "all" && item.category !== state.selectedCategory) return false;
    if (state.hideCompleted && state.doneMap[item.id]) return false;
    if (state.hidePredictions && item.is_prediction) return false;
    if (state.onlyDated && !item.end_at) return false;
    if (q) {
      const hay = `${item.title} ${item.subtitle || ""} ${item.rewards_hint || ""} ${item.prediction_note || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function buildScheduleCardHtml(item, nowMs, gameMap) {
  const g = gameMap[item.game_id] || {};
  const color = getGameColor(g);
  const meta = getDeadlineMeta(item, nowMs);
  const isDone = Boolean(state.doneMap[item.id]);
  const estMark = item.is_estimated_end ? " · 추정" : "";
  const dateText = item.end_at
    ? `${formatKstShort(item.start_at)} ~ ${formatKstShort(item.end_at)}${estMark}`
    : `게시: ${formatKstShort(item.start_at)} · 종료일 원문 확인`;
  const tierInfo = TIER_LABELS[item.source_tier] || "API";
  const subtitleText = item.subtitle || (item.is_prediction && item.prediction_note ? item.prediction_note : "");

  return `
    <article class="schedule-card ${isDone ? "is-done" : ""} ${item.is_prediction ? "is-prediction" : ""}" style="--game-color:${color}">
      <div class="card-body">
        <div class="card-head">
          <div class="card-meta-left">
            ${renderGameIcon(g, "icon-md")}
            <div class="card-meta-text">
              <span class="game-name">${escapeHtml(g.name_ko || item.game_id)}</span>
              <div class="card-inline-badges">
                <span class="cat-pill-badge cat-${escapeHtml(item.category)}">${CATEGORY_LABELS[item.category] || item.category}</span>
                ${item.is_rerun ? `<span class="tag-rerun">복각</span>` : ""}
                ${item.is_prediction ? `<span class="tag-prediction" title="${escapeHtml(item.prediction_note || "유출/주기 기반 예측")}">예측</span>` : ""}
              </div>
            </div>
          </div>
          <span class="dday-badge ${meta.cls}">${meta.label}</span>
        </div>

        <div class="card-title-group">
          <h3 class="card-title" title="${escapeHtml(item.title)}">${escapeHtml(item.title)}</h3>
          ${subtitleText ? `<p class="card-subtitle" title="${escapeHtml(subtitleText)}">${escapeHtml(subtitleText)}</p>` : ""}
        </div>

        <div class="card-bottom">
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
      </div>
    </article>
  `;
}

function renderGroupedCards(items, nowMs, gameMap) {
  const container = document.getElementById("cards-view");
  const empty = document.getElementById("empty-state");
  if (items.length === 0) {
    container.innerHTML = "";
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");

  const buckets = [
    { key: "urgent", cls: "tier-urgent", title: "🔥 급히 처리해야 할 일정 (24시간 이내 마감)", items: [] },
    { key: "soon3", cls: "tier-soon3", title: "⚡ 2~3일 여유 있는 일정 (72시간 이내)", items: [] },
    { key: "week", cls: "tier-week", title: "📅 7일 이내 마감 일정", items: [] },
    { key: "later", cls: "tier-later", title: "🗓️ 7일 초과 여유 · 예정 일정", items: [] },
    { key: "undated", cls: "tier-undated", title: "📌 기간 미정 · 상시 참고", items: [] },
  ];

  for (const item of items) {
    const meta = getDeadlineMeta(item, nowMs);
    if (!item.end_at) {
      buckets[4].items.push(item);
    } else if (meta.isUpcoming || meta.hoursLeft > 7 * 24) {
      buckets[3].items.push(item);
    } else if (meta.hoursLeft <= 24) {
      buckets[0].items.push(item);
    } else if (meta.hoursLeft <= 72) {
      buckets[1].items.push(item);
    } else {
      buckets[2].items.push(item);
    }
  }

  const showUndated = state.showUndated || state.search.trim().length > 0;
  container.innerHTML = buckets
    .filter((b) => b.items.length > 0)
    .map((b) => {
      const isUndated = b.key === "undated";
      const isCollapsed = isUndated && !showUndated;
      const toggleBtn = isUndated
        ? `<button class="collapse-toggle-btn" data-toggle-undated="1" type="button">${isCollapsed ? "펼쳐보기 ▾" : "접기 ▴"}</button>`
        : "";
      return `
      <section class="urgency-group ${b.cls}">
        <div class="urgency-divider">
          <div class="urgency-divider-label">
            <span>${b.title}</span>
            <span class="urgency-divider-count">${b.items.length}</span>
          </div>
          <div class="urgency-divider-line"></div>
          ${toggleBtn}
        </div>
        ${
          isCollapsed
            ? ""
            : `<div class="cards-grid">${b.items.map((it) => buildScheduleCardHtml(it, nowMs, gameMap)).join("")}</div>`
        }
      </section>
    `;
    })
    .join("");
}

function renderCalendar(items, nowMs, gameMap) {
  const container = document.getElementById("calendar-view");
  const year = state.calYear;
  const month = state.calMonth; // 0-indexed

  // Map YYYY-MM-DD -> calendar events (deadline, start, livestream)
  const dayEvents = {};
  const addDayEv = (dateKey, kind, item) => {
    if (!dateKey) return;
    dayEvents[dateKey] = dayEvents[dateKey] || [];
    dayEvents[dateKey].push({ kind, item });
  };

  for (const item of items) {
    if (item.category === "livestream") {
      addDayEv(toKstDateKey(item.start_at), "stream", item);
      continue;
    }
    if (item.end_at) {
      addDayEv(toKstDateKey(item.end_at), "end", item);
    }
    if (item.start_at && (item.category === "pickup" || item.category === "event")) {
      const sKey = toKstDateKey(item.start_at);
      const eKey = toKstDateKey(item.end_at);
      if (sKey && sKey !== eKey) {
        addDayEv(sKey, "start", item);
      }
    }
  }

  const firstDay = new Date(year, month, 1);
  const startWeekday = firstDay.getDay(); // 0=Sun
  const gridStart = new Date(year, month, 1 - startWeekday);
  const todayKey = toKstDateKey(new Date().toISOString());

  const cellsHtml = [];
  for (let i = 0; i < 42; i++) {
    const curDate = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
    const y = curDate.getFullYear();
    const m = String(curDate.getMonth() + 1).padStart(2, "0");
    const d = String(curDate.getDate()).padStart(2, "0");
    const key = `${y}-${m}-${d}`;
    const isOther = curDate.getMonth() !== month;
    const isToday = key === todayKey;
    const isSelected = key === state.selectedDateKey;
    const evs = dayEvents[key] || [];

    const chips = evs.slice(0, 3).map(({ kind, item }) => {
      const g = gameMap[item.game_id] || {};
      const prefix = kind === "end" ? "마감" : kind === "stream" ? "공방" : "시작";
      return `
        <div class="cal-chip kind-${kind}" title="[${escapeHtml(g.name_ko || item.game_id)}] ${prefix}: ${escapeHtml(item.title)}">
          <img src="${escapeHtml(g.icon_url || `assets/icons/${item.game_id}.jpg`)}" alt="" />
          <span>${prefix}·${escapeHtml(item.title)}</span>
        </div>
      `;
    });
    if (evs.length > 3) {
      chips.push(`<div class="cal-more">+${evs.length - 3}건 더보기</div>`);
    }

    cellsHtml.push(`
      <div class="cal-cell ${isOther ? "is-other-month" : ""} ${isToday ? "is-today" : ""} ${isSelected ? "is-selected" : ""}" data-cal-day="${key}">
        <div class="cal-day-num"><span>${curDate.getDate()}</span></div>
        <div class="cal-events">${chips.join("")}</div>
      </div>
    `);
  }

  const selectedEvs = dayEvents[state.selectedDateKey] || [];
  const detailCards = selectedEvs.length
    ? `<div class="cards-grid">${selectedEvs.map(({ item }) => buildScheduleCardHtml(item, nowMs, gameMap)).join("")}</div>`
    : `<p style="color:var(--muted);font-size:0.85rem;">선택한 날짜(${escapeHtml(state.selectedDateKey)})에 시작·마감·공방 일정이 없습니다. 다른 날짜를 클릭해 보세요.</p>`;

  container.innerHTML = `
    <div class="calendar-card">
      <div class="calendar-toolbar">
        <div class="calendar-nav">
          <button class="btn-outline" id="cal-prev" type="button">◀ 이전 달</button>
          <div class="calendar-month-title">${year}년 ${month + 1}월</div>
          <button class="btn-outline" id="cal-next" type="button">다음 달 ▶</button>
          <button class="btn-outline" id="cal-today" type="button">오늘</button>
        </div>
        <div class="cal-legend">
          <span><i class="legend-dot end"></i>마감일</span>
          <span><i class="legend-dot start"></i>시작·픽업</span>
          <span><i class="legend-dot stream"></i>공방 방송</span>
        </div>
      </div>

      <div class="calendar-grid">
        <div class="cal-weekday sun">일</div>
        <div class="cal-weekday">월</div>
        <div class="cal-weekday">화</div>
        <div class="cal-weekday">수</div>
        <div class="cal-weekday">목</div>
        <div class="cal-weekday">금</div>
        <div class="cal-weekday sat">토</div>
        ${cellsHtml.join("")}
      </div>
    </div>

    <div class="cal-day-detail">
      <h3>📆 ${escapeHtml(state.selectedDateKey)} 일정 상세 (${selectedEvs.length}건)</h3>
      ${detailCards}
    </div>
  `;
}

function renderLivestreamAndCodes(nowMs, gameMap) {
  const container = document.getElementById("livestream-view");
  const q = state.search.trim().toLowerCase();

  const streams = state.data.items
    .filter((i) => i.category === "livestream")
    .filter((i) => isMyGame(i.game_id))
    .filter((i) => !state.hidePredictions || !i.is_prediction)
    .filter((i) => state.selectedGame === "all" || i.game_id === state.selectedGame)
    .filter((i) => !q || `${i.title} ${i.subtitle || ""} ${i.rewards_hint || ""}`.toLowerCase().includes(q))
    .sort((a, b) => (a.start_at || "").localeCompare(b.start_at || ""));

  const upcomingStreams = streams.filter((s) => !getDeadlineMeta(s, nowMs).isExpired);
  const pastStreams = streams.filter((s) => getDeadlineMeta(s, nowMs).isExpired).reverse();

  const codes = (state.data.redeem_codes || [])
    .filter((c) => isMyGame(c.game_id))
    .filter((c) => state.selectedGame === "all" || c.game_id === state.selectedGame)
    .filter((c) => !q || `${c.code} ${c.rewards} ${c.source_label}`.toLowerCase().includes(q));

  const activeCodes = codes.filter((c) => c.status === "active");
  const expiredCodes = codes.filter((c) => c.status !== "active");

  const renderCodeCard = (c) => {
    const g = gameMap[c.game_id] || {};
    const isExp = c.status !== "active";
    return `
      <div class="redeem-card ${isExp ? "is-expired" : ""}">
        <div class="redeem-top">
          <span class="game-chip">
            ${renderGameIcon(g, "icon-xs")}
            <strong>${escapeHtml(g.name_ko || c.game_id)}</strong>
          </span>
          <span class="dday-badge ${isExp ? "dday-none" : "dday-safe"}">${isExp ? "만료됨" : "사용 가능"}</span>
        </div>
        <div class="redeem-code-row">
          <span class="redeem-code-text">${escapeHtml(c.code)}</span>
          ${isExp ? "" : `<button class="copy-btn" data-copy-code="${escapeHtml(c.code)}" type="button">복사</button>`}
        </div>
        <div class="redeem-rewards">🎁 ${escapeHtml(c.rewards)}</div>
        <div class="redeem-foot">
          <span>${escapeHtml(c.source_label || "")}${c.note ? ` · ${escapeHtml(c.note)}` : ""}</span>
          ${c.redeem_url ? `<a class="link-btn" href="${escapeHtml(c.redeem_url)}" target="_blank" rel="noopener noreferrer">입력 페이지 ↗</a>` : ""}
        </div>
      </div>
    `;
  };

  container.innerHTML = `
    <section class="urgency-group">
      <div class="urgency-divider">
        <div class="urgency-divider-label">
          <span>📺 예정 · 예측 공방 방송 일정</span>
          <span class="urgency-divider-count">${upcomingStreams.length}</span>
        </div>
        <div class="urgency-divider-line"></div>
      </div>
      ${
        upcomingStreams.length
          ? `<div class="cards-grid">${upcomingStreams.map((s) => buildScheduleCardHtml(s, nowMs, gameMap)).join("")}</div>`
          : `<div class="empty-state">표시할 예정 공방 일정이 없습니다.</div>`
      }
    </section>

    <section class="urgency-group">
      <div class="urgency-divider">
        <div class="urgency-divider-label">
          <span>🎁 사용 가능한 리딤코드</span>
          <span class="urgency-divider-count">${activeCodes.length}</span>
        </div>
        <div class="urgency-divider-line"></div>
      </div>
      ${
        activeCodes.length
          ? `<div class="redeem-grid">${activeCodes.map(renderCodeCard).join("")}</div>`
          : `<div class="empty-state">해당 게임의 공용 리딤코드가 없습니다. (아주르 프로밀리아 한섭 등은 우편·이벤트로 직접 지급됩니다)</div>`
      }
    </section>

    ${
      pastStreams.length || expiredCodes.length
        ? `
      <section class="urgency-group">
        <div class="urgency-divider">
          <div class="urgency-divider-label">
            <span>🕒 최근 종료된 공방 및 만료 코드</span>
            <span class="urgency-divider-count">${pastStreams.length + expiredCodes.length}</span>
          </div>
          <div class="urgency-divider-line"></div>
        </div>
        ${expiredCodes.length ? `<div class="redeem-grid">${expiredCodes.map(renderCodeCard).join("")}</div>` : ""}
        ${pastStreams.length ? `<div class="cards-grid">${pastStreams.map((s) => buildScheduleCardHtml(s, nowMs, gameMap)).join("")}</div>` : ""}
      </section>
    `
        : ""
    }
  `;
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
  renderGamePills(nowMs);

  const cardsEl = document.getElementById("cards-view");
  const calEl = document.getElementById("calendar-view");
  const streamEl = document.getElementById("livestream-view");
  const emptyEl = document.getElementById("empty-state");

  if (state.selectedCategory === "livestream" && state.view === "cards") {
    cardsEl.classList.add("hidden");
    calEl.classList.add("hidden");
    emptyEl.classList.add("hidden");
    streamEl.classList.remove("hidden");
    renderLivestreamAndCodes(nowMs, gameMap);
    return;
  }

  streamEl.classList.add("hidden");
  const filtered = getFilteredItems(nowMs);

  if (state.view === "cards") {
    cardsEl.classList.remove("hidden");
    calEl.classList.add("hidden");
    renderGroupedCards(filtered, nowMs, gameMap);
  } else {
    cardsEl.classList.add("hidden");
    emptyEl.classList.add("hidden");
    calEl.classList.remove("hidden");
    renderCalendar(filtered, nowMs, gameMap);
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

function renderMyGamesModal() {
  if (!state.data) return;
  const list = document.getElementById("my-games-checklist");
  const selected = new Set(
    state.myGames && state.myGames.length > 0 ? state.myGames : state.data.games.map((g) => g.id)
  );
  list.innerHTML = state.data.games
    .map(
      (g) => `
      <label class="my-game-option">
        <input type="checkbox" name="my-game-cb" value="${escapeHtml(g.id)}" ${selected.has(g.id) ? "checked" : ""} />
        ${renderGameIcon(g, "icon-xs")}
        <span>${escapeHtml(g.name_ko)}</span>
      </label>
    `
    )
    .join("");
}

function syncToggleControls() {
  const onlyMyEl = document.getElementById("only-my-games");
  const hideCompEl = document.getElementById("hide-completed");
  const hidePredEl = document.getElementById("hide-predictions");
  const onlyDatedEl = document.getElementById("only-dated");
  if (onlyMyEl) onlyMyEl.checked = state.onlyMyGames;
  if (hideCompEl) hideCompEl.checked = state.hideCompleted;
  if (hidePredEl) hidePredEl.checked = state.hidePredictions;
  if (onlyDatedEl) onlyDatedEl.checked = state.onlyDated;
}

function bindEvents() {
  syncToggleControls();

  document.addEventListener("click", (ev) => {
    if (ev.target.closest("[data-toggle-undated]")) {
      state.showUndated = !state.showUndated;
      renderAll();
      return;
    }

    const copyBtn = ev.target.closest("[data-copy-code]");
    if (copyBtn) {
      const code = copyBtn.getAttribute("data-copy-code");
      navigator.clipboard?.writeText(code).catch(() => {});
      copyBtn.textContent = "복사됨 ✓";
      copyBtn.classList.add("copied");
      setTimeout(() => {
        copyBtn.textContent = "복사";
        copyBtn.classList.remove("copied");
      }, 1400);
      return;
    }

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
      return;
    }

    if (ev.target.id === "cal-prev") {
      if (state.calMonth === 0) {
        state.calYear--;
        state.calMonth = 11;
      } else {
        state.calMonth--;
      }
      renderAll();
      return;
    }
    if (ev.target.id === "cal-next") {
      if (state.calMonth === 11) {
        state.calYear++;
        state.calMonth = 0;
      } else {
        state.calMonth++;
      }
      renderAll();
      return;
    }
    if (ev.target.id === "cal-today") {
      const t = new Date();
      state.calYear = t.getFullYear();
      state.calMonth = t.getMonth();
      state.selectedDateKey = toKstDateKey(t.toISOString());
      renderAll();
      return;
    }

    const calCell = ev.target.closest("[data-cal-day]");
    if (calCell) {
      state.selectedDateKey = calCell.getAttribute("data-cal-day");
      renderAll();
    }
  });

  document.getElementById("only-my-games").addEventListener("change", (ev) => {
    if (ev.target.checked && (!state.myGames || state.myGames.length === 0)) {
      ev.target.checked = false;
      renderMyGamesModal();
      document.getElementById("my-games-modal").showModal();
      return;
    }
    state.onlyMyGames = ev.target.checked;
    savePrefs();
    renderAll();
  });

  document.getElementById("hide-completed").addEventListener("change", (ev) => {
    state.hideCompleted = ev.target.checked;
    savePrefs();
    renderAll();
  });

  document.getElementById("hide-predictions").addEventListener("change", (ev) => {
    state.hidePredictions = ev.target.checked;
    savePrefs();
    renderAll();
  });

  document.getElementById("only-dated").addEventListener("change", (ev) => {
    state.onlyDated = ev.target.checked;
    savePrefs();
    renderAll();
  });

  document.getElementById("search-input").addEventListener("input", (ev) => {
    state.search = ev.target.value;
    renderAll();
  });

  const myGamesModal = document.getElementById("my-games-modal");
  document.getElementById("open-my-games-btn").addEventListener("click", () => {
    renderMyGamesModal();
    myGamesModal.showModal();
  });
  document.getElementById("close-my-games-btn").addEventListener("click", () => myGamesModal.close());
  document.getElementById("select-all-games-btn").addEventListener("click", () => {
    document.querySelectorAll('input[name="my-game-cb"]').forEach((cb) => {
      cb.checked = true;
    });
  });
  document.getElementById("save-my-games-btn").addEventListener("click", () => {
    const picked = Array.from(document.querySelectorAll('input[name="my-game-cb"]:checked')).map((cb) => cb.value);
    const allCount = state.data ? state.data.games.length : 0;
    if (picked.length === 0 || picked.length === allCount) {
      state.myGames = null;
      state.onlyMyGames = false;
    } else {
      state.myGames = picked;
      state.onlyMyGames = true;
    }
    syncToggleControls();
    savePrefs();
    renderAll();
    myGamesModal.close();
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

  const refreshBtn = document.getElementById("refresh-now-btn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", () => fetchSchedules(true));
  }
}

function applyPayload(data, sourceMode, cacheStatus = "") {
  state.data = data;
  pruneDoneMap(data.items || []);
  const modeTag =
    sourceMode === "api"
      ? cacheStatus === "FALLBACK" || cacheStatus === "STALE"
        ? "백업"
        : "실시간"
      : "정적";
  document.getElementById("last-updated").textContent =
    `최근 수집 ${formatKstShort(data.generated_at)} (${modeTag})`;
  const noteEl = document.getElementById("runtime-mode-note");
  if (noteEl) {
    noteEl.textContent =
      sourceMode === "api"
        ? "서버리스/동적 서버 모드 · 접속 시 자동 갱신 및 즉시 새로고침 지원"
        : "정적 호스팅 모드 (GitHub Pages 등) · 매일 00:00 / 12:00 KST 자동 갱신";
  }
  renderAll();
}

async function fetchSchedules(forceRefresh = false) {
  const refreshBtn = document.getElementById("refresh-now-btn");
  if (refreshBtn && forceRefresh) {
    refreshBtn.disabled = true;
    refreshBtn.textContent = "수집 중...";
  }

  try {
    const apiUrl = forceRefresh ? `./api/schedules?refresh=1&t=${Date.now()}` : "./api/schedules";
    try {
      const apiResp = await fetch(apiUrl, { cache: "no-store" });
      const ct = apiResp.headers.get("content-type") || "";
      if (apiResp.ok && ct.includes("application/json")) {
        const cacheStatus = apiResp.headers.get("X-Schedule-Cache") || "";
        const apiData = await apiResp.json();
        applyPayload(apiData, "api", cacheStatus);

        if (forceRefresh) {
          if (cacheStatus === "FALLBACK" || cacheStatus === "STALE") {
            showToast("실시간 수집이 일시 지연되어 백업 데이터를 표시했습니다.", true);
          } else {
            showToast("최신 공식 일정으로 갱신했습니다.");
          }
        }

        // If cached response is older than 30 mins on initial load, trigger quiet background refresh
        if (!forceRefresh && apiData.generated_at) {
          const ageMs = Date.now() - new Date(apiData.generated_at).getTime();
          if (ageMs > 30 * 60 * 1000) {
            fetch(`./api/schedules?refresh=1&t=${Date.now()}`, { cache: "no-store" })
              .then((r) => (r.ok ? r.json().then((d) => ({ d, cs: r.headers.get("X-Schedule-Cache") || "" })) : null))
              .then((res) => {
                if (res && res.d && res.d.items) applyPayload(res.d, "api", res.cs);
              })
              .catch(() => {});
          }
        }
        return;
      }
    } catch {
      // Static hosting (GitHub Pages / file) -> fall back to static JSON
    }

    const staticResp = await fetch(`./data/schedules.json?t=${Date.now()}`, { cache: "no-store" });
    if (!staticResp.ok) throw new Error(`HTTP ${staticResp.status}`);
    const staticData = await staticResp.json();
    applyPayload(staticData, "static");
    if (forceRefresh) {
      showToast(
        "정적 호스팅 모드입니다. 최신 배포 파일을 다시 불러왔습니다. (실시간 수집은 server.py 또는 Vercel 필요)",
        true
      );
    }
  } catch (err) {
    document.getElementById("last-updated").textContent = "데이터 로드 실패";
    document.getElementById("empty-state").classList.remove("hidden");
    document.getElementById("empty-state").textContent =
      `일정 데이터를 불러오지 못했습니다: ${err.message}`;
    if (forceRefresh) {
      showToast(`갱신 실패: ${err.message}`, true);
    }
  } finally {
    if (refreshBtn) {
      refreshBtn.disabled = false;
      refreshBtn.textContent = "🔄 즉시 갱신";
    }
  }
}

async function init() {
  bindEvents();
  await fetchSchedules(false);
}

init();
