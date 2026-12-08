# Colab GPU WhisperX Pipeline (L4 / T4 + Whisper large-v3 + Forced Alignment)

## 1. Colab CLI (`google-colab-cli`)

Install locally with `uv` (installed at `~/.local/bin/colab`):

```bash
uv tool install google-colab-cli
```

Before spinning up an on-demand GPU runtime, authenticate once with Google Application Default Credentials (ADC):

```bash
gcloud auth application-default login \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
```

Verify authentication and quota:

```bash
colab --auth adc whoami
colab --auth adc usage
```

## 2. On-Demand L4 / T4 Execution & Immediate Teardown

Run Whisper `large-v3` + WhisperX German (`wav2vec2`) forced alignment on an L4 GPU (with automatic T4 fallback and guaranteed `colab stop` cleanup in `finally`, run inside `hoeren/`):

```bash
python3 scripts/run_colab_whisperx.py --gpu L4 --fallback-t4 --files media/audio/full/15-2.mp3 --out media/transcripts/transcripts_15-2_whisperx.json
```

To enable optional speaker diarization (`pyannote`), set `HF_TOKEN` and pass `--diarize`:

```bash
HF_TOKEN=hf_... python3 scripts/run_colab_whisperx.py --gpu L4 --fallback-t4 --diarize --files media/audio/full/15-2.mp3
```

## 3. Colab MCP Endpoint

Google's official hosted Colab MCP endpoint is `https://colaboratory.googleapis.com/mcp` (configured in `~/.gemini/config/mcp_config.json` and `scripts/colab_mcp_config.json`).
