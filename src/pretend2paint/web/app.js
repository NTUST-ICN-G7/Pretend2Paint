"use strict";

const $ = (id) => document.getElementById(id);
const board = $("board");
const stages = {
  lobby: "大廳", deal: "發題", drawing: "一般玩家作畫", spy_action: "間諜作畫",
  voting: "投票", spy_guess: "間諜猜詞", reveal: "回合公開", round_end: "回合結束",
};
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
    button.textContent = room.name + " · " + room.code + " · " + room.players + " 人";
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

board.addEventListener("pointerdown", (event) => {
  if (!editing() || pointer !== null || strokes.length >= 500 || points >= 5000) return;
  event.preventDefault();
  pointer = event.pointerId;
  board.setPointerCapture(pointer);
  strokes.push({color: $("ink").value, width: 0.008, points: [canvasPoint(event)]});
  points += 1;
  paintBoard();
});
board.addEventListener("pointermove", (event) => {
  if (event.pointerId !== pointer || !editing() || points >= 5000) return;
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
    if (options.includes(item.label)) {
      const vote = document.createElement("button");
      vote.textContent = "投 " + item.label;
      vote.addEventListener("click", () => command("vote", {label: item.label}));
      figure.append(vote);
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
  if (token && !state?.me) roomList(state?.rooms || []);
  if (!state?.me) {
    text("secret", "");
    text("details", "");
    $("pictures").replaceChildren();
    $("revealed").replaceChildren();
    galleryKey = resultKey = lobbyKey = "";
    return;
  }
  const phase = view?.phase || "lobby";
  text("phase", view?.game_over ? "遊戲結束" : stages[phase] || "等待");
  text("room", "房間 " + state.code + (state.room_port ? " · 手動查房 " +
    location.hostname + ":" + state.room_port : ""));
  list("players", (view?.players || []).map((p) => p.nickname + " · " + p.score + " 分"));
  show("secret", !!view?.my_text && !view.game_over);
  text("secret", view?.my_text && !view.game_over ?
    (view.my_role === "spy" ? "間諜 · 提示 " : "一般玩家 · 題目 ") + view.my_text : "");
  show("lobby", phase === "lobby");
  show("settings", !!view?.is_owner && phase === "lobby");
  show("start", !!view?.is_owner && phase === "lobby");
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
  show("reference", !!view?.reference && drawEnabled(view));
  show("reference-title", !$("reference").hidden);
  if (drawEnabled(view)) paintBoard();
  const showGallery = !!view?.gallery.length && ["voting", "spy_guess"].includes(phase);
  show("gallery", showGallery);
  show("abstain", showGallery && phase === "voting" && view.vote_state === "open");
  if (showGallery) {
    const key = JSON.stringify([lastKey, view.gallery, view.vote_options, view.safe_label]);
    if (key !== galleryKey) {
      galleryKey = key;
      fillPictures("pictures", view.gallery, phase === "voting" ? view.vote_options : [],
                   view.safe_label);
    }
  } else if (galleryKey) {
    $("pictures").replaceChildren();
    galleryKey = "";
  }
  show("guess", !!view?.must_guess && phase === "spy_guess");
  show("result", !!view?.last_round || !!view?.game_over);
  show("next", !!view?.can_next_round && !view?.game_over);
  if (view?.last_round || view?.game_over) {
    const endings = {finished: "對局完成", host_left: "房主已離線", not_enough_players: "人數不足"};
    text("summary", endings[view.game_over] || "本局結果");
    text("details", view.reveal ? "答案 " + view.reveal.answer +
      (view.reveal.spy_guess ? " · 間諜猜詞 " + view.reveal.spy_guess : "") :
      (view.last_round?.status === "void_disconnect" ? "玩家離線，本局作廢。"
        : view.snapshot_round == null ? "尚無分數紀錄。" : "分數截至第 " + view.snapshot_round + " 局。"));
    const names = new Map(view.players.map((p) => [p.id, p.nickname]));
    list("ranking", view.ranking.map(([id, score, rank]) => "第 " + rank + " 名 " +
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
    text("drawing-state", pending ? "送出中，等待房主確認" :
      accepted(view) ? "畫作已送出" :
      view.drawing_result?.[1] === false
        ? (view.my_submitted ? "本次提交未接受，先前已接受的畫作仍保留" : "本次提交未接受")
        : remaining === 0 ? "作畫時間已結束" : "");
    if (remaining === 0 && !autoSent && !working) {
      autoSent = true;
      if (!pending && !accepted(view)) void submitDrawing(true);
    }
  }
  const blocked = !!view && view.phase === "spy_action" && remaining === 0 && !view.game_over;
  show("waiting", blocked || (!!view?.waiting && !view.game_over));
  text("waiting", blocked ? "試玩版在間諜交畫後等待畫廊收件範圍確認。" : "正在等候下一階段。");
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
