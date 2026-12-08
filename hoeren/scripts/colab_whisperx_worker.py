"""Remote GPU worker executed on Google Colab (L4 / T4) via google-colab-cli.

Runs Whisper large-v3 + WhisperX German forced alignment + optional speaker diarization,
writes /content/transcripts_whisperx.json, and releases GPU memory.
"""

import gc
import glob
import json
import os
import subprocess
import sys


def ensure_whisperx():
    try:
        import whisperx  # noqa: F401
    except ImportError:
        print("[worker] Installing whisperx & dependencies...", flush=True)
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-q", "whisperx", "faster-whisper"]
        )


def main():
    ensure_whisperx()
    import torch
    import whisperx

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is not available in this Colab runtime.")

    gpu_name = torch.cuda.get_device_name(0)
    print(f"[worker] Active GPU: {gpu_name}", flush=True)

    device = "cuda"
    compute_type = os.environ.get("WHISPER_COMPUTE_TYPE", "float16")
    batch_size = int(os.environ.get("WHISPER_BATCH_SIZE", "16"))
    model_name = os.environ.get("WHISPER_MODEL", "large-v3")
    do_diarize = os.environ.get("WHISPERX_DIARIZE", "0") == "1"
    hf_token = os.environ.get("HF_TOKEN", "").strip()
    audio_dir = os.environ.get("AUDIO_DIR", "/content/audio")
    out_path = os.environ.get("OUT_JSON", "/content/transcripts_whisperx.json")

    mp3_files = sorted(glob.glob(os.path.join(audio_dir, "*.mp3")))
    if not mp3_files:
        raise FileNotFoundError(f"No .mp3 files found in {audio_dir}")

    print(f"[worker] Loading Whisper {model_name} ({compute_type})...", flush=True)
    asr_model = whisperx.load_model(
        model_name,
        device,
        compute_type=compute_type,
        language="de",
    )

    print("[worker] Loading German wav2vec2 forced-alignment model...", flush=True)
    align_model, align_metadata = whisperx.load_align_model(
        language_code="de", device=device
    )

    diarize_model = None
    if do_diarize:
        if not hf_token:
            raise ValueError(
                "WHISPERX_DIARIZE=1 requires HF_TOKEN environment variable."
            )
        print("[worker] Loading pyannote speaker diarization pipeline...", flush=True)
        from whisperx.diarize import DiarizationPipeline

        diarize_model = DiarizationPipeline(use_auth_token=hf_token, device=device)

    results = {}
    for path in mp3_files:
        fname = os.path.basename(path)
        print(f"[worker] Processing {fname}...", flush=True)
        audio = whisperx.load_audio(path)
        duration = round(len(audio) / 16000.0, 3)

        asr_res = asr_model.transcribe(audio, batch_size=batch_size, language="de")
        aligned = whisperx.align(
            asr_res["segments"],
            align_model,
            align_metadata,
            audio,
            device,
            return_char_alignments=False,
        )

        if diarize_model is not None:
            diarize_segments = diarize_model(audio)
            aligned = whisperx.assign_word_speakers(diarize_segments, aligned)

        clean_segments = []
        for idx, seg in enumerate(aligned.get("segments", []), start=1):
            words = []
            for w in seg.get("words", []):
                if "start" not in w or "end" not in w:
                    continue
                item = {
                    "word": w.get("word", ""),
                    "start": round(float(w["start"]), 3),
                    "end": round(float(w["end"]), 3),
                    "score": round(float(w.get("score", 0.0)), 3),
                }
                if "speaker" in w:
                    item["speaker"] = w["speaker"]
                words.append(item)
            seg_obj = {
                "id": idx,
                "start": round(float(seg["start"]), 3),
                "end": round(float(seg["end"]), 3),
                "text": seg.get("text", "").strip(),
                "words": words,
            }
            if "speaker" in seg:
                seg_obj["speaker"] = seg["speaker"]
            clean_segments.append(seg_obj)

        results[fname] = {
            "duration": duration,
            "model": f"whisperx-{model_name}",
            "gpu": gpu_name,
            "diarized": diarize_model is not None,
            "segments": clean_segments,
        }
        print(
            f"[worker] Finished {fname}: {len(clean_segments)} aligned segments.",
            flush=True,
        )

    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(results, fp, ensure_ascii=False, indent=2)
    print(f"[worker] Saved results to {out_path}", flush=True)

    # Free GPU memory cleanly before runtime teardown
    del asr_model, align_model, diarize_model
    gc.collect()
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
