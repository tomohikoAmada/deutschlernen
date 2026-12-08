#!/usr/bin/env python3
"""Generate web/index.html (external assets) and web/standalone.html (all MP3s + CSS/JS embedded)."""

import base64
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(ROOT, "web")
MEDIA_AUDIO_DIR = os.path.join(ROOT, "media", "audio")
TRANSCRIPTS_DIR = os.path.join(ROOT, "media", "transcripts")

PART1_PATH = os.path.join(TRANSCRIPTS_DIR, "tracks.json")
PART2_PATH = os.path.join(TRANSCRIPTS_DIR, "15-2.json")
GLOSSARY_PATH = os.path.join(TRANSCRIPTS_DIR, "glossary.json")
CSS_PATH = os.path.join(WEB_DIR, "styles.css")
JS_PATH = os.path.join(WEB_DIR, "app.js")

HTML_SHELL = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Deutsch Hören · 德语听力逐句点读 (15-1 &amp; 15-2)</title>
  <meta name="description" content="德语听力逐句点读学习网页，支持 15-1 与 15-2 自由切换、点击任意句子精准播放、词级高亮、单句循环、倍速调节、盲听练习与中德双语对照。" />
  __STYLE_BLOCK__
</head>
<body>
  <div class="app-shell hide-zh" id="appShell">
    <section class="hub-view" id="hubView" aria-label="试卷总控">
      <div class="hub-header">
        <h2>Modelltests</h2>
      </div>
      <div class="exam-grid" id="examGrid"></div>
    </section>

    <div class="exam-view" id="examView" hidden>
      <div class="top-bar">
        <div class="top-bar-left">
          <button class="pill-toggle back-btn" id="backToHubBtn" type="button">← 总控</button>
          <span class="exam-crumb" id="examCrumb"></span>
          <nav class="page-switcher" id="pageSwitcher" aria-label="页面选择"></nav>
        </div>
        <div class="masthead-actions">
          <button class="pill-toggle" id="toggleZhBtn" aria-pressed="false" type="button">显示中文翻译</button>
          <button class="pill-toggle" id="toggleBlindBtn" aria-pressed="false" type="button">盲听遮罩</button>
        </div>
      </div>

      <div class="decode-notice" id="decodeNotice" hidden>
        <span class="decode-notice-text" id="decodeNoticeText"></span>
        <a class="ctrl-btn pen-btn" href="./standalone.html">打开 standalone.html</a>
      </div>

      <nav class="track-nav" id="trackNav" aria-label="音频选择"></nav>

      <section class="track-card" aria-live="polite">
        <div class="track-header-row">
          <div class="track-meta">
            <h2 id="trackTitle"></h2>
          </div>
          <div class="pass-switch" id="passSwitch" role="group" aria-label="朗读遍数选择">
            <button class="pass-btn active" data-pass="p1" type="button">第 1 遍音频</button>
            <button class="pass-btn" data-pass="p2" type="button">第 2 遍音频</button>
          </div>
        </div>
        <div class="prompt-strip" id="promptStrip"></div>
      </section>

      <main class="sentence-list" id="sentenceList"></main>
    </div>
  </div>

  <div class="word-pen-card" id="wordPenCard" role="dialog" aria-label="单词点读卡片" hidden>
    <div class="word-pen-header">
      <div class="word-pen-title-group">
        <span class="word-pen-word" id="penWord"></span>
        <span class="word-pen-pos" id="penPos"></span>
        <span class="word-pen-time" id="penTime"></span>
      </div>
      <button class="word-pen-close" id="penCloseBtn" type="button" aria-label="关闭">×</button>
    </div>
    <div class="word-pen-zh" id="penZh"></div>
    <div class="word-pen-status" id="penStatus" hidden></div>
    <div class="word-pen-actions">
      <button class="ctrl-btn primary pen-btn" id="penSpeakAudioBtn" type="button">🔊 朗读单词</button>
      <button class="ctrl-btn pen-btn" id="penPlaySentenceBtn" type="button" hidden>🔊 听整句原声</button>
      <button class="ctrl-btn pen-btn" id="penPlayFromBtn" type="button">▶ 从这里开始播放</button>
    </div>
  </div>

  <footer class="player-dock" id="playerDock" hidden>
    <div class="player-inner">
      <div class="progress-row">
        <span class="time-readout" id="curTime">0:00</span>
        <input type="range" class="seek-slider" id="seekSlider" min="0" max="100" step="0.05" value="0" aria-label="播放进度" />
        <span class="time-readout end" id="durTime">0:00</span>
      </div>
      <div class="controls-row">
        <div class="transport-group">
          <button class="ctrl-btn" id="prevSentBtn" type="button" title="上一句 (↑)">上一句</button>
          <button class="ctrl-btn primary" id="playPauseBtn" type="button" title="播放/暂停 (Space)">▶ 播放</button>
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
    window.__APP_DATA__ = __APP_DATA_JSON__;
    window.__EMBEDDED_AUDIO__ = __EMBEDDED_AUDIO_JSON__;
    window.__AUDIO_BASE__ = "../media/audio/";
  </script>
  __SCRIPT_BLOCK__
</body>
</html>
"""


def main():
    with open(PART1_PATH, "r", encoding="utf-8") as fp:
        part1 = json.load(fp)
    with open(PART2_PATH, "r", encoding="utf-8") as fp:
        part2 = json.load(fp)
    with open(GLOSSARY_PATH, "r", encoding="utf-8") as fp:
        glossary = json.load(fp)
    with open(CSS_PATH, "r", encoding="utf-8") as fp:
        css = fp.read()
    with open(JS_PATH, "r", encoding="utf-8") as fp:
        js = fp.read()

    app_data_json = json.dumps(
        {"part1": part1, "part2": part2, "glossary": glossary},
        ensure_ascii=False,
    )

    os.makedirs(WEB_DIR, exist_ok=True)

    # 1. Modular web/index.html (external CSS, JS, and ../media/audio/*.mp3)
    index_html = (
        HTML_SHELL
        .replace("__STYLE_BLOCK__", '<link rel="stylesheet" href="./styles.css" />')
        .replace("__APP_DATA_JSON__", app_data_json)
        .replace("__EMBEDDED_AUDIO_JSON__", "null")
        .replace("__SCRIPT_BLOCK__", '<script src="./app.js"></script>')
    )
    index_out = os.path.join(WEB_DIR, "index.html")
    with open(index_out, "w", encoding="utf-8") as fp:
        fp.write(index_html)
    print(f"Wrote {index_out} ({len(index_html):,} bytes)")

    # 2. Self-contained web/standalone.html (all 7 MP3s + CSS + JS embedded)
    embedded = {}
    for tr in [*part1, part2]:
        mp3_path = os.path.join(MEDIA_AUDIO_DIR, tr["file"])
        with open(mp3_path, "rb") as afp:
            b64 = base64.b64encode(afp.read()).decode("ascii")
        embedded[tr["file"]] = f"data:audio/mpeg;base64,{b64}"

    embedded_json = json.dumps(embedded, ensure_ascii=False)
    standalone_html = (
        HTML_SHELL
        .replace("__STYLE_BLOCK__", f"<style>\n{css}\n  </style>")
        .replace("__APP_DATA_JSON__", app_data_json)
        .replace("__EMBEDDED_AUDIO_JSON__", embedded_json)
        .replace("__SCRIPT_BLOCK__", f"<script>\n{js}\n  </script>")
    )
    standalone_out = os.path.join(WEB_DIR, "standalone.html")
    with open(standalone_out, "w", encoding="utf-8") as fp:
        fp.write(standalone_html)
    print(f"Wrote {standalone_out} ({len(standalone_html):,} bytes)")


if __name__ == "__main__":
    main()
