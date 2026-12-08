#!/usr/bin/env python3
"""M0: Freeze baseline artifacts (SHA-256 + archives) and generate the 1,722-word inventory,
120-sample stratified dev/eval split (seed=20261208), mandatory regression list, and review sheet.
"""

import csv
import hashlib
import json
import os
import random
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE_DIR = os.path.join(ROOT, "baseline", "m0_74fba11")
ARCHIVE_DIR = os.path.join(BASELINE_DIR, "archive")
SEED = 20261208


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def clean_tok(w):
    return w.strip(".,!?;:\"„“()[]")


def actual_reading_hint(rec_id, s_idx, word, tokens, w_idx):
    c = clean_tok(word)
    if rec_id == "15-1_Text1" and s_idx == 8:
        if c == "75,90":
            return "fünfundsiebzig Euro neunzig (span 1/2: 75,90 + Euro)"
        if c == "Euro":
            return "Euro (spoken between 75 and 90)"
    if rec_id == "15-1_Text2" and s_idx == 7 and "800-302-056" in c:
        return "phone_digits (needs M2 listening verification)"
    if "www." in c:
        return "url_spelled"
    if any(ch.isdigit() for ch in c):
        return f"numeral ({c})"
    return c


def detect_disputes(rec_id, s_idx, pass_key, w_idx, tokens, w_obj, dur_ms):
    reasons = []
    if dur_ms <= 0:
        reasons.append("zero_duration")
    elif dur_ms <= 80:
        reasons.append("short_le_80ms")
    c = clean_tok(w_obj["word"])
    if "www." in c:
        reasons.append("url")
    if "800-302-056" in c:
        reasons.append("phone_number")
    if rec_id == "15-1_Text1" and s_idx == 8 and c in ("75,90", "Euro", "zu", "zahlen"):
        reasons.append("amount_word_order")
    elif any(ch.isdigit() for ch in c):
        reasons.append("numeral")
    if (rec_id, s_idx) in {
        ("15-1_Text4", 7),
        ("15-1_Text1", 8),
        ("15-2", 11),
        ("15-2", 1),
        ("15-2", 10),
        ("15-1_Beispiel", 1),
        ("15-2", 6),
    }:
        reasons.append("known_case_study")
    if rec_id == "15-1_Text1" and c in ("Es", "Passämter", "hat"):
        reasons.append("plan_dispute_candidate")
    return ";".join(reasons)


def build_occurrences(tracks_15_1, track_15_2):
    rows = []

    def add_sentence(rec_id, track_id, s_idx, pass_key, sent_de, s_start, s_end, words):
        tokens = [w["word"] for w in words]
        n = len(words)
        for wi, w in enumerate(words):
            pos = "single" if n == 1 else ("start" if wi == 0 else ("end" if wi == n - 1 else "mid"))
            dur_ms = round((float(w["end"]) - float(w["start"])) * 1000.0, 1)
            key = f"{rec_id}::{s_idx}::{pass_key}::{wi}"
            rows.append({
                "key": key,
                "recording_id": rec_id,
                "track_id": track_id,
                "sentence_idx": s_idx,
                "pass_key": pass_key,
                "word_idx": wi,
                "word": w["word"],
                "actual_reading_hint": actual_reading_hint(rec_id, s_idx, w["word"], tokens, wi),
                "prev_word": words[wi - 1]["word"] if wi > 0 else "",
                "next_word": words[wi + 1]["word"] if wi + 1 < n else "",
                "start": round(float(w["start"]), 3),
                "end": round(float(w["end"]), 3),
                "duration_ms": dur_ms,
                "sentence_start": round(float(s_start), 3),
                "sentence_end": round(float(s_end), 3),
                "position_in_sentence": pos,
                "dispute_reasons": detect_disputes(rec_id, s_idx, pass_key, wi, tokens, w, dur_ms),
                "sentence_de": sent_de,
            })

    for tr in tracks_15_1:
        rec_id = os.path.splitext(os.path.basename(tr["file"]))[0]
        for s in tr["sentences"]:
            for pk in ("p1", "p2"):
                span = s[pk]
                add_sentence(rec_id, tr["id"], s["index"], pk, s["de"], span["start"], span["end"], span["words"])

    for s in track_15_2["sentences"]:
        add_sentence("15-2", track_15_2["id"], s["index"], "p1", s["de"], s["start"], s["end"], s["words"])

    return rows


def build_splits(rows):
    rng = random.Random(SEED)

    # Known/heard sentences pinned strictly to dev_60 (never in eval_60_sealed)
    pinned_dev_sentences = {
        ("15-1_Text4", 7),   # Eintritt frei.
        ("15-1_Text1", 8),   # 75,90 Euro
        ("15-2", 11),        # haben
        ("15-2", 1),         # Teil 2
        ("15-2", 10),        # 2009
        ("15-1_Beispiel", 1),# Herzlich willkommen
        ("15-2", 6),         # Dampferschifffahrt
    }

    # Priority examples for dev_60 from pinned sentences
    pinned_dev_keys = [
        "15-1_Text4::7::p1::1",    # frei. (p1)
        "15-1_Text4::7::p2::1",    # frei. (p2)
        "15-1_Text4::7::p1::0",    # Eintritt (p1)
        "15-1_Text1::8::p1::4",    # 75,90 (p1)
        "15-1_Text1::8::p1::5",    # Euro (p1)
        "15-1_Text1::8::p2::4",    # 75,90 (p2)
        "15-1_Text1::8::p2::5",    # Euro (p2)
        "15-1_Beispiel::1::p1::1", # willkommen (p1)
        "15-1_Beispiel::1::p2::0", # Herzlich (p2)
        "15-2::11::p1::1",         # haben
        "15-2::1::p1::1",          # 2
        "15-2::10::p1::16",        # 2009.
        "15-2::6::p1::4",          # Dampferschifffahrt
    ]

    by_key = {r["key"]: r for r in rows}
    dev_items = [by_key[k] for k in pinned_dev_keys if k in by_key]
    used_keys = {r["key"] for r in dev_items}

    # Group eligible candidates by (recording_id, sentence_idx) so p1 & p2 of same sentence never split across dev/eval
    eligible = [r for r in rows if (r["recording_id"], r["sentence_idx"]) not in pinned_dev_sentences]
    sent_groups = {}
    for r in eligible:
        sent_groups.setdefault((r["recording_id"], r["sentence_idx"]), []).append(r)

    # Allocate sentence groups into eval_pool vs dev_pool (50/50 per recording)
    eval_pool = []
    dev_pool = [r for r in rows if (r["recording_id"], r["sentence_idx"]) in pinned_dev_sentences and r["key"] not in used_keys]

    recordings = sorted({r["recording_id"] for r in rows})
    for rec in recordings:
        rec_sids = sorted([k for k in sent_groups if k[0] == rec])
        rng.shuffle(rec_sids)
        half = len(rec_sids) // 2
        for sid in rec_sids[:half]:
            eval_pool.extend(sent_groups[sid])
        for sid in rec_sids[half:]:
            dev_pool.extend(sent_groups[sid])

    # Stratified sampling for eval_60_sealed: 18 from 15-2 + 7 from each of the 6 15-1 tracks = 60
    eval_targets = {
        "15-1_Beispiel": 7,
        "15-1_Text1": 7,
        "15-1_Text2": 7,
        "15-1_Text3": 7,
        "15-1_Text4": 7,
        "15-1_Text5": 7,
        "15-2": 18,
    }
    eval_items = []
    for rec, target_n in eval_targets.items():
        cands = [r for r in eval_pool if r["recording_id"] == rec]
        by_pos = {p: [r for r in cands if r["position_in_sentence"] == p] for p in ("start", "mid", "end")}
        for p in by_pos:
            rng.shuffle(by_pos[p])
        picked = []
        # Guarantee start, mid, end representation
        for p in ("start", "end", "mid", "mid", "start", "end", "mid"):
            if len(picked) >= target_n:
                break
            if by_pos[p]:
                picked.append(by_pos[p].pop())
        rem = [r for p in ("mid", "start", "end") for r in by_pos[p]]
        rng.shuffle(rem)
        while len(picked) < target_n and rem:
            picked.append(rem.pop())
        eval_items.extend(picked)

    # Top up dev_items to 60 from dev_pool (stratified across recordings)
    dev_need = 60 - len(dev_items)
    rng.shuffle(dev_pool)
    dev_by_rec = {rec: [r for r in dev_pool if r["recording_id"] == rec] for rec in recordings}
    while len(dev_items) < 60:
        progressed = False
        for rec in recordings:
            if len(dev_items) >= 60:
                break
            if dev_by_rec[rec]:
                cand = dev_by_rec[rec].pop()
                if cand["key"] not in used_keys:
                    dev_items.append(cand)
                    used_keys.add(cand["key"])
                    progressed = True
        if not progressed:
            break

    return dev_items[:60], eval_items[:60]


def build_mandatory_regression(rows):
    by_rec_sent = {}
    for r in rows:
        by_rec_sent.setdefault((r["recording_id"], r["sentence_idx"], r["pass_key"]), []).append(r)

    targets = [
        ("15-1_Text4", 7, "p1", ["Eintritt", "frei."], "M4: p1 Eintritt frei"),
        ("15-1_Text4", 7, "p2", ["Eintritt", "frei."], "M4: p2 Eintritt frei"),
        ("15-2", 11, "p1", ["haben"], "M4: short verb haben"),
        ("15-2", 1, "p1", ["2"], "M4: numeral 2"),
        ("15-2", 10, "p1", ["2009."], "M4: numeral 2009"),
        ("15-1_Text4", 5, "p1", ["bei"], "M4: weak function word bei"),
        ("15-1_Text5", 5, "p1", ["den"], "M4: weak function word den"),
        ("15-1_Text2", 8, "p1", ["Ich", "wiederhole:", "www.handelsblatt-shop.com."], "M4: p1 repeat + URL"),
        ("15-1_Text2", 8, "p2", ["Ich", "wiederhole:", "www.handelsblatt-shop.com."], "M4: p2 repeat + URL"),
        ("15-1_Text1", 8, "p1", ["75,90", "Euro", "zu", "zahlen."], "M4: p1 amount + zu zahlen"),
        ("15-1_Text1", 8, "p2", ["75,90", "Euro", "zu", "zahlen."], "M4: p2 amount + zu zahlen"),
        ("15-1_Text2", 7, "p1", ["800-302-056."], "M4: p1 phone number"),
        ("15-1_Text2", 7, "p2", ["800-302-056."], "M4: p2 phone number"),
        ("15-1_Beispiel", 1, "p1", ["Herzlich", "willkommen"], "M4: p1 pass-switch check"),
        ("15-1_Beispiel", 1, "p2", ["Herzlich", "willkommen"], "M4: p2 pass-switch check"),
    ]

    out = []
    seen = set()
    for rec, s_idx, pk, words_match, note in targets:
        for r in by_rec_sent.get((rec, s_idx, pk), []):
            if r["word"] in words_match and r["key"] not in seen:
                seen.add(r["key"])
                item = dict(r)
                item["regression_note"] = note
                out.append(item)

    # Also include Es / Passämter / hat from 15-1_Text1
    for r in rows:
        if r["recording_id"] == "15-1_Text1" and clean_tok(r["word"]) in ("Es", "Passämter", "hat") and r["key"] not in seen:
            seen.add(r["key"])
            item = dict(r)
            item["regression_note"] = "M4: Text1 Es / Passämter hat"
            out.append(item)

    return out


def write_csv(path, rows, fieldnames):
    with open(path, "w", encoding="utf-8", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def main():
    os.makedirs(ARCHIVE_DIR, exist_ok=True)

    # 1. Archive baseline web & transcript artifacts before M1 modifications
    archive_files = [
        "media/transcripts/tracks.json",
        "media/transcripts/15-2.json",
        "media/transcripts/glossary.json",
        "web/index.html",
        "web/standalone.html",
        "web/app.js",
        "web/styles.css",
    ]
    for rel in archive_files:
        src = os.path.join(ROOT, rel)
        dst = os.path.join(ARCHIVE_DIR, os.path.basename(rel))
        if not os.path.exists(dst):
            shutil.copy2(src, dst)

    # 2. Record SHA-256 manifest of all baseline files
    manifest_paths = [
        "media/audio/full/15-1.mp3",
        "media/audio/full/15-2.mp3",
        "media/audio/clips/15-1_Beispiel.mp3",
        "media/audio/clips/15-1_Text1.mp3",
        "media/audio/clips/15-1_Text2.mp3",
        "media/audio/clips/15-1_Text3.mp3",
        "media/audio/clips/15-1_Text4.mp3",
        "media/audio/clips/15-1_Text5.mp3",
        "media/transcripts/tracks.json",
        "media/transcripts/15-2.json",
        "media/transcripts/glossary.json",
        "media/transcripts/transcripts_15-1_whisperx.json",
        "media/transcripts/transcripts_15-2_whisperx.json",
        "scripts/build_tracks.py",
        "scripts/build_web.py",
        "scripts/colab_whisperx_worker.py",
        "scripts/refine_words.py",
        "scripts/run_colab_whisperx.py",
    ]
    # Compute hashes against archived copies for web/ + transcripts/ so manifest stays reproducible even after M1
    hashes = {}
    for rel in manifest_paths:
        arch_candidate = os.path.join(ARCHIVE_DIR, os.path.basename(rel))
        p = arch_candidate if rel in archive_files and os.path.exists(arch_candidate) else os.path.join(ROOT, rel)
        hashes[rel] = sha256_file(p)
    for rel in ("web/index.html", "web/standalone.html", "web/app.js", "web/styles.css"):
        hashes[rel] = sha256_file(os.path.join(ARCHIVE_DIR, os.path.basename(rel)))

    manifest = {
        "baseline_commit": "74fba11f2c271f8fdaf88dcc7f1e21e8c08fce81",
        "frozen_at": "2026-12-08",
        "random_seed": SEED,
        "models_and_params": {
            "asr_model": "whisperx-large-v3",
            "compute_type": "float16",
            "align_model": "wav2vec2_voxpopuli_base_10k_asr_de",
            "refine_ctc_lag_s": 0.045,
            "refine_step_ms": 10,
            "refine_win_ms": 20,
            "note": "Baseline tracks.json and 15-2.json are frozen; refine_words.py must not be re-run in place.",
        },
        "sha256": hashes,
    }
    with open(os.path.join(BASELINE_DIR, "manifest.json"), "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, ensure_ascii=False, indent=2)

    # 3. Build 1,722-word occurrences table from frozen baseline transcripts
    with open(os.path.join(ARCHIVE_DIR, "tracks.json"), "r", encoding="utf-8") as fp:
        tracks_15_1 = json.load(fp)
    with open(os.path.join(ARCHIVE_DIR, "15-2.json"), "r", encoding="utf-8") as fp:
        track_15_2 = json.load(fp)

    rows = build_occurrences(tracks_15_1, track_15_2)
    occ_fields = [
        "key", "recording_id", "track_id", "sentence_idx", "pass_key", "word_idx",
        "word", "actual_reading_hint", "prev_word", "next_word",
        "start", "end", "duration_ms", "sentence_start", "sentence_end",
        "position_in_sentence", "dispute_reasons", "sentence_de",
    ]
    write_csv(os.path.join(BASELINE_DIR, "word_occurrences.csv"), rows, occ_fields)
    with open(os.path.join(BASELINE_DIR, "word_occurrences.json"), "w", encoding="utf-8") as fp:
        json.dump(rows, fp, ensure_ascii=False, indent=2)

    # 4. Build 120-sample stratified dev/eval split + mandatory regression
    dev_60, eval_60 = build_splits(rows)
    mandatory = build_mandatory_regression(rows)

    write_csv(os.path.join(BASELINE_DIR, "dev_60.csv"), dev_60, occ_fields)
    write_csv(os.path.join(BASELINE_DIR, "eval_60_sealed.csv"), eval_60, occ_fields)
    with open(os.path.join(BASELINE_DIR, "split_120.json"), "w", encoding="utf-8") as fp:
        json.dump({"seed": SEED, "dev_60": dev_60, "eval_60_sealed": eval_60}, fp, ensure_ascii=False, indent=2)

    reg_fields = occ_fields + ["regression_note"]
    write_csv(os.path.join(BASELINE_DIR, "must_listen_regression.csv"), mandatory, reg_fields)
    with open(os.path.join(BASELINE_DIR, "must_listen_regression.json"), "w", encoding="utf-8") as fp:
        json.dump(mandatory, fp, ensure_ascii=False, indent=2)

    # 5. Generate dual-reviewer blind listening worksheet
    review_fields = [
        "split", "key", "recording_id", "sentence_idx", "pass_key", "word_idx",
        "word", "prev_word", "next_word", "start", "end", "duration_ms",
        "reviewer_a_start_min", "reviewer_a_start_max", "reviewer_a_end_min", "reviewer_a_end_max", "reviewer_a_label",
        "reviewer_b_start_min", "reviewer_b_start_max", "reviewer_b_end_min", "reviewer_b_end_max", "reviewer_b_label",
        "diff_gt_30ms_or_label_mismatch", "adjudicated_label", "notes",
    ]
    review_rows = [dict(r, split="dev_60") for r in dev_60] + [dict(r, split="eval_60_sealed") for r in eval_60]
    write_csv(os.path.join(BASELINE_DIR, "review_worksheet.csv"), review_rows, review_fields)

    eval_15_2_count = sum(1 for r in eval_60 if r["recording_id"] == "15-2")
    print(f"M0 frozen in {BASELINE_DIR}")
    print(f"  total occurrences: {len(rows)}")
    print(f"  dev_60: {len(dev_60)}, eval_60_sealed: {len(eval_60)} (15-2 count: {eval_15_2_count})")
    print(f"  mandatory regression items: {len(mandatory)}")


if __name__ == "__main__":
    main()
