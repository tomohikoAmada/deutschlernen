#!/usr/bin/env python3
"""Generate index.html (external MP3s) and deutschlernen_standalone.html (MP3s embedded as base64)."""

import base64
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACKS_PATH = os.path.join(ROOT, "data", "tracks.json")

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Deutsch Hören · 德语听力逐句点读 (15-1)</title>
  <meta name="description" content="德语听力逐句点读学习网页，支持点击任意句子精准播放、单句循环、倍速调节、盲听练习与中德双语对照。" />
  <style>
    :root {
      --bg: #f7f4ee;
      --surface: #ffffff;
      --surface-soft: #f2ede3;
      --ink: #1c1d1f;
      --ink-muted: #64666b;
      --ink-faint: #92949a;
      --line: #e4ded2;
      --line-strong: #cfc7b8;
      --accent: #c84b31;
      --accent-soft: #fdf0ec;
      --accent-ink: #9e3520;
      --teal: #1d6b5c;
      --teal-soft: #ebf5f2;
      --shadow-sm: 0 1px 2px rgba(28, 29, 31, 0.04);
      --shadow-md: 0 8px 24px rgba(28, 29, 31, 0.06);
      --radius: 14px;
      --radius-sm: 9px;
      --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      --font-serif: Georgia, "Times New Roman", "Noto Serif", serif;
      --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }

    * { box-sizing: border-box; }

    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: var(--font-sans);
      -webkit-font-smoothing: antialiased;
      line-height: 1.55;
    }

    .app-shell {
      max-width: 1020px;
      margin: 0 auto;
      padding: 28px 20px 140px;
    }

    /* Header */
    .masthead {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      justify-content: space-between;
      gap: 16px;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--line);
      margin-bottom: 22px;
    }

    .masthead-title h1 {
      margin: 0;
      font-family: var(--font-serif);
      font-size: clamp(1.5rem, 2.5vw, 2.05rem);
      font-weight: 700;
      letter-spacing: -0.02em;
      color: var(--ink);
    }

    .masthead-title p {
      margin: 5px 0 0;
      font-size: 0.92rem;
      color: var(--ink-muted);
    }

    .masthead-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }

    .pill-toggle {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 7px 12px;
      border-radius: 999px;
      border: 1px solid var(--line-strong);
      background: var(--surface);
      color: var(--ink);
      font-size: 0.84rem;
      font-weight: 500;
      cursor: pointer;
      transition: all 0.16s ease;
      user-select: none;
    }

    .pill-toggle:hover {
      border-color: var(--ink-muted);
      background: var(--surface-soft);
    }

    .pill-toggle[aria-pressed="true"] {
      background: var(--ink);
      color: #fff;
      border-color: var(--ink);
    }

    /* Track Navigation Tabs */
    .track-nav {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 10px;
      margin-bottom: 22px;
    }

    .track-tab {
      text-align: left;
      padding: 11px 14px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--line);
      background: var(--surface);
      cursor: pointer;
      transition: all 0.16s ease;
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      gap: 3px;
    }

    .track-tab:hover {
      border-color: var(--line-strong);
      transform: translateY(-1px);
    }

    .track-tab.active {
      border-color: var(--accent);
      background: var(--accent-soft);
      box-shadow: 0 2px 10px rgba(200, 75, 49, 0.1);
    }

    .track-tab-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.85rem;
      font-weight: 700;
      color: var(--ink);
    }

    .track-tab.active .track-tab-top {
      color: var(--accent-ink);
    }

    .track-tab-dur {
      font-family: var(--font-mono);
      font-size: 0.74rem;
      font-weight: 500;
      color: var(--ink-faint);
    }

    .track-tab-sub {
      font-size: 0.78rem;
      color: var(--ink-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    /* Active Track Header Card */
    .track-card {
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      padding: 20px 22px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 18px;
    }

    .track-header-row {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 14px;
    }

    .track-meta h2 {
      margin: 0;
      font-family: var(--font-serif);
      font-size: 1.25rem;
      font-weight: 700;
      letter-spacing: -0.01em;
    }

    .track-meta p {
      margin: 4px 0 0;
      font-size: 0.9rem;
      color: var(--ink-muted);
    }

    .pass-switch {
      display: inline-flex;
      background: var(--surface-soft);
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 3px;
      gap: 2px;
    }

    .pass-btn {
      border: none;
      background: transparent;
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 600;
      color: var(--ink-muted);
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .pass-btn.active {
      background: var(--surface);
      color: var(--ink);
      box-shadow: var(--shadow-sm);
    }

    .prompt-strip {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 14px;
      padding-top: 14px;
      border-top: 1px dashed var(--line);
    }

    .prompt-chip {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 11px;
      border-radius: 8px;
      border: 1px solid var(--line);
      background: var(--bg);
      font-size: 0.82rem;
      color: var(--ink-muted);
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .prompt-chip:hover {
      border-color: var(--accent);
      color: var(--ink);
    }

    .prompt-chip.playing {
      border-color: var(--accent);
      background: var(--accent-soft);
      color: var(--accent-ink);
      font-weight: 600;
    }

    /* Sentence List */
    .sentence-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .sentence-item {
      position: relative;
      display: grid;
      grid-template-columns: 42px 1fr auto;
      gap: 14px;
      align-items: start;
      padding: 15px 18px;
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      cursor: pointer;
      transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.12s ease, background 0.16s ease;
      box-shadow: var(--shadow-sm);
    }

    .sentence-item:hover {
      border-color: var(--line-strong);
      box-shadow: var(--shadow-md);
      transform: translateY(-1px);
    }

    .sentence-item.playing {
      border-color: var(--accent);
      background: #fffaf8;
      box-shadow: 0 6px 22px rgba(200, 75, 49, 0.11);
    }

    .sentence-item.played {
      border-left: 3px solid var(--teal);
    }

    .sentence-item.playing.played {
      border-left: 3px solid var(--accent);
    }

    .sentence-index-btn {
      width: 38px;
      height: 38px;
      border-radius: 50%;
      border: 1px solid var(--line);
      background: var(--surface-soft);
      color: var(--ink-muted);
      font-family: var(--font-mono);
      font-size: 0.82rem;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      margin-top: 2px;
      transition: all 0.15s ease;
    }

    .sentence-item:hover .sentence-index-btn {
      border-color: var(--accent);
      color: var(--accent);
    }

    .sentence-item.playing .sentence-index-btn {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    .sentence-body {
      min-width: 0;
    }

    .sentence-de {
      font-size: 1.07rem;
      font-weight: 500;
      color: var(--ink);
      line-height: 1.55;
      transition: filter 0.2s ease;
    }

    .blind-mode .sentence-item:not(.revealed):not(.playing) .sentence-de {
      filter: blur(6px);
      user-select: none;
    }

    .blind-mode .sentence-item:not(.revealed):not(.playing):hover .sentence-de {
      filter: blur(4px);
    }

    .sentence-zh {
      margin-top: 5px;
      font-size: 0.9rem;
      color: var(--ink-muted);
      line-height: 1.5;
    }

    .hide-zh .sentence-zh {
      display: none;
    }

    .sentence-side {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 6px;
      flex-shrink: 0;
    }

    .time-badge {
      font-family: var(--font-mono);
      font-size: 0.76rem;
      color: var(--ink-faint);
      background: var(--bg);
      padding: 3px 8px;
      border-radius: 6px;
      border: 1px solid var(--line);
      white-space: nowrap;
    }

    .sentence-item.playing .time-badge {
      color: var(--accent-ink);
      border-color: rgba(200, 75, 49, 0.3);
      background: var(--accent-soft);
    }

    .reveal-btn {
      display: none;
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 6px;
      border: 1px solid var(--line-strong);
      background: var(--surface);
      color: var(--ink-muted);
      cursor: pointer;
    }

    .blind-mode .reveal-btn {
      display: inline-block;
    }

    /* Sticky Bottom Player Bar */
    .player-dock {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border-top: 1px solid var(--line);
      box-shadow: 0 -6px 24px rgba(28, 29, 31, 0.06);
      z-index: 40;
    }

    .player-inner {
      max-width: 1020px;
      margin: 0 auto;
      padding: 12px 20px 14px;
      display: flex;
      flex-direction: column;
      gap: 9px;
    }

    .progress-row {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .time-readout {
      font-family: var(--font-mono);
      font-size: 0.78rem;
      color: var(--ink-muted);
      min-width: 44px;
    }

    .time-readout.end {
      text-align: right;
    }

    input[type="range"].seek-slider {
      flex: 1;
      accent-color: var(--accent);
      cursor: pointer;
      height: 5px;
    }

    .controls-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    .transport-group {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .ctrl-btn {
      border: 1px solid var(--line-strong);
      background: var(--surface);
      color: var(--ink);
      border-radius: 9px;
      padding: 7px 12px;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.14s ease;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }

    .ctrl-btn:hover {
      background: var(--surface-soft);
    }

    .ctrl-btn.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
      padding: 8px 16px;
    }

    .ctrl-btn.primary:hover {
      background: var(--accent-ink);
      border-color: var(--accent-ink);
    }

    .ctrl-btn.active {
      background: var(--teal-soft);
      border-color: var(--teal);
      color: var(--teal);
    }

    .speed-group {
      display: inline-flex;
      border: 1px solid var(--line);
      border-radius: 9px;
      overflow: hidden;
      background: var(--bg);
    }

    .speed-btn {
      border: none;
      background: transparent;
      padding: 6px 10px;
      font-family: var(--font-mono);
      font-size: 0.78rem;
      font-weight: 600;
      color: var(--ink-muted);
      cursor: pointer;
    }

    .speed-btn.active {
      background: var(--ink);
      color: #fff;
    }

    .shortcut-hint {
      font-size: 0.76rem;
      color: var(--ink-faint);
    }

    @media (max-width: 680px) {
      .sentence-item {
        grid-template-columns: 36px 1fr;
        padding: 13px 14px;
        gap: 10px;
      }
      .sentence-side {
        grid-column: 2;
        flex-direction: row;
        align-items: center;
        justify-content: flex-start;
      }
      .shortcut-hint {
        display: none;
      }
    }
  </style>
</head>
<body>
  <div class="app-shell" id="appShell">
    <header class="masthead">
      <div class="masthead-title">
        <h1>Deutsch Hören · 德语听力逐句点读</h1>
        <p>Goethe B1 听力训练 (15-1) · 点击任意句子立即精听，支持第1/2遍切换、单句循环与盲听练习</p>
      </div>
      <div class="masthead-actions">
        <button class="pill-toggle" id="toggleZhBtn" aria-pressed="true" type="button">显示中文翻译</button>
        <button class="pill-toggle" id="toggleBlindBtn" aria-pressed="false" type="button">盲听遮罩</button>
      </div>
    </header>

    <nav class="track-nav" id="trackNav" aria-label="音频选择"></nav>

    <section class="track-card" aria-live="polite">
      <div class="track-header-row">
        <div class="track-meta">
          <h2 id="trackTitle"></h2>
          <p id="trackSubtitle"></p>
        </div>
        <div class="pass-switch" role="group" aria-label="朗读遍数选择">
          <button class="pass-btn active" data-pass="p1" type="button">第 1 遍音频</button>
          <button class="pass-btn" data-pass="p2" type="button">第 2 遍音频</button>
        </div>
      </div>
      <div class="prompt-strip" id="promptStrip"></div>
    </section>

    <main class="sentence-list" id="sentenceList"></main>
  </div>

  <footer class="player-dock">
    <div class="player-inner">
      <div class="progress-row">
        <span class="time-readout" id="curTime">0:00</span>
        <input type="range" class="seek-slider" id="seekSlider" min="0" max="100" step="0.05" value="0" aria-label="播放进度" />
        <span class="time-readout end" id="durTime">0:00</span>
      </div>
      <div class="controls-row">
        <div class="transport-group">
          <button class="ctrl-btn" id="prevSentBtn" type="button" title="上一句 (↑)">上一句</button>
          <button class="ctrl-btn primary" id="playPauseBtn" type="button" title="播放/暂停 (Space)">▶ 播放全文</button>
          <button class="ctrl-btn" id="nextSentBtn" type="button" title="下一句 (↓)">下一句</button>
          <button class="ctrl-btn" id="loopBtn" type="button" aria-pressed="false" title="单句循环 (L)">单句循环</button>
          <button class="ctrl-btn" id="autoNextBtn" type="button" aria-pressed="false" title="点读后自动连读下一句">连读</button>
        </div>
        <div class="transport-group">
          <span class="shortcut-hint">快捷键: Space 播放 · ↑/↓ 切句 · R 重听 · L 循环</span>
          <div class="speed-group" role="group" aria-label="倍速控制">
            <button class="speed-btn" data-rate="0.75" type="button">0.75×</button>
            <button class="speed-btn" data-rate="0.85" type="button">0.85×</button>
            <button class="speed-btn active" data-rate="1" type="button">1.0×</button>
            <button class="speed-btn" data-rate="1.15" type="button">1.15×</button>
          </div>
        </div>
      </div>
    </div>
  </footer>

  <audio id="audioPlayer" preload="metadata"></audio>

  <script>
    const TRACKS = __TRACKS_JSON__;
    const EMBEDDED_AUDIO = __EMBEDDED_AUDIO_JSON__;

    const state = {
      trackIdx: 0,
      passKey: "p1",
      activeSentenceIdx: -1, // -1 none, -2 intro, -3 repeat, >=0 sentence idx
      segmentStopAt: null,
      loopSentence: false,
      autoNext: false,
      showZh: true,
      blindMode: false,
      playbackRate: 1.0,
      playedSet: new Set(),
      rafId: null,
    };

    const audio = document.getElementById("audioPlayer");
    const appShell = document.getElementById("appShell");
    const trackNav = document.getElementById("trackNav");
    const trackTitle = document.getElementById("trackTitle");
    const trackSubtitle = document.getElementById("trackSubtitle");
    const promptStrip = document.getElementById("promptStrip");
    const sentenceList = document.getElementById("sentenceList");
    const seekSlider = document.getElementById("seekSlider");
    const curTimeEl = document.getElementById("curTime");
    const durTimeEl = document.getElementById("durTime");
    const playPauseBtn = document.getElementById("playPauseBtn");
    const loopBtn = document.getElementById("loopBtn");
    const autoNextBtn = document.getElementById("autoNextBtn");
    const toggleZhBtn = document.getElementById("toggleZhBtn");
    const toggleBlindBtn = document.getElementById("toggleBlindBtn");

    function fmtTime(sec) {
      if (!isFinite(sec) || sec < 0) sec = 0;
      const m = Math.floor(sec / 60);
      const s = Math.floor(sec % 60);
      return `${m}:${s < 10 ? "0" : ""}${s}`;
    }

    function currentTrack() {
      return TRACKS[state.trackIdx];
    }

    function getAudioSrc(track) {
      if (EMBEDDED_AUDIO && EMBEDDED_AUDIO[track.file]) {
        return EMBEDDED_AUDIO[track.file];
      }
      return "./" + encodeURIComponent(track.file);
    }

    function renderTrackNav() {
      trackNav.innerHTML = "";
      TRACKS.forEach((tr, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "track-tab" + (idx === state.trackIdx ? " active" : "");
        btn.innerHTML = `
          <div class="track-tab-top">
            <span>${tr.badge}</span>
            <span class="track-tab-dur">${fmtTime(tr.duration)}</span>
          </div>
          <div class="track-tab-sub">${tr.subtitle.replace(/^.*?·\s*/, "")}</div>
        `;
        btn.addEventListener("click", () => selectTrack(idx));
        trackNav.appendChild(btn);
      });
    }

    function renderTrackContent() {
      const tr = currentTrack();
      trackTitle.textContent = tr.title;
      trackSubtitle.textContent = tr.subtitle;

      promptStrip.innerHTML = "";
      const introChip = document.createElement("button");
      introChip.type = "button";
      introChip.className = "prompt-chip" + (state.activeSentenceIdx === -2 ? " playing" : "");
      introChip.innerHTML = `<span>▶ 开场提示</span><span>${tr.intro.de}</span>`;
      introChip.addEventListener("click", () => playRange(tr.intro.start, tr.intro.end, -2));
      promptStrip.appendChild(introChip);

      const repChip = document.createElement("button");
      repChip.type = "button";
      repChip.className = "prompt-chip" + (state.activeSentenceIdx === -3 ? " playing" : "");
      repChip.innerHTML = `<span>▶ 复听提示</span><span>${tr.repeat.de}</span>`;
      repChip.addEventListener("click", () => playRange(tr.repeat.start, tr.repeat.end, -3));
      promptStrip.appendChild(repChip);

      sentenceList.innerHTML = "";
      tr.sentences.forEach((s, idx) => {
        const span = s[state.passKey];
        const key = `${tr.id}-${idx}`;
        const el = document.createElement("article");
        el.className = "sentence-item"
          + (state.activeSentenceIdx === idx ? " playing" : "")
          + (state.playedSet.has(key) ? " played" : "");
        el.dataset.idx = String(idx);

        el.innerHTML = `
          <button type="button" class="sentence-index-btn" aria-label="播放第 ${s.index} 句">
            ${state.activeSentenceIdx === idx && !audio.paused ? "❚❚" : s.index}
          </button>
          <div class="sentence-body">
            <div class="sentence-de">${s.de}</div>
            <div class="sentence-zh">${s.zh}</div>
          </div>
          <div class="sentence-side">
            <span class="time-badge">${fmtTime(span.start)} – ${fmtTime(span.end)}</span>
            <button type="button" class="reveal-btn">查看原句</button>
          </div>
        `;

        el.querySelector(".reveal-btn").addEventListener("click", (e) => {
          e.stopPropagation();
          el.classList.toggle("revealed");
        });

        el.addEventListener("click", () => playSentence(idx));
        sentenceList.appendChild(el);
      });
    }

    function updateHighlightUI() {
      const chips = promptStrip.querySelectorAll(".prompt-chip");
      if (chips[0]) chips[0].classList.toggle("playing", state.activeSentenceIdx === -2);
      if (chips[1]) chips[1].classList.toggle("playing", state.activeSentenceIdx === -3);

      const tr = currentTrack();
      sentenceList.querySelectorAll(".sentence-item").forEach((el, idx) => {
        const isActive = state.activeSentenceIdx === idx;
        el.classList.toggle("playing", isActive);
        el.classList.toggle("played", state.playedSet.has(`${tr.id}-${idx}`));
        const idxBtn = el.querySelector(".sentence-index-btn");
        if (idxBtn) {
          idxBtn.textContent = isActive && !audio.paused ? "❚❚" : String(idx + 1);
        }
      });

      playPauseBtn.textContent = audio.paused ? "▶ 播放" : "❚❚ 暂停";
    }

    function selectTrack(idx) {
      state.trackIdx = idx;
      state.activeSentenceIdx = -1;
      state.segmentStopAt = null;
      const tr = currentTrack();
      audio.pause();
      audio.src = getAudioSrc(tr);
      audio.playbackRate = state.playbackRate;
      seekSlider.max = tr.duration;
      seekSlider.value = 0;
      curTimeEl.textContent = "0:00";
      durTimeEl.textContent = fmtTime(tr.duration);
      renderTrackNav();
      renderTrackContent();
      updateHighlightUI();
    }

    function playRange(start, end, sentenceIdx) {
      const wasSameActive = state.activeSentenceIdx === sentenceIdx && !audio.paused && state.segmentStopAt !== null;
      if (wasSameActive) {
        audio.pause();
        updateHighlightUI();
        return;
      }
      state.activeSentenceIdx = sentenceIdx;
      state.segmentStopAt = end;
      if (sentenceIdx >= 0) {
        state.playedSet.add(`${currentTrack().id}-${sentenceIdx}`);
      }

      const startPlayback = () => {
        audio.currentTime = Math.max(0, start);
        audio.playbackRate = state.playbackRate;
        audio.play().catch(() => {});
        updateHighlightUI();
        if (sentenceIdx >= 0) {
          const card = sentenceList.querySelector(`.sentence-item[data-idx="${sentenceIdx}"]`);
          if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      };

      if (audio.readyState >= 1) {
        startPlayback();
      } else {
        audio.addEventListener("loadedmetadata", startPlayback, { once: true });
        audio.load();
      }
    }

    function playSentence(idx) {
      const tr = currentTrack();
      if (idx < 0 || idx >= tr.sentences.length) return;
      const span = tr.sentences[idx][state.passKey];
      playRange(span.start, span.end, idx);
    }

    function findSentenceAtTime(t) {
      const tr = currentTrack();
      if (t >= tr.intro.start && t <= tr.intro.end) return -2;
      if (t >= tr.repeat.start && t <= tr.repeat.end) return -3;
      for (let i = 0; i < tr.sentences.length; i++) {
        const s = tr.sentences[i];
        if (t >= s.p1.start && t <= s.p1.end) {
          if (state.passKey !== "p1") {
            state.passKey = "p1";
            syncPassButtons();
          }
          return i;
        }
        if (t >= s.p2.start && t <= s.p2.end) {
          if (state.passKey !== "p2") {
            state.passKey = "p2";
            syncPassButtons();
          }
          return i;
        }
      }
      return -1;
    }

    function syncPassButtons() {
      document.querySelectorAll(".pass-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.pass === state.passKey);
      });
    }

    function tick() {
      const t = audio.currentTime;
      seekSlider.value = t;
      curTimeEl.textContent = fmtTime(t);

      if (!audio.paused) {
        if (state.segmentStopAt !== null) {
          if (t >= state.segmentStopAt) {
            if (state.loopSentence && state.activeSentenceIdx >= 0) {
              const span = currentTrack().sentences[state.activeSentenceIdx][state.passKey];
              audio.currentTime = span.start;
            } else if (state.autoNext && state.activeSentenceIdx >= 0 && state.activeSentenceIdx + 1 < currentTrack().sentences.length) {
              playSentence(state.activeSentenceIdx + 1);
            } else {
              audio.pause();
              state.segmentStopAt = null;
              updateHighlightUI();
            }
          }
        } else {
          // Full continuous playback: track active sentence
          const matched = findSentenceAtTime(t);
          if (matched !== state.activeSentenceIdx) {
            state.activeSentenceIdx = matched;
            if (matched >= 0) state.playedSet.add(`${currentTrack().id}-${matched}`);
            updateHighlightUI();
          }
        }
      }
      state.rafId = requestAnimationFrame(tick);
    }

    // Event wiring
    playPauseBtn.addEventListener("click", () => {
      if (audio.paused) {
        state.segmentStopAt = null;
        audio.playbackRate = state.playbackRate;
        audio.play().catch(() => {});
      } else {
        audio.pause();
      }
      updateHighlightUI();
    });

    seekSlider.addEventListener("input", () => {
      state.segmentStopAt = null;
      audio.currentTime = parseFloat(seekSlider.value);
      curTimeEl.textContent = fmtTime(audio.currentTime);
    });

    audio.addEventListener("loadedmetadata", () => {
      if (isFinite(audio.duration) && audio.duration > 0) {
        seekSlider.max = audio.duration;
        durTimeEl.textContent = fmtTime(audio.duration);
      }
    });

    audio.addEventListener("play", updateHighlightUI);
    audio.addEventListener("pause", updateHighlightUI);
    audio.addEventListener("ended", () => {
      state.segmentStopAt = null;
      updateHighlightUI();
    });

    document.getElementById("prevSentBtn").addEventListener("click", () => {
      const next = state.activeSentenceIdx > 0 ? state.activeSentenceIdx - 1 : 0;
      playSentence(next);
    });

    document.getElementById("nextSentBtn").addEventListener("click", () => {
      const len = currentTrack().sentences.length;
      const next = state.activeSentenceIdx >= 0 ? Math.min(len - 1, state.activeSentenceIdx + 1) : 0;
      playSentence(next);
    });

    loopBtn.addEventListener("click", () => {
      state.loopSentence = !state.loopSentence;
      loopBtn.classList.toggle("active", state.loopSentence);
      loopBtn.setAttribute("aria-pressed", String(state.loopSentence));
    });

    autoNextBtn.addEventListener("click", () => {
      state.autoNext = !state.autoNext;
      autoNextBtn.classList.toggle("active", state.autoNext);
      autoNextBtn.setAttribute("aria-pressed", String(state.autoNext));
    });

    toggleZhBtn.addEventListener("click", () => {
      state.showZh = !state.showZh;
      toggleZhBtn.setAttribute("aria-pressed", String(state.showZh));
      appShell.classList.toggle("hide-zh", !state.showZh);
    });

    toggleBlindBtn.addEventListener("click", () => {
      state.blindMode = !state.blindMode;
      toggleBlindBtn.setAttribute("aria-pressed", String(state.blindMode));
      appShell.classList.toggle("blind-mode", state.blindMode);
    });

    document.querySelectorAll(".pass-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.passKey = btn.dataset.pass;
        syncPassButtons();
        renderTrackContent();
        updateHighlightUI();
      });
    });

    document.querySelectorAll(".speed-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.playbackRate = parseFloat(btn.dataset.rate);
        audio.playbackRate = state.playbackRate;
        document.querySelectorAll(".speed-btn").forEach((b) => b.classList.toggle("active", b === btn));
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.target && ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
      if (e.code === "Space") {
        e.preventDefault();
        playPauseBtn.click();
      } else if (e.code === "ArrowUp" || e.key === "k") {
        e.preventDefault();
        document.getElementById("prevSentBtn").click();
      } else if (e.code === "ArrowDown" || e.key === "j") {
        e.preventDefault();
        document.getElementById("nextSentBtn").click();
      } else if (e.key === "r" || e.key === "R") {
        e.preventDefault();
        const idx = state.activeSentenceIdx >= 0 ? state.activeSentenceIdx : 0;
        playSentence(idx);
      } else if (e.key === "l" || e.key === "L") {
        e.preventDefault();
        loopBtn.click();
      }
    });

    // Init
    selectTrack(0);
    state.rafId = requestAnimationFrame(tick);
  </script>
</body>
</html>
"""


def main():
    with open(TRACKS_PATH, "r", encoding="utf-8") as fp:
        tracks = json.load(fp)

    tracks_json = json.dumps(tracks, ensure_ascii=False)

    # 1. Standard index.html referencing ./15-1_*.mp3
    index_html = (
        HTML_TEMPLATE.replace("__TRACKS_JSON__", tracks_json)
        .replace("__EMBEDDED_AUDIO_JSON__", "null")
    )
    index_out = os.path.join(ROOT, "index.html")
    with open(index_out, "w", encoding="utf-8") as fp:
        fp.write(index_html)
    print(f"Wrote {index_out} ({len(index_html):,} bytes)")

    # 2. Self-contained HTML with all 6 MP3 files embedded as data:audio/mpeg;base64,...
    embedded = {}
    for tr in tracks:
        mp3_path = os.path.join(ROOT, tr["file"])
        with open(mp3_path, "rb") as afp:
            b64 = base64.b64encode(afp.read()).decode("ascii")
        embedded[tr["file"]] = f"data:audio/mpeg;base64,{b64}"

    embedded_json = json.dumps(embedded, ensure_ascii=False)
    standalone_html = (
        HTML_TEMPLATE.replace("__TRACKS_JSON__", tracks_json)
        .replace("__EMBEDDED_AUDIO_JSON__", embedded_json)
    )
    standalone_out = os.path.join(ROOT, "deutschlernen_standalone.html")
    with open(standalone_out, "w", encoding="utf-8") as fp:
        fp.write(standalone_html)
    print(f"Wrote {standalone_out} ({len(standalone_html):,} bytes)")


if __name__ == "__main__":
    main()
