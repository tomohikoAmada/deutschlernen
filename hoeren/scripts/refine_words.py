#!/usr/bin/env python3
"""Refine WhisperX word-level timestamps using CTC lag compensation + 10ms RMS energy valleys."""

import json
import os
import subprocess
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO_DIR = os.path.join(ROOT, "media", "audio")
TRANSCRIPTS_DIR = os.path.join(ROOT, "media", "transcripts")

STEP_MS = 10
WIN_MS = 20
SR = 16000
CTC_LAG_S = 0.045  # wav2vec2_voxpopuli_base_10k_asr_de CTC emission lag (~45ms)


def load_rms_envelope(mp3_path):
    cmd = [
        "ffmpeg", "-v", "error", "-i", mp3_path,
        "-ar", str(SR), "-ac", "1", "-f", "s16le", "-",
    ]
    pcm_bytes = subprocess.check_output(cmd)
    pcm = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    step = int(SR * STEP_MS / 1000)
    win = int(SR * WIN_MS / 1000)
    n = max(1, (len(pcm) - win) // step + 1)
    env = np.empty(n, dtype=np.float32)
    for i in range(n):
        seg = pcm[i * step : i * step + win]
        env[i] = float(np.sqrt(np.mean(seg * seg) + 1e-12))
    noise = float(np.percentile(env, 15))
    return env, max(noise * 2.8, 0.008)


def refine_words(words, sent_start, sent_end, env, thresh):
    if not words:
        return words

    n = len(env)

    def t2i(t):
        return max(0, min(n - 1, int(round(t * 1000.0 / STEP_MS))))

    def i2t(i):
        return round(i * STEP_MS / 1000.0, 3)

    # 1. Compensate CTC lag and enforce monotonic ordering within [sent_start, sent_end]
    est = []
    for w in words:
        ws = max(sent_start, float(w["start"]) - CTC_LAG_S)
        we = min(sent_end, max(ws + 0.05, float(w["end"]) - CTC_LAG_S))
        est.append([ws, we])

    # 2. Snap first word start to actual onset near est[0][0]
    lo0 = t2i(max(0.0, est[0][0] - 0.18))
    hi0 = t2i(min(est[0][1] - 0.03, est[0][0] + 0.06))
    if lo0 <= hi0:
        best = lo0 + int(np.argmin(env[lo0 : hi0 + 1]))
        while best < hi0 and env[best] < thresh:
            best += 1
        est[0][0] = max(0.0, i2t(max(0, best - 1)))

    # 3. Snap each inter-word boundary to local energy minimum within +/- 40ms
    for k in range(len(est) - 1):
        mid = 0.5 * (est[k][1] + est[k + 1][0])
        lo = t2i(max(est[k][0] + 0.04, mid - 0.04))
        hi = t2i(min(est[k + 1][1] - 0.04, mid + 0.04))
        if lo < hi:
            valley = lo + int(np.argmin(env[lo : hi + 1]))
            bt = i2t(valley)
            est[k][1] = bt
            est[k + 1][0] = bt
        else:
            bt = round(mid, 3)
            est[k][1] = bt
            est[k + 1][0] = bt

    # 4. Trim trailing silence on the last word (stop at first >=150ms silent run)
    last_s = est[-1][0]
    last_e_idx = t2i(min(sent_end + 0.05, est[-1][1] + 0.08))
    start_idx = t2i(last_s + 0.05)
    if start_idx < last_e_idx:
        silent_run = 0
        end_idx = last_e_idx
        for idx in range(start_idx, last_e_idx + 1):
            if env[idx] < thresh:
                silent_run += 1
                if silent_run >= 15:  # 150ms continuous silence
                    end_idx = idx - silent_run + 2
                    break
            else:
                silent_run = 0
        est[-1][1] = min(sent_end + 0.05, max(last_s + 0.08, i2t(end_idx)))

    refined = []
    for w, (s, e) in zip(words, est):
        s_r = round(s, 3)
        e_r = round(max(s_r + 0.05, e), 3)
        refined.append({
            "word": w["word"],
            "start": s_r,
            "end": e_r,
        })
    return refined


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Refine word boundaries on isolated candidate JSONs.")
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Isolated output directory (required to protect frozen baseline transcripts).",
    )
    parser.add_argument(
        "--force-overwrite-frozen",
        action="store_true",
        help="Explicitly override M0 freeze guard (NOT recommended).",
    )
    args = parser.parse_args()

    if not args.out_dir and not args.force_overwrite_frozen:
        raise SystemExit(
            "Refusing to overwrite frozen baseline media/transcripts/*.json in place (M0 freeze guard). "
            "Pass --out-dir <isolated_dir> to write candidate outputs safely."
        )

    out_dir = os.path.abspath(args.out_dir) if args.out_dir else TRANSCRIPTS_DIR
    os.makedirs(out_dir, exist_ok=True)
    env_cache = {}

    def get_env(rel_file):
        if rel_file not in env_cache:
            env_cache[rel_file] = load_rms_envelope(os.path.join(AUDIO_DIR, rel_file))
        return env_cache[rel_file]

    # Refine 15-1 tracks.json
    t1_path = os.path.join(TRANSCRIPTS_DIR, "tracks.json")
    with open(t1_path, "r", encoding="utf-8") as fp:
        t1 = json.load(fp)
    for tr in t1:
        env, thresh = get_env(tr["file"])
        for s in tr["sentences"]:
            for pk in ("p1", "p2"):
                span = s[pk]
                if "words" in span:
                    span["words"] = refine_words(span["words"], span["start"], span["end"], env, thresh)
    with open(os.path.join(out_dir, "tracks.json"), "w", encoding="utf-8") as fp:
        json.dump(t1, fp, ensure_ascii=False, indent=2)

    # Refine 15-2.json
    t2_path = os.path.join(TRANSCRIPTS_DIR, "15-2.json")
    with open(t2_path, "r", encoding="utf-8") as fp:
        t2 = json.load(fp)
    env2, thresh2 = get_env(t2["file"])
    for s in t2["sentences"]:
        s["words"] = refine_words(s["words"], s["start"], s["end"], env2, thresh2)
    with open(os.path.join(out_dir, "15-2.json"), "w", encoding="utf-8") as fp:
        json.dump(t2, fp, ensure_ascii=False, indent=2)

    print("Sample 15-1 Beispiel s1 p1:", t1[0]["sentences"][0]["p1"]["words"])
    print("Sample 15-2 s6:", t2["sentences"][5]["words"])


if __name__ == "__main__":
    main()
