#!/usr/bin/env python3
"""Provision an on-demand Google Colab GPU (L4 / T4), run WhisperX large-v3,
download aligned transcripts, and immediately release the GPU runtime.
"""

import argparse
import glob
import os
import subprocess
import sys
import uuid


def run_cmd(cmd, check=True):
    print(f"[orchestrator] $ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, check=check)


def main():
    parser = argparse.ArgumentParser(
        description="Run WhisperX large-v3 on an ephemeral Colab L4/T4 GPU."
    )
    parser.add_argument(
        "--gpu",
        default="L4",
        choices=["L4", "T4"],
        help="Target Colab GPU accelerator (default: L4).",
    )
    parser.add_argument(
        "--fallback-t4",
        action="store_true",
        help="Fall back to T4 if L4 provisioning fails (e.g., quota/availability).",
    )
    parser.add_argument(
        "--auth",
        default="adc",
        choices=["adc", "oauth2"],
        help="google-colab-cli auth provider (default: adc).",
    )
    parser.add_argument(
        "--public-api",
        action="store_true",
        help="Pass --public-api to colab CLI.",
    )
    parser.add_argument(
        "--diarize",
        action="store_true",
        help="Enable pyannote speaker diarization (requires HF_TOKEN env var).",
    )
    parser.add_argument(
        "--out",
        default="data/transcripts_whisperx.json",
        help="Local output JSON path (default: data/transcripts_whisperx.json).",
    )
    args = parser.parse_args()

    if args.diarize and not os.environ.get("HF_TOKEN"):
        print(
            "Error: --diarize requires HF_TOKEN to be set in environment.",
            file=sys.stderr,
        )
        sys.exit(2)

    mp3_files = sorted(glob.glob("*.mp3"))
    if not mp3_files:
        print("Error: no *.mp3 files found in current directory.", file=sys.stderr)
        sys.exit(1)

    base_colab = ["colab", "--auth", args.auth]
    if args.public_api:
        base_colab.append("--public-api")

    # Verify auth before allocating any billable runtime
    whoami = subprocess.run(base_colab + ["whoami"], capture_output=True, text=True)
    if whoami.returncode != 0:
        print("[orchestrator] Colab CLI is not authenticated yet.", file=sys.stderr)
        print(whoami.stderr.strip(), file=sys.stderr)
        print(
            "\nAuthenticate first via:\n"
            "  gcloud auth application-default login \\\n"
            "    --scopes=openid,https://www.googleapis.com/auth/cloud-platform,"
            "https://www.googleapis.com/auth/userinfo.email,"
            "https://www.googleapis.com/auth/colaboratory\n"
            "or run with --auth oauth2.",
            file=sys.stderr,
        )
        sys.exit(1)

    session_name = f"wx-{uuid.uuid4().hex[:8]}"
    gpu_created = False

    try:
        try:
            run_cmd(base_colab + ["new", "-s", session_name, "--gpu", args.gpu])
            gpu_created = True
        except subprocess.CalledProcessError:
            if args.gpu == "L4" and args.fallback_t4:
                print("[orchestrator] L4 unavailable; falling back to T4...", flush=True)
                run_cmd(base_colab + ["new", "-s", session_name, "--gpu", "T4"])
                gpu_created = True
            else:
                raise

        # Ensure /content/audio exists and upload all MP3s
        run_cmd(
            base_colab
            + [
                "exec",
                "-s",
                session_name,
                "--",
            ]
        ) if False else None
        subprocess.run(
            base_colab + ["exec", "-s", session_name],
            input="import os; os.makedirs('/content/audio', exist_ok=True)\n",
            text=True,
            check=True,
        )

        for mp3 in mp3_files:
            run_cmd(
                base_colab
                + ["upload", "-s", session_name, mp3, f"/content/audio/{mp3}"]
            )

        worker_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "colab_whisperx_worker.py"
        )
        exec_cmd = base_colab + [
            "exec",
            "-s",
            session_name,
            "-f",
            worker_path,
            "--timeout",
            "0",
            "--env",
            f"WHISPERX_DIARIZE={'1' if args.diarize else '0'}",
        ]
        if args.diarize:
            exec_cmd.extend(["--env", f"HF_TOKEN={os.environ['HF_TOKEN']}"])

        run_cmd(exec_cmd)

        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        run_cmd(
            base_colab
            + ["download", "-s", session_name, "/content/transcripts_whisperx.json", args.out]
        )
        print(f"[orchestrator] Downloaded aligned transcript to {args.out}", flush=True)

    finally:
        if gpu_created:
            print(f"[orchestrator] Releasing GPU runtime {session_name}...", flush=True)
            subprocess.run(base_colab + ["stop", "-s", session_name], check=False)


if __name__ == "__main__":
    main()
