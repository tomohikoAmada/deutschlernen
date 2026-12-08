(function () {
  const DATA = window.__APP_DATA__;
  const EMBEDDED_AUDIO = window.__EMBEDDED_AUDIO__;
  const AUDIO_BASE = window.__AUDIO_BASE__ || "../media/audio/";
  const GLOSSARY = DATA.glossary || {};

  const EXAMS = [
    {
      id: "15",
      label: "Modelltest 15",
      badge: "Nr. 15",
      parts: [
        { id: "15-1", title: "15-1 · Teil 1", meta: `${DATA.part1.length} Tracks` },
        { id: "15-2", title: "15-2 · Teil 2", meta: `${DATA.part2.sentences.length} Sätze` },
      ],
    },
  ];

  const PAGES = [
    { id: "15-1", title: "15-1 · Teil 1", badge: `${DATA.part1.length} Tracks` },
    { id: "15-2", title: "15-2 · Teil 2", badge: `${DATA.part2.sentences.length} Sätze` },
  ];

  const state = {
    view: "hub", // "hub" | "exam"
    examId: "15",
    pageId: "15-1",
    trackIdx: 0,
    passKey: "p1",
    activeSentenceIdx: -1, // -1 none, -2 intro, -3 repeat, >=0 sentence idx
    segmentStopAt: null,
    loopSentence: false,
    autoNext: false,
    showZh: false,
    blindMode: false,
    playbackRate: 1.0,
    playedSet: new Set(),
    rafId: null,
    selectedWord: null, // { el, sentenceIdx, wordIdx }
    isWordSlice: false,
    contextEpoch: 0,
    wordPlaySeq: 0,
  };

  window.__PLAY_HISTORY__ = [];
  window.__LAST_WORD_PLAY__ = null;

  // DOM refs
  const audio = document.getElementById("audioPlayer");
  const appShell = document.getElementById("appShell");
  const hubView = document.getElementById("hubView");
  const examGrid = document.getElementById("examGrid");
  const examView = document.getElementById("examView");
  const playerDock = document.getElementById("playerDock");
  const backToHubBtn = document.getElementById("backToHubBtn");
  const examCrumb = document.getElementById("examCrumb");
  const decodeNotice = document.getElementById("decodeNotice");
  const decodeNoticeText = document.getElementById("decodeNoticeText");
  const pageSwitcher = document.getElementById("pageSwitcher");
  const trackNav = document.getElementById("trackNav");
  const trackTitle = document.getElementById("trackTitle");
  const passSwitch = document.getElementById("passSwitch");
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

  // Word translation-pen card elements
  const wordPenCard = document.getElementById("wordPenCard");
  const penWordEl = document.getElementById("penWord");
  const penPosEl = document.getElementById("penPos");
  const penTimeEl = document.getElementById("penTime");
  const penZhEl = document.getElementById("penZh");
  const penStatusEl = document.getElementById("penStatus");
  const penCloseBtn = document.getElementById("penCloseBtn");
  const penSpeakAudioBtn = document.getElementById("penSpeakAudioBtn");
  const penPlaySentenceBtn = document.getElementById("penPlaySentenceBtn");
  const penPlayFromBtn = document.getElementById("penPlayFromBtn");

  // Web Audio API cache for sample-accurate single-word playback
  let audioCtx = null;
  let activeWordSource = null;
  const decodedBuffers = new Map();
  const decodingPromises = new Map();

  function getAudioCtx() {
    if (!audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) audioCtx = new Ctx();
    }
    return audioCtx;
  }

  function showDecodeNotice(reason) {
    if (!decodeNotice || !decodeNoticeText) return;
    decodeNoticeText.textContent = reason;
    decodeNotice.hidden = false;
  }

  function hideDecodeNotice() {
    if (decodeNotice) decodeNotice.hidden = true;
  }

  function decodeBase64ToArrayBuffer(dataUrl) {
    const idx = dataUrl.indexOf(",");
    const b64 = idx >= 0 ? dataUrl.slice(idx + 1) : dataUrl;
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) {
      bytes[i] = bin.charCodeAt(i);
    }
    return bytes.buffer;
  }

  function ensureTrackAudioBuffer(track, epoch) {
    const key = track.file;
    if (decodedBuffers.has(key)) return Promise.resolve(decodedBuffers.get(key));
    if (decodingPromises.has(key)) return decodingPromises.get(key);
    const ctx = getAudioCtx();
    if (!ctx) return Promise.resolve(null);

    if (!EMBEDDED_AUDIO && location.protocol === "file:") {
      showDecodeNotice(
        "当前通过 file:// 打开外链版，浏览器限制本地 MP3 精确解码，已降级为普通播放器。请改用 HTTP 服务或打开 standalone.html。"
      );
      return Promise.resolve(null);
    }

    const p = (async () => {
      try {
        let arrayBuf;
        if (EMBEDDED_AUDIO && EMBEDDED_AUDIO[key]) {
          arrayBuf = decodeBase64ToArrayBuffer(EMBEDDED_AUDIO[key]);
        } else {
          const resp = await fetch(getAudioSrc(track));
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          arrayBuf = await resp.arrayBuffer();
        }
        const decoded = await ctx.decodeAudioData(arrayBuf);
        decodedBuffers.set(key, decoded);
        if (epoch === state.contextEpoch) hideDecodeNotice();
        return decoded;
      } catch (_) {
        if (!EMBEDDED_AUDIO && epoch === state.contextEpoch) {
          showDecodeNotice(
            "外链版音频精准解码失败（file:// 或跨域限制），单词点读已降级为普通播放器。建议改用 HTTP 服务或打开 standalone.html。"
          );
        }
        return null;
      } finally {
        decodingPromises.delete(key);
      }
    })();

    decodingPromises.set(key, p);
    return p;
  }

  function stopWordAudio() {
    state.wordPlaySeq++;
    if (activeWordSource) {
      try {
        activeWordSource.onended = null;
        activeWordSource.stop();
      } catch (_) {}
      activeWordSource = null;
    }
  }

  function recordWordPlay(entry) {
    window.__LAST_WORD_PLAY__ = entry;
    window.__PLAY_HISTORY__.push(entry);
    if (window.__PLAY_HISTORY__.length > 100) {
      window.__PLAY_HISTORY__.shift();
    }
  }

  function getWordPlaySpan(wordObj) {
    if (!wordObj || wordObj.approx || wordObj.unplayable) {
      return { valid: false, start: null, end: null, reason: "该词暂无独立原声切点" };
    }
    const start = Number.isFinite(wordObj.playStart) ? wordObj.playStart : wordObj.start;
    const end = Number.isFinite(wordObj.playEnd) ? wordObj.playEnd : wordObj.end;
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) {
      return { valid: false, start, end, reason: "该词时间区间无效或为空" };
    }
    return { valid: true, start, end, reason: "" };
  }

  async function playWordSlicePrecise(sentenceIdx, wordIdx) {
    const tr = currentTrack();
    const wordObj = getWordEntry(sentenceIdx, wordIdx);
    const spanInfo = getWordPlaySpan(wordObj);

    const epoch = state.contextEpoch;
    const seq = state.wordPlaySeq + 1;
    audio.pause();
    stopWordAudio();
    state.wordPlaySeq = seq;

    if (!spanInfo.valid) {
      recordWordPlay({
        epoch,
        pageId: state.pageId,
        trackId: tr.id,
        passKey: state.passKey,
        sentenceIdx,
        wordIdx,
        word: wordObj ? wordObj.word : "",
        engine: "invalid",
        targetStart: spanInfo.start,
        targetEnd: spanInfo.end,
        actualOffset: null,
        actualDuration: 0,
        playbackRate: state.playbackRate,
        reason: spanInfo.reason,
      });
      return;
    }

    const start = spanInfo.start;
    const dur = spanInfo.end - start;

    const ctx = getAudioCtx();
    if (ctx) {
      if (ctx.state === "suspended") {
        await ctx.resume().catch(() => {});
      }
      if (epoch !== state.contextEpoch || seq !== state.wordPlaySeq) return;

      const buf = await ensureTrackAudioBuffer(tr, epoch);
      if (epoch !== state.contextEpoch || seq !== state.wordPlaySeq) return;

      if (buf && start < buf.duration) {
        const clampedDur = Math.min(dur, buf.duration - start);
        if (clampedDur > 0) {
          const src = ctx.createBufferSource();
          src.buffer = buf;
          src.playbackRate.value = state.playbackRate;

          const gain = ctx.createGain();
          const now = ctx.currentTime;
          const playDur = clampedDur / state.playbackRate;
          const fadeIn = Math.min(0.005, playDur * 0.18);
          const fadeOut = Math.min(0.008, playDur * 0.22);

          gain.gain.setValueAtTime(0.0001, now);
          gain.gain.linearRampToValueAtTime(1.0, now + fadeIn);
          gain.gain.setValueAtTime(1.0, Math.max(now + fadeIn, now + playDur - fadeOut));
          gain.gain.linearRampToValueAtTime(0.0001, now + playDur);

          src.connect(gain);
          gain.connect(ctx.destination);
          src.onended = () => {
            if (activeWordSource === src) activeWordSource = null;
          };
          activeWordSource = src;
          src.start(now, start, clampedDur);

          recordWordPlay({
            epoch,
            pageId: state.pageId,
            trackId: tr.id,
            passKey: state.passKey,
            sentenceIdx,
            wordIdx,
            word: wordObj.word,
            engine: "webaudio",
            targetStart: start,
            targetEnd: spanInfo.end,
            actualOffset: start,
            actualDuration: clampedDur,
            playbackRate: state.playbackRate,
          });
          return;
        }
      }
    }

    // Fallback to <audio> with exact boundaries (no forced extension)
    if (epoch !== state.contextEpoch || seq !== state.wordPlaySeq) return;
    recordWordPlay({
      epoch,
      pageId: state.pageId,
      trackId: tr.id,
      passKey: state.passKey,
      sentenceIdx,
      wordIdx,
      word: wordObj.word,
      engine: "audio-fallback",
      targetStart: start,
      targetEnd: spanInfo.end,
      actualOffset: start,
      actualDuration: dur,
      playbackRate: state.playbackRate,
    });
    playFromPosition(start, spanInfo.end, sentenceIdx, true);
  }

  function fmtTime(sec) {
    if (!isFinite(sec) || sec < 0) sec = 0;
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  }

  function fmtTimePrecise(sec) {
    if (!isFinite(sec) || sec < 0) sec = 0;
    const m = Math.floor(sec / 60);
    const rem = (sec % 60).toFixed(2).padStart(5, "0");
    return `${m}:${rem}`;
  }

  function cleanToken(text) {
    return (text || "").replace(/^[.,!?;:"„“()[\]]+|[.,!?;:"„“()[\]]+$/g, "");
  }

  function lookupGlossary(rawWord) {
    const clean = cleanToken(rawWord);
    const key = clean.toLowerCase();
    if (GLOSSARY[key]) return { clean, ...GLOSSARY[key] };
    return { clean: clean || rawWord, pos: "", zh: "暂无词条释义" };
  }

  function currentTrack() {
    if (state.pageId === "15-2") return DATA.part2;
    return DATA.part1[state.trackIdx];
  }

  function getAudioSrc(track) {
    if (EMBEDDED_AUDIO && EMBEDDED_AUDIO[track.file]) {
      return EMBEDDED_AUDIO[track.file];
    }
    return AUDIO_BASE + track.file.split("/").map(encodeURIComponent).join("/");
  }

  function getSentenceSpan(sentence) {
    if (state.pageId === "15-2") {
      return { start: sentence.start, end: sentence.end };
    }
    return sentence[state.passKey];
  }

  function getSentenceWords(sentence) {
    if (!sentence) return [];
    if (state.pageId === "15-2") return sentence.words || [];
    const span = sentence[state.passKey];
    if (span && Array.isArray(span.words) && span.words.length > 0) {
      return span.words;
    }
    return sentence.de.split(/\s+/).map((w) => ({
      word: w,
      start: span ? span.start : 0,
      end: span ? span.end : 0,
      approx: true,
    }));
  }

  function getWordEntry(sentenceIdx, wordIdx) {
    const tr = currentTrack();
    if (!tr || !tr.sentences || sentenceIdx < 0 || sentenceIdx >= tr.sentences.length) return null;
    const words = getSentenceWords(tr.sentences[sentenceIdx]);
    if (wordIdx < 0 || wordIdx >= words.length) return null;
    return words[wordIdx];
  }

  function closeWordPen() {
    wordPenCard.hidden = true;
    document.querySelectorAll(".word.selected").forEach((el) => el.classList.remove("selected"));
    state.selectedWord = null;
  }

  function positionWordPen(anchorEl) {
    const rect = anchorEl.getBoundingClientRect();
    wordPenCard.hidden = false;
    const cardW = wordPenCard.offsetWidth || 340;
    const cardH = wordPenCard.offsetHeight || 140;

    let left = rect.left;
    if (left + cardW > window.innerWidth - 12) {
      left = Math.max(12, window.innerWidth - cardW - 12);
    }
    left = Math.max(12, left);

    let top = rect.bottom + 8;
    if (top + cardH > window.innerHeight - 96) {
      top = Math.max(12, rect.top - cardH - 8);
    }

    wordPenCard.style.left = `${Math.round(left)}px`;
    wordPenCard.style.top = `${Math.round(top)}px`;
  }

  function populateWordPen(wordEl, sentenceIdx, wordIdx) {
    const wordObj = getWordEntry(sentenceIdx, wordIdx);
    if (!wordObj) {
      closeWordPen();
      return;
    }
    const info = lookupGlossary(wordObj.word);
    const spanInfo = getWordPlaySpan(wordObj);

    penWordEl.textContent = info.clean || wordObj.word;
    penPosEl.textContent = info.pos;
    penPosEl.hidden = !info.pos;
    penZhEl.textContent = info.zh;

    if (spanInfo.valid) {
      penTimeEl.textContent = `${fmtTimePrecise(spanInfo.start)}–${fmtTimePrecise(spanInfo.end)}`;
      penStatusEl.hidden = true;
      penStatusEl.textContent = "";
      penSpeakAudioBtn.disabled = false;
      penPlaySentenceBtn.hidden = true;
    } else {
      penTimeEl.textContent = "--:--";
      penStatusEl.hidden = false;
      penStatusEl.textContent = `${spanInfo.reason}，请听整句原声`;
      penSpeakAudioBtn.disabled = true;
      penPlaySentenceBtn.hidden = false;
    }

    const fromValid =
      !wordObj.approx &&
      Number.isFinite(spanInfo.valid ? spanInfo.start : wordObj.start) &&
      (spanInfo.valid ? spanInfo.start : wordObj.start) >= 0;
    penPlayFromBtn.disabled = !fromValid;

    positionWordPen(wordEl);
  }

  function openWordPen(wordEl, sentenceIdx, wordIdx) {
    if (
      state.selectedWord &&
      state.selectedWord.el === wordEl &&
      !wordPenCard.hidden
    ) {
      closeWordPen();
      return;
    }
    document.querySelectorAll(".word.selected").forEach((el) => el.classList.remove("selected"));
    wordEl.classList.add("selected");
    state.selectedWord = { el: wordEl, sentenceIdx, wordIdx };
    populateWordPen(wordEl, sentenceIdx, wordIdx);
  }

  function playFromPosition(start, stopAt, sentenceIdx, isWordSlice = false) {
    stopWordAudio();
    const epoch = state.contextEpoch;
    state.activeSentenceIdx = sentenceIdx;
    state.segmentStopAt = stopAt;
    state.isWordSlice = isWordSlice;
    if (sentenceIdx >= 0) {
      state.playedSet.add(`${currentTrack().id}-${sentenceIdx}`);
    }

    const startPlayback = () => {
      if (epoch !== state.contextEpoch) return;
      audio.currentTime = Math.max(0, start);
      audio.playbackRate = state.playbackRate;
      audio.play().catch(() => {});
      updateHighlightUI();
    };

    if (audio.readyState >= 1) {
      startPlayback();
    } else {
      audio.addEventListener("loadedmetadata", startPlayback, { once: true });
      audio.load();
    }
  }

  // Sync DOM word timestamps & sentence badges when passKey changes without destroying scroll/playback
  function syncTrackPassTimestampsInDOM() {
    const tr = currentTrack();
    sentenceList.querySelectorAll(".sentence-item").forEach((el) => {
      const sIdx = parseInt(el.dataset.idx, 10);
      const s = tr.sentences[sIdx];
      if (!s) return;
      const span = getSentenceSpan(s);
      const badge = el.querySelector(".time-badge");
      if (badge && span) {
        badge.textContent = `${fmtTime(span.start)} – ${fmtTime(span.end)}`;
      }
      const words = getSentenceWords(s);
      el.querySelectorAll(".word").forEach((wEl) => {
        const wIdx = parseInt(wEl.dataset.widx, 10);
        const w = words[wIdx];
        if (!w) return;
        wEl.dataset.s = String(w.start);
        wEl.dataset.e = String(w.end);
        if (w.approx) delete wEl.dataset.exact;
        else wEl.dataset.exact = "1";
      });
    });

    if (!wordPenCard.hidden && state.selectedWord) {
      populateWordPen(state.selectedWord.el, state.selectedWord.sentenceIdx, state.selectedWord.wordIdx);
    }
  }

  function setPassKey(nextPassKey, invalidateContext = false) {
    if (state.pageId !== "15-1") return;
    if (invalidateContext) {
      state.contextEpoch++;
      stopWordAudio();
      closeWordPen();
    }
    if (state.passKey === nextPassKey && !invalidateContext) return;
    state.passKey = nextPassKey;
    syncPassButtons();
    syncTrackPassTimestampsInDOM();
  }

  // Hub rendering & navigation
  function renderHub() {
    examGrid.innerHTML = "";
    EXAMS.forEach((ex) => {
      const card = document.createElement("article");
      card.className = "exam-card";

      const head = document.createElement("div");
      head.className = "exam-card-head";
      head.innerHTML = `
        <h3 class="exam-card-title">${ex.label}</h3>
        <span class="exam-num-badge">${ex.badge}</span>
      `;

      const partsList = document.createElement("div");
      partsList.className = "exam-parts-list";
      ex.parts.forEach((pt) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "exam-part-btn";
        btn.innerHTML = `
          <span class="exam-part-name">${pt.title}</span>
          <span class="exam-part-meta">${pt.meta}</span>
        `;
        btn.addEventListener("click", () => openExam(ex.id, pt.id));
        partsList.appendChild(btn);
      });

      const foot = document.createElement("div");
      foot.className = "exam-card-foot";
      const enterBtn = document.createElement("button");
      enterBtn.type = "button";
      enterBtn.className = "ctrl-btn primary";
      enterBtn.textContent = `进入 ${ex.label} →`;
      enterBtn.addEventListener("click", () => openExam(ex.id, ex.parts[0].id));
      foot.appendChild(enterBtn);

      card.appendChild(head);
      card.appendChild(partsList);
      card.appendChild(foot);
      examGrid.appendChild(card);
    });
  }

  function showHub(updateHash = true) {
    state.contextEpoch++;
    closeWordPen();
    stopWordAudio();
    audio.pause();
    state.view = "hub";
    hubView.hidden = false;
    examView.hidden = true;
    playerDock.hidden = true;
    if (updateHash && location.hash !== "" && location.hash !== "#hub") {
      history.replaceState(null, "", "#hub");
    }
    renderHub();
  }

  function openExam(examId, pageId, updateHash = true) {
    state.contextEpoch++;
    state.view = "exam";
    state.examId = examId || "15";
    hubView.hidden = true;
    examView.hidden = false;
    playerDock.hidden = false;
    const ex = EXAMS.find((e) => e.id === state.examId) || EXAMS[0];
    examCrumb.textContent = ex.label;
    selectPage(pageId || ex.parts[0].id, updateHash);
  }

  function renderPageSwitcher() {
    pageSwitcher.innerHTML = "";
    PAGES.forEach((pg) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "page-tab" + (pg.id === state.pageId ? " active" : "");
      btn.innerHTML = `
        <span class="page-tab-title">${pg.title}</span>
        <span class="page-tab-badge">${pg.badge}</span>
      `;
      btn.addEventListener("click", () => selectPage(pg.id));
      pageSwitcher.appendChild(btn);
    });
  }

  function renderTrackNav() {
    if (state.pageId !== "15-1") {
      trackNav.hidden = true;
      trackNav.innerHTML = "";
      return;
    }
    trackNav.hidden = false;
    trackNav.innerHTML = "";
    DATA.part1.forEach((tr, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "track-tab" + (idx === state.trackIdx ? " active" : "");
      btn.innerHTML = `
        <div class="track-tab-top">
          <span>${tr.badge}</span>
          <span class="track-tab-dur">${fmtTime(tr.duration)}</span>
        </div>
      `;
      btn.addEventListener("click", () => selectTrack(idx));
      trackNav.appendChild(btn);
    });
  }

  function buildSentenceBody(s, sentenceIdx) {
    const body = document.createElement("div");
    body.className = "sentence-body";

    const de = document.createElement("div");
    de.className = "sentence-de";
    const words = getSentenceWords(s);
    words.forEach((w, wi) => {
      const span = document.createElement("span");
      span.className = "word";
      span.dataset.sidx = String(sentenceIdx);
      span.dataset.widx = String(wi);
      span.dataset.s = String(w.start);
      span.dataset.e = String(w.end);
      if (!w.approx) span.dataset.exact = "1";
      span.textContent = w.word;
      span.addEventListener("click", (e) => {
        e.stopPropagation();
        const sIdx = parseInt(span.dataset.sidx, 10);
        const wIdx = parseInt(span.dataset.widx, 10);
        openWordPen(span, sIdx, wIdx);
      });
      de.appendChild(span);
      if (wi < words.length - 1) de.appendChild(document.createTextNode(" "));
    });

    const zh = document.createElement("div");
    zh.className = "sentence-zh";
    zh.textContent = s.zh;

    body.appendChild(de);
    body.appendChild(zh);
    return body;
  }

  function renderTrackContent() {
    closeWordPen();
    const tr = currentTrack();
    trackTitle.textContent = tr.title;
    passSwitch.hidden = state.pageId !== "15-1";

    promptStrip.innerHTML = "";
    if (state.pageId === "15-1") {
      const introChip = document.createElement("button");
      introChip.type = "button";
      introChip.className = "prompt-chip" + (state.activeSentenceIdx === -2 ? " playing" : "");
      introChip.innerHTML = `<span>▶ ${tr.intro.de}</span>`;
      introChip.addEventListener("click", () => playRange(tr.intro.start, tr.intro.end, -2));
      promptStrip.appendChild(introChip);

      const repChip = document.createElement("button");
      repChip.type = "button";
      repChip.className = "prompt-chip" + (state.activeSentenceIdx === -3 ? " playing" : "");
      repChip.innerHTML = `<span>▶ ${tr.repeat.de}</span>`;
      repChip.addEventListener("click", () => playRange(tr.repeat.start, tr.repeat.end, -3));
      promptStrip.appendChild(repChip);
    } else {
      const firstMainIdx = tr.sentences.findIndex((s) => s.group === "main");
      if (firstMainIdx >= 0) {
        const jumpChip = document.createElement("button");
        jumpChip.type = "button";
        jumpChip.className = "prompt-chip";
        jumpChip.innerHTML = `<span>▶ 跳过 60s 停顿 (${fmtTime(tr.sentences[firstMainIdx].start)})</span>`;
        jumpChip.addEventListener("click", () => playSentence(firstMainIdx));
        promptStrip.appendChild(jumpChip);
      }
    }

    sentenceList.innerHTML = "";
    let lastGroup = null;
    tr.sentences.forEach((s, idx) => {
      if (state.pageId === "15-2" && s.group !== lastGroup) {
        lastGroup = s.group;
        const label = document.createElement("div");
        label.className = "section-label";
        label.textContent =
          s.group === "intro"
            ? "Hinweise (0:00 – 0:23)"
            : "Hörtext · Dampferschifffahrt auf dem Rhein (1:23 – 4:04)";
        sentenceList.appendChild(label);
      }

      const span = getSentenceSpan(s);
      const key = `${tr.id}-${idx}`;
      const el = document.createElement("article");
      el.className =
        "sentence-item" +
        (state.activeSentenceIdx === idx ? " playing" : "") +
        (state.playedSet.has(key) ? " played" : "");
      el.dataset.idx = String(idx);

      const idxBtn = document.createElement("button");
      idxBtn.type = "button";
      idxBtn.className = "sentence-index-btn";
      idxBtn.setAttribute("aria-label", `Play sentence ${s.index}`);
      idxBtn.textContent = state.activeSentenceIdx === idx && !audio.paused ? "❚❚" : String(s.index);

      const body = buildSentenceBody(s, idx);

      const side = document.createElement("div");
      side.className = "sentence-side";
      side.innerHTML = `
        <span class="time-badge">${fmtTime(span.start)} – ${fmtTime(span.end)}</span>
        <button type="button" class="reveal-btn">查看原句</button>
      `;
      side.querySelector(".reveal-btn").addEventListener("click", (e) => {
        e.stopPropagation();
        el.classList.toggle("revealed");
      });

      el.appendChild(idxBtn);
      el.appendChild(body);
      el.appendChild(side);
      el.addEventListener("click", () => playSentence(idx));
      sentenceList.appendChild(el);
    });
  }

  function updateWordHighlight(t) {
    sentenceList.querySelectorAll(".word.now").forEach((el) => el.classList.remove("now"));
    if (state.activeSentenceIdx < 0 || audio.paused) return;
    const card = sentenceList.querySelector(`.sentence-item[data-idx="${state.activeSentenceIdx}"]`);
    if (!card) return;
    const words = card.querySelectorAll('.word[data-exact="1"]');
    for (const w of words) {
      const s = parseFloat(w.dataset.s);
      const e = parseFloat(w.dataset.e);
      if (t >= s && t <= e) {
        w.classList.add("now");
        break;
      }
    }
  }

  function updateHighlightUI() {
    if (state.pageId === "15-1") {
      const chips = promptStrip.querySelectorAll(".prompt-chip");
      if (chips[0]) chips[0].classList.toggle("playing", state.activeSentenceIdx === -2);
      if (chips[1]) chips[1].classList.toggle("playing", state.activeSentenceIdx === -3);
    }

    const tr = currentTrack();
    sentenceList.querySelectorAll(".sentence-item").forEach((el) => {
      const idx = parseInt(el.dataset.idx, 10);
      const isActive = state.activeSentenceIdx === idx;
      el.classList.toggle("playing", isActive);
      el.classList.toggle("played", state.playedSet.has(`${tr.id}-${idx}`));
      const idxBtn = el.querySelector(".sentence-index-btn");
      if (idxBtn) {
        idxBtn.textContent = isActive && !audio.paused ? "❚❚" : String(tr.sentences[idx].index);
      }
    });

    playPauseBtn.textContent = audio.paused ? "▶ 播放" : "❚❚ 暂停";
  }

  function loadCurrentAudio() {
    state.contextEpoch++;
    const epoch = state.contextEpoch;
    closeWordPen();
    stopWordAudio();
    state.activeSentenceIdx = -1;
    state.segmentStopAt = null;
    state.isWordSlice = false;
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
    ensureTrackAudioBuffer(tr, epoch);
  }

  function selectPage(pageId, updateHash = true) {
    const pg = PAGES.find((p) => p.id === pageId) || PAGES[0];
    state.pageId = pg.id;
    const nextHash = `#${state.examId}/${pg.id}`;
    if (updateHash && location.hash !== nextHash) {
      history.replaceState(null, "", nextHash);
    }
    renderPageSwitcher();
    loadCurrentAudio();
  }

  function selectTrack(idx) {
    state.trackIdx = idx;
    loadCurrentAudio();
  }

  function playRange(start, end, sentenceIdx) {
    const wasSameActive =
      state.activeSentenceIdx === sentenceIdx && !audio.paused && state.segmentStopAt !== null;
    if (wasSameActive) {
      audio.pause();
      updateHighlightUI();
      return;
    }
    playFromPosition(start, end, sentenceIdx, false);
    if (sentenceIdx >= 0) {
      const card = sentenceList.querySelector(`.sentence-item[data-idx="${sentenceIdx}"]`);
      if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function playSentence(idx) {
    const tr = currentTrack();
    if (idx < 0 || idx >= tr.sentences.length) return;
    const span = getSentenceSpan(tr.sentences[idx]);
    playRange(span.start, span.end, idx);
  }

  function findSentenceAtTime(t) {
    const tr = currentTrack();
    if (state.pageId === "15-1") {
      if (t >= tr.intro.start && t <= tr.intro.end) return -2;
      if (t >= tr.repeat.start && t <= tr.repeat.end) {
        setPassKey("p2", false);
        return -3;
      }
      if (t > tr.repeat.end && state.passKey !== "p2") {
        setPassKey("p2", false);
      } else if (t < tr.repeat.start && state.passKey !== "p1") {
        setPassKey("p1", false);
      }
      for (let i = 0; i < tr.sentences.length; i++) {
        const s = tr.sentences[i];
        if (t >= s.p1.start && t <= s.p1.end) {
          if (state.passKey !== "p1") setPassKey("p1", false);
          return i;
        }
        if (t >= s.p2.start && t <= s.p2.end) {
          if (state.passKey !== "p2") setPassKey("p2", false);
          return i;
        }
      }
      return -1;
    }
    for (let i = 0; i < tr.sentences.length; i++) {
      const s = tr.sentences[i];
      if (t >= s.start && t <= s.end) return i;
    }
    return -1;
  }

  function syncPassButtons() {
    document.querySelectorAll(".pass-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.pass === state.passKey);
    });
  }

  function tick() {
    if (state.view === "exam") {
      const t = audio.currentTime;
      seekSlider.value = t;
      curTimeEl.textContent = fmtTime(t);

      if (!audio.paused && !audio.seeking) {
        if (state.segmentStopAt !== null) {
          if (t >= state.segmentStopAt) {
            if (!state.isWordSlice && state.loopSentence && state.activeSentenceIdx >= 0) {
              const span = getSentenceSpan(currentTrack().sentences[state.activeSentenceIdx]);
              audio.currentTime = span.start;
            } else if (
              !state.isWordSlice &&
              state.autoNext &&
              state.activeSentenceIdx >= 0 &&
              state.activeSentenceIdx + 1 < currentTrack().sentences.length
            ) {
              playSentence(state.activeSentenceIdx + 1);
            } else {
              audio.pause();
              state.segmentStopAt = null;
              state.isWordSlice = false;
              updateHighlightUI();
            }
          }
        } else {
          const matched = findSentenceAtTime(t);
          if (matched !== state.activeSentenceIdx) {
            state.activeSentenceIdx = matched;
            if (matched >= 0) state.playedSet.add(`${currentTrack().id}-${matched}`);
            updateHighlightUI();
          }
        }
        updateWordHighlight(t);
      }
    }
    state.rafId = requestAnimationFrame(tick);
  }

  // Events
  backToHubBtn.addEventListener("click", () => showHub(true));

  penCloseBtn.addEventListener("click", closeWordPen);
  wordPenCard.addEventListener("click", (e) => e.stopPropagation());

  penSpeakAudioBtn.addEventListener("click", () => {
    if (!state.selectedWord) return;
    playWordSlicePrecise(state.selectedWord.sentenceIdx, state.selectedWord.wordIdx);
  });

  penPlaySentenceBtn.addEventListener("click", () => {
    if (!state.selectedWord) return;
    const sIdx = state.selectedWord.sentenceIdx;
    closeWordPen();
    playSentence(sIdx);
  });

  penPlayFromBtn.addEventListener("click", () => {
    if (!state.selectedWord) return;
    const { sentenceIdx, wordIdx } = state.selectedWord;
    const wordObj = getWordEntry(sentenceIdx, wordIdx);
    if (!wordObj || wordObj.approx) return;
    const spanInfo = getWordPlaySpan(wordObj);
    const startAt = spanInfo.valid ? spanInfo.start : wordObj.start;
    if (!Number.isFinite(startAt) || startAt < 0) return;
    playFromPosition(startAt, null, sentenceIdx, false);
    closeWordPen();
  });

  document.addEventListener("click", (e) => {
    if (!wordPenCard.hidden && !wordPenCard.contains(e.target)) {
      closeWordPen();
    }
  });

  window.addEventListener("resize", () => {
    if (!wordPenCard.hidden && state.selectedWord) {
      positionWordPen(state.selectedWord.el);
    }
  });

  playPauseBtn.addEventListener("click", () => {
    stopWordAudio();
    if (audio.paused) {
      state.segmentStopAt = null;
      state.isWordSlice = false;
      audio.playbackRate = state.playbackRate;
      audio.play().catch(() => {});
    } else {
      audio.pause();
    }
    updateHighlightUI();
  });

  seekSlider.addEventListener("input", () => {
    stopWordAudio();
    state.segmentStopAt = null;
    state.isWordSlice = false;
    const t = parseFloat(seekSlider.value);
    audio.currentTime = t;
    curTimeEl.textContent = fmtTime(t);
    const matched = findSentenceAtTime(t);
    if (matched !== state.activeSentenceIdx) {
      state.activeSentenceIdx = matched;
      updateHighlightUI();
    }
  });

  audio.addEventListener("loadedmetadata", () => {
    if (isFinite(audio.duration) && audio.duration > 0) {
      seekSlider.max = audio.duration;
      durTimeEl.textContent = fmtTime(audio.duration);
    }
  });

  audio.addEventListener("play", updateHighlightUI);
  audio.addEventListener("pause", () => {
    updateHighlightUI();
    sentenceList.querySelectorAll(".word.now").forEach((el) => el.classList.remove("now"));
  });
  audio.addEventListener("ended", () => {
    state.segmentStopAt = null;
    state.isWordSlice = false;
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
    if (state.blindMode) closeWordPen();
  });

  document.querySelectorAll(".pass-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setPassKey(btn.dataset.pass, true);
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
    if (state.view !== "exam") return;
    if (e.target && ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
    if (e.key === "Escape") {
      closeWordPen();
      return;
    }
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

  // Always start at the Hub unless an explicit exam hash like #15/15-1 or #15/15-2 is given
  const h = (location.hash || "").replace(/^#/, "");
  if (h === "15/15-1" || h === "15/15-2") {
    const [exId, pgId] = h.split("/");
    openExam(exId, pgId, false);
  } else {
    showHub(false);
  }
  state.rafId = requestAnimationFrame(tick);
})();
