# Colab GPU WhisperX Pipeline (L4 / T4 + Whisper large-v3 + Forced Alignment)

## 1. Colab CLI (`google-colab-cli`)

`google-colab-cli` (`colab`) is installed in the cloud VM. Before spinning up an on-demand GPU runtime, authenticate once with Google Application Default Credentials (ADC) including the `colaboratory` scope:

```bash
gcloud auth application-default login \
  --no-launch-browser \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
```

Verify authentication:

```bash
colab --auth adc whoami
```

## 2. On-Demand L4 / T4 Execution & Immediate Teardown

Run Whisper `large-v3` + WhisperX German (`wav2vec2`) forced alignment on an L4 GPU (with automatic T4 fallback and guaranteed `colab stop` cleanup in `finally`):

```bash
python3 scripts/run_colab_whisperx.py --gpu L4 --fallback-t4
```

To enable optional speaker diarization (`pyannote`), set `HF_TOKEN` and pass `--diarize`:

```bash
HF_TOKEN=hf_... python3 scripts/run_colab_whisperx.py --gpu L4 --fallback-t4 --diarize
```

## 3. Colab MCP Endpoint

Google's official hosted Colab MCP endpoint is `https://colaboratory.googleapis.com/mcp` (see `scripts/colab_mcp_config.json`). Add it to your MCP client configuration and authenticate with your Google account to manage runtimes via `create_runtime` / `execute_code` / `delete_runtime`.
