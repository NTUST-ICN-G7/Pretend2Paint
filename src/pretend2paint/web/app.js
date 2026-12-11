"use strict";

const $ = (id) => document.getElementById(id);
const board = $("board");
const stages = {
  lobby: "🏠 等待大廳", deal: "🎲 發題中", drawing: "✏️ 一般玩家作畫", spy_action: "🕵️ 間諜作畫",
  voting: "🗳️ 投票", spy_guess: "🕵️ 間諜猜詞", reveal: "🏁 回合公開", round_end: "🏁 回合結束",
};
// 和電腦版同一組頭像色（ui/_lobby_window.py）與畫筆色盤（ui/canvas_widget.py）。
const AVATAR_COLORS = ["#2EA8F0", "#FF7A59", "#22B07D", "#A78BFA", "#D99A00", "#EC4899", "#14B8A6", "#6366F1"];
const PALETTE = ["#111827", "#64748B", "#EF4444", "#F97316", "#FACC15", "#22C55E",
                 "#14B8A6", "#3B82F6", "#6366F1", "#A855F7", "#EC4899", "#92400E"];
// 題庫的提示是「Fruit（水果）」這種中英對照類別；網頁是中文介面，只顯示中文那半。
function localWord(value) {
  const match = /^(.+?)\s*（([^）]+)）$/.exec((value || "").trim());
  return match ? match[2] : value;
}
let token = "";
let state = null;
let working = false;
let requestError = "";
let connectionError = "";
let strokes = [];
let points = 0;
let pointer = null;
let lastKey = "";
let deadline = null;
let autoSent = false;
let drawingBusy = false;
let issuedAfter = 0;
let lobbyKey = "";
let galleryKey = "";
let resultKey = "";
let tool = "pen";
let chosenVote = null;
const MAX_STROKES = 2000;
const MAX_POINTS = 5000;
const GRID_W = 160;
const GRID_H = 120;

function show(id, yes) { $(id).hidden = !yes; }
function text(id, value) {
  if ($(id).textContent !== value) $(id).textContent = value;
}

async function api(path, body = {}, keepalive = false) {
  const headers = {"Content-Type": "application/json"};
  const requestToken = token;
  if (requestToken) headers.Authorization = "Bearer " + requestToken;
  const controller = new AbortController();
  const timer = keepalive ? null : setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch(path, {
      method: "POST", headers, body: JSON.stringify(body), cache: "no-store", keepalive,
      signal: controller.signal,
    });
    const data = await response.json();
    if (!response.ok) {
      if (response.status === 401 && token === requestToken) {
        token = "";
        state = null;
        resetCanvas();
      }
      throw new Error(data.error || "連線失敗");
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

function resetCanvas() {
  strokes = [];
  points = 0;
  pointer = null;
  autoSent = false;
  drawingBusy = false;
  issuedAfter = 0;
  const reference = $("reference");
  reference.getContext("2d").clearRect(0, 0, reference.width, reference.height);
  paintBoard();
}

function resize(canvas, source) {
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const ratio = Math.min(devicePixelRatio || 1, 3);
  const width = Math.round(rect.width * ratio);
  const height = Math.round(rect.height * ratio);
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, width, height);
  for (const stroke of source || []) {
    ctx.strokeStyle = stroke.color;
    ctx.fillStyle = stroke.color;
    ctx.lineWidth = stroke.width * width;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    const [x, y] = stroke.points[0];
    if (stroke.points.length === 1) {
      ctx.arc(x * width, y * height, ctx.lineWidth / 2, 0, 2 * Math.PI);
      ctx.fill();
      continue;
    }
    ctx.moveTo(x * width, y * height);
    for (const [px, py] of stroke.points.slice(1)) ctx.lineTo(px * width, py * height);
    ctx.stroke();
  }
}

function paintBoard() {
  resize(board, strokes);
  if (state?.view?.reference) resize($("reference"), state.view.reference.strokes);
}

const observer = new ResizeObserver(paintBoard);
observer.observe(board);
observer.observe($("reference"));

function list(id, values) {
  const holder = $(id);
  const signature = JSON.stringify(values);
  if (holder.dataset.signature === signature) return;
  holder.dataset.signature = signature;
  holder.replaceChildren(...values.map((value) => {
    const li = document.createElement("li");
    li.textContent = value;
    return li;
  }));
}

function playerChips(players, me) {
  const holder = $("players");
  const signature = JSON.stringify([players, me]);
  if (holder.dataset.signature === signature) return;
  holder.dataset.signature = signature;
  holder.replaceChildren(...players.map((p, index) => {
    const li = document.createElement("li");
    if (p.id === me) li.className = "me";
    const avatar = document.createElement("span");
    avatar.className = "avatar";
    avatar.style.background = AVATAR_COLORS[index % AVATAR_COLORS.length];
    avatar.textContent = (p.nickname.trim()[0] || "?").toUpperCase();
    const score = document.createElement("span");
    score.className = "score";
    score.textContent = p.score + " 分";
    li.append(avatar, document.createTextNode(p.nickname + (p.id === me ? "（你）" : "")), score);
    return li;
  }));
}

function buildSwatches() {
  for (const color of PALETTE) {
    const swatch = document.createElement("button");
    swatch.type = "button";
    swatch.className = "swatch";
    swatch.style.background = color;
    swatch.dataset.color = color;
    swatch.setAttribute("aria-label", "顏色 " + color);
    swatch.addEventListener("click", () => { $("ink").value = color.toLowerCase(); markSwatch(); });
    $("swatches").append(swatch);
  }
  $("ink").value = PALETTE[0].toLowerCase();
  markSwatch();
}

function markSwatch() {
  for (const swatch of $("swatches").children) {
    swatch.classList.toggle("active", swatch.dataset.color.toLowerCase() === $("ink").value.toLowerCase());
  }
}

function roomList(rooms) {
  const list = $("rooms");
  const signature = JSON.stringify(rooms);
  if (list.dataset.signature === signature) return;
  list.dataset.signature = signature;
  list.replaceChildren(...rooms.map((room) => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    button.textContent = "🏠 " + room.name + " · 房號 " + room.code + " · " + room.players + " 人";
    button.addEventListener("click", () => {
      if (!$("nickname").value.trim()) return $("nickname").focus();
      command("join", {nickname: $("nickname").value, room: room.id});
    });
    row.append(button);
    return row;
  }));
}

function drawEnabled(view = state?.view) {
  return !!view && !view.waiting && !view.game_over &&
    ((view.phase === "drawing" && view.my_role === "civilian") ||
     (view.phase === "spy_action" && view.my_role === "spy"));
}

function accepted(view) { return view?.drawing_result?.[1] === true; }

function editing() {
  const view = state?.view;
  return drawEnabled(view) && !working && !drawingBusy && !view.drawing_pending &&
    !accepted(view) && (deadline === null || performance.now() < deadline);
}

function canvasPoint(event) {
  const rect = board.getBoundingClientRect();
  const clip = (n) => Math.max(0, Math.min(1, n));
  return [clip((event.clientX - rect.left) / rect.width),
          clip((event.clientY - rect.top) / rect.height)];
}

// 水桶填滿：跟電腦版 ui/bucket_fill.py 同一個做法。把畫布切成小格，
// 找出跟點到的格子同顏色、連在一起的區域，每一列用一條水平線塗滿。
function rasterize() {
  const grid = new Array(GRID_W * GRID_H).fill(null);
  for (const stroke of strokes) {
    const reach = stroke.width * GRID_W / 2 + 0.35;
    const pts = stroke.points.map(([x, y]) => [x * GRID_W, y * GRID_H]);
    const segments = pts.length === 1 ? [[pts[0], pts[0]]] : pts.slice(1).map((q, i) => [pts[i], q]);
    for (const [[ax, ay], [bx, by]] of segments) {
      const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
      const c0 = Math.max(0, Math.floor(Math.min(ax, bx) - reach));
      const c1 = Math.min(GRID_W - 1, Math.floor(Math.max(ax, bx) + reach));
      const r0 = Math.max(0, Math.floor(Math.min(ay, by) - reach));
      const r1 = Math.min(GRID_H - 1, Math.floor(Math.max(ay, by) + reach));
      for (let r = r0; r <= r1; r++) {
        for (let c = c0; c <= c1; c++) {
          const px = c + 0.5, py = r + 0.5;
          const t = len2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2)) : 0;
          const ex = ax + t * dx - px, ey = ay + t * dy - py;
          if (ex * ex + ey * ey <= reach * reach) grid[r * GRID_W + c] = stroke.color;
        }
      }
    }
  }
  return grid;
}

function bucketFill([x, y], color) {
  const grid = rasterize();
  const start = Math.min(GRID_H - 1, Math.floor(y * GRID_H)) * GRID_W +
    Math.min(GRID_W - 1, Math.floor(x * GRID_W));
  const target = grid[start];
  if (target === color) return [];
  const seen = new Uint8Array(GRID_W * GRID_H);
  const queue = [start];
  seen[start] = 1;
  while (queue.length) {
    const cell = queue.pop();
    const r = Math.floor(cell / GRID_W), c = cell % GRID_W;
    for (const [nr, nc] of [[r - 1, c], [r + 1, c], [r, c - 1], [r, c + 1]]) {
      if (nr < 0 || nr >= GRID_H || nc < 0 || nc >= GRID_W) continue;
      const next = nr * GRID_W + nc;
      if (!seen[next] && grid[next] === target) { seen[next] = 1; queue.push(next); }
    }
  }
  const round = (n) => Math.round(n * 10000) / 10000;
  const rows = [];
  for (let r = 0; r < GRID_H; r++) {
    let c = 0;
    while (c < GRID_W) {
      if (!seen[r * GRID_W + c]) { c++; continue; }
      const left = c;
      while (c < GRID_W && seen[r * GRID_W + c]) c++;
      const cy = round((r + 0.5) / GRID_H);
      rows.push({color, width: round(1.15 / GRID_W),
                 points: [[round((left + 0.5) / GRID_W), cy], [round((c - 0.5) / GRID_W), cy]]});
    }
  }
  return rows;
}

function setTool(next) {
  tool = next;
  $("pen").classList.toggle("active", tool === "pen");
  $("fill").classList.toggle("active", tool === "fill");
  $("pen").setAttribute("aria-pressed", tool === "pen");
  $("fill").setAttribute("aria-pressed", tool === "fill");
}

board.addEventListener("pointerdown", (event) => {
  if (!editing() || pointer !== null || strokes.length >= MAX_STROKES || points >= MAX_POINTS) return;
  event.preventDefault();
  if (tool === "fill") {
    const rows = bucketFill(canvasPoint(event), $("ink").value);
    const used = rows.length * 2;
    if (!rows.length) return;
    if (strokes.length + rows.length > MAX_STROKES || points + used > MAX_POINTS) {
      requestError = "畫面太複雜，這一塊填不下了";
      render();
      return;
    }
    strokes.push(...rows);
    points += used;
    paintBoard();
    return;
  }
  pointer = event.pointerId;
  board.setPointerCapture(pointer);
  strokes.push({color: $("ink").value, width: 0.008, points: [canvasPoint(event)]});
  points += 1;
  paintBoard();
});
board.addEventListener("pointermove", (event) => {
  if (event.pointerId !== pointer || !editing() || points >= MAX_POINTS) return;
  event.preventDefault();
  strokes[strokes.length - 1].points.push(canvasPoint(event));
  points += 1;
  paintBoard();
});
for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
  board.addEventListener(event, (e) => { if (e.pointerId === pointer) pointer = null; });
}

function fillPictures(id, items, options = [], safe = null) {
  const holder = $(id);
  holder.replaceChildren();
  for (const item of items) {
    const figure = document.createElement("figure");
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-label", item.label);
    const caption = document.createElement("figcaption");
    caption.textContent = item.label + (item.label === safe ? " · 清白畫作" : "") +
      (item.nickname ? " · " + item.nickname + " · " + item.votes + " 票" : "");
    figure.append(canvas, caption);
    figure.dataset.label = item.label;
    if (options.includes(item.label)) {
      figure.classList.add("choosable");
      const badge = document.createElement("p");
      badge.className = "badge";
      badge.textContent = "✓ 已選這張";
      const pick = document.createElement("button");
      pick.className = "secondary pick";
      pick.textContent = "選 " + item.label;
      const choose = () => {
        if (state?.view?.vote_state !== "open") return;
        chosenVote = item.label;
        render();
      };
      pick.addEventListener("click", choose);
      canvas.addEventListener("click", choose);
      figure.append(badge, pick);
    }
    holder.append(figure);
    const responsive = new ResizeObserver(() => {
      if (!canvas.isConnected) return responsive.disconnect();
      resize(canvas, item.drawing.strokes);
    });
    responsive.observe(canvas);
  }
}

function render() {
  const view = state?.view;
  show("pairing", !token);
  show("landing", !!token && !state?.me);
  show("game", !!state?.me);
  show("leave", !!state?.me);
  const error = requestError || connectionError || state?.error || "";
  show("error", !!error);
  text("error", error);
  if (token && !state?.me) {
    roomList(state?.rooms || []);
    show("no-rooms", !(state?.rooms || []).length);
  }
  if (!state?.me) {
    delete document.body.dataset.tone;
    text("secret-label", "");
    text("secret-word", "");
    text("details", "");
    $("pictures").replaceChildren();
    $("revealed").replaceChildren();
    galleryKey = resultKey = lobbyKey = "";
    return;
  }
  const phase = view?.phase || "lobby";
  text("phase", view?.game_over ? "遊戲結束" : stages[phase] || "等待");
  text("room", "房號 " + state.code + (state.room_port ? " · 手動查房 " +
    location.hostname + ":" + state.room_port : ""));
  playerChips(view?.players || [], state.me);
  const secret = !!view?.my_text && !view.game_over;
  show("secret", secret);
  if (secret && view.my_role === "spy") document.body.dataset.tone = "spy";
  else delete document.body.dataset.tone;
  text("secret-label", secret ? (view.my_role === "spy" ? "🕵️ 你是間諜 · 你的提示" : "🎨 一般玩家 · 你的題目") : "");
  text("secret-word", secret ? state.words?.my_text || localWord(view.my_text) : "");
  show("lobby", phase === "lobby");
  show("settings", !!view?.is_owner && phase === "lobby");
  show("start", !!view?.is_owner && phase === "lobby");
  show("lobby-note", !view?.is_owner && phase === "lobby");
  $("start").disabled = !view?.can_start || working;
  if (phase === "lobby" && view?.settings) {
    const key = JSON.stringify([state.host, view.settings]);
    if (lobbyKey !== key) {
      lobbyKey = key;
      $("rounds").value = view.settings.rounds;
      $("draw-time").value = view.settings.phase_seconds.drawing;
    }
  }
  show("drawing", drawEnabled(view));
  document.body.classList.toggle("drawing-now", drawEnabled(view));
  show("reference", !!view?.reference && drawEnabled(view));
  show("reference-title", !$("reference").hidden);
  if (drawEnabled(view)) paintBoard();
  const showGallery = !!view?.gallery.length && ["voting", "spy_guess"].includes(phase);
  show("gallery", showGallery);
  const voteOpen = showGallery && phase === "voting" && view.vote_state === "open";
  if (!voteOpen) chosenVote = null;
  if (chosenVote && !view.vote_options.includes(chosenVote)) chosenVote = null;
  show("vote-bar", voteOpen);
  show("abstain", voteOpen);
  $("cast").disabled = !chosenVote || working;
  text("cast", chosenVote ? "確定投給 " + chosenVote : "先點一張畫作");
  text("vote-state", phase !== "voting" || !showGallery ? "" :
    view.vote_state === "voted" ? "已投給 " + view.my_vote + "，等其他人投票……" :
    view.vote_state === "abstained" ? "你已棄票，等其他人投票……" :
    view.vote_state === "open" ? "點一張你覺得是間諜畫的，再按確定投票" : "");
  if (showGallery) {
    const key = JSON.stringify([lastKey, view.gallery, view.vote_options, view.safe_label]);
    if (key !== galleryKey) {
      galleryKey = key;
      fillPictures("pictures", view.gallery, phase === "voting" ? view.vote_options : [],
                   view.safe_label);
    }
    const marked = view.vote_state === "voted" ? view.my_vote : chosenVote;
    for (const figure of $("pictures").children) {
      figure.classList.toggle("selected", figure.dataset.label === marked);
      const badge = figure.querySelector(".badge");
      if (badge) badge.textContent = view.vote_state === "voted" ? "✓ 已投這張" : "✓ 已選這張";
      const pick = figure.querySelector(".pick");
      if (pick) pick.hidden = view.vote_state !== "open";
    }
  } else if (galleryKey) {
    $("pictures").replaceChildren();
    galleryKey = "";
  }
  show("guess", !!view?.must_guess && phase === "spy_guess");
  show("result", !!view?.last_round || !!view?.game_over);
  show("next", !!view?.can_next_round && !view?.game_over);
  if (view?.last_round || view?.game_over) {
    const endings = {finished: "🏆 遊戲結束", host_left: "😢 房主已離線", not_enough_players: "😢 人數不足"};
    text("summary", endings[view.game_over] || "🏁 本局結果");
    text("details", view.reveal ? "答案：" + (state.words?.answer || view.reveal.answer) +
      (view.reveal.hint ? " · 間諜的提示：" + (state.words?.hint || localWord(view.reveal.hint)) : "") +
      (view.reveal.spy_guess ? " · 間諜猜：" + view.reveal.spy_guess : "") :
      (view.last_round?.status === "void_disconnect" ? "玩家離線，本局作廢。"
        : view.snapshot_round == null ? "尚無分數紀錄。" : "分數截至第 " + view.snapshot_round + " 局。"));
    const names = new Map(view.players.map((p) => [p.id, p.nickname]));
    const medals = ["🥇", "🥈", "🥉"];
    list("ranking", view.ranking.map(([id, score, rank]) => (medals[rank - 1] || "第 " + rank + " 名") + " " +
      (names.get(id) || id) + " · " + score + " 分" +
      (view.last_round?.total_delta[id] != null ? " · 本局 " + view.last_round.total_delta[id] : "")));
    const key = JSON.stringify(view.reveal?.items || []);
    if (key !== resultKey) {
      resultKey = key;
      fillPictures("revealed", view.reveal?.items || []);
    }
  } else if (resultKey) {
    $("revealed").replaceChildren();
    resultKey = "";
    text("details", "");
  }
  updateTime();
}

function updateTime() {
  const remaining = deadline === null ? null : Math.max(0, deadline - performance.now());
  text("timer", remaining === null ? "" : Math.ceil(remaining / 1000) + " 秒");
  const view = state?.view;
  const pending = drawingBusy || !!view?.drawing_pending;
  $("clear").disabled = !editing();
  $("submit").disabled = !editing();
  if (drawEnabled(view)) {
    text("drawing-state", requestError ? "送出失敗：" + requestError :
      pending ? "送出中，等待房主確認" :
      accepted(view) ? "畫作已送出" :
      view.drawing_result?.[1] === false
        ? (view.my_submitted ? "本次提交未接受，先前已接受的畫作仍保留" : "本次提交未接受")
        : remaining === 0 ? "作畫時間已結束" : "");
    if (remaining === 0 && !autoSent && !working) {
      autoSent = true;
      if (!pending && !accepted(view)) void submitDrawing(true);
    }
  }
  const waitingFor = {deal: "正在發題……", drawing: "一般玩家正在畫圖……",
                      spy_action: "間諜正在畫圖……", review: "正在審查畫作……",
                      voting: "其他玩家正在投票……", spy_guess: "間諜正在猜答案……"};
  show("waiting-card", !!view && (view.waiting || (view.phase === "voting" && !view.gallery.length)) && !view.game_over);
  text("waiting", waitingFor[view?.phase] || "請稍候……");
}

function apply(next) {
  if (state && next.revision < state.revision) return;
  const view = next.view;
  const key = JSON.stringify([next.me, view?.attempt_id, view?.phase]);
  state = next;
  if (lastKey !== key) {
    lastKey = key;
    resetCanvas();
    deadline = null;
  }
  if (next.seconds === null) deadline = null;
  else {
    const measured = performance.now() + next.seconds * 1000;
    deadline = deadline === null ? measured : Math.min(deadline, measured);
  }
  const knownReq = Math.max(view?.drawing_pending || 0, view?.drawing_result?.[0] || 0);
  if (knownReq > issuedAfter || next.error) drawingBusy = false;
  render();
}

async function command(action, payload = {}) {
  if (working || !token) return false;
  working = true;
  requestError = "";
  render();
  try {
    await api("/api/action", {action, payload});
    apply(await api("/api/state"));
    return true;
  } catch (error) {
    requestError = error.message;
    render();
    return false;
  } finally {
    working = false;
    render();
  }
}

async function submitDrawing(auto = false) {
  if ((!auto && !editing()) || working || drawingBusy || !drawEnabled()) return;
  const view = state.view;
  issuedAfter = Math.max(view.drawing_pending || 0, view.drawing_result?.[0] || 0);
  drawingBusy = true;
  if (!await command("draw", {drawing: {strokes}, attempt: view.attempt_id, phase: view.phase})) {
    drawingBusy = false;
    render();
  }
}

$("pair-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (working) return;
  working = true;
  requestError = "";
  try {
    token = (await api("/api/pair", {code: $("code").value.trim()})).token;
    $("code").value = "";
    apply(await api("/api/state"));
  } catch (error) { requestError = error.message; }
  finally { working = false; render(); }
});
$("create-form").addEventListener("submit", (event) => {
  event.preventDefault();
  command("create", {name: $("name").value, nickname: $("nickname").value});
});
$("join-form").addEventListener("submit", (event) => {
  event.preventDefault();
  command("join", {room: $("address").value, nickname: $("nickname").value});
});
$("settings").addEventListener("submit", (event) => {
  event.preventDefault();
  command("settings", {rounds: Number($("rounds").value),
                       phase_seconds: {drawing: Number($("draw-time").value)}});
});
$("guess").addEventListener("submit", (event) => {
  event.preventDefault();
  command("guess", {text: $("word").value});
});
$("clear").addEventListener("click", () => {
  if (!editing()) return;
  strokes = []; points = 0; pointer = null; paintBoard();
});
$("submit").addEventListener("click", () => submitDrawing());
$("start").addEventListener("click", () => command("start"));
$("leave").addEventListener("click", () => command("leave"));
$("abstain").addEventListener("click", () => command("vote", {label: null}));
$("cast").addEventListener("click", () => {
  if (chosenVote) command("vote", {label: chosenVote});
});
$("pen").addEventListener("click", () => setTool("pen"));
$("ink").addEventListener("input", markSwatch);
buildSwatches();
$("fill").addEventListener("click", () => setTool("fill"));
$("next").addEventListener("click", () => command("next"));

async function poll() {
  if (token && !working) {
    const currentToken = token;
    try {
      const next = await api("/api/state", state ? {revision: state.revision} : {});
      if (token !== currentToken) return;
      if (Object.prototype.hasOwnProperty.call(next, "view")) apply(next);
      const reconnecting = connectionError;
      connectionError = "";
      if (reconnecting) render();
    }
    catch (error) { connectionError = error.message; render(); }
    finally {
      updateTime();
      setTimeout(poll, 450);
    }
    return;
  }
  setTimeout(poll, 450);
}
setTimeout(poll, 450);
setInterval(updateTime, 125);
window.addEventListener("pagehide", () => {
  if (token) void api("/api/close", {}, true).catch(() => {});
  token = "";
  state = null;
  resetCanvas();
  render();
});
