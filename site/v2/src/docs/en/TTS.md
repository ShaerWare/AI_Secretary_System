<!--
source: d04015982fac
name: Speech Synthesis and Voices
title: Speech Synthesis and Voice Cloning (XTTS, Piper) — Sekretar24
description: Configure voices and synthesis parameters, manage presets and test TTS in Sekretar24: XTTS v2 voice cloning on GPU and fast Piper voices on CPU.
-->
# TTS (Speech Synthesis)

Configuring voices and synthesis parameters, and testing TTS.

## Screenshot

<!-- Insert a screenshot of the TTS page -->
![TTS](images/tts.png)

## Available Voices

### XTTS v2 (GPU)

High-quality voice cloning on GPU:

| Voice | Description | Requirements |
|-------|----------|------------|
| **Anna** | Female voice, friendly | CUDA GPU |
| **Marina** | Female voice, professional | CUDA GPU |

### OpenVoice v2 (GPU)

| Voice | Description | Requirements |
|-------|----------|------------|
| **Marina (OpenVoice)** | A clone of Marina's voice for GPUs where XTTS doesn't work | CUDA GPU (CC 6.1+) |

### Piper TTS (CPU)

Fast CPU synthesis with pre-trained voices:

| Voice | Description | Language |
|-------|----------|------|
| **Dmitry** | Male voice, medium quality | Russian |
| **Irina** | Female voice, medium quality | Russian |

## Choosing a Voice

1. Voices are grouped by engine (XTTS, OpenVoice, Piper)
2. Click a voice card — it becomes active right away
3. The play button on the card plays a sample of the voice

The current voice is shown in the section header.

## XTTS Parameters

| Parameter | Description | Range | Default |
|----------|----------|----------|--------------|
| **Speed** | Speech rate | 0.5 - 2.0 | 0.98 |
| **Temperature** | Variability | 0.1 - 1.0 | 0.75 |
| **Top K** | Sampling | 1 - 100 | 55 |
| **Top P** | Nucleus sampling | 0.1 - 1.0 | 0.88 |
| **Repetition Penalty** | Penalty for repetition | 1.0 - 10.0 | 4.0 |
| **GPT Cond Length** | Length of the voice sample used for conditioning, sec | 6 - 30 | 20 |

## Presets

> **Workspace filtering:** Custom presets are filtered by the `workspace_id` from the JWT. Built-in (builtin) presets are available in every workspace.

### Creating a Preset

1. Adjust the parameters
2. In the Custom Presets section, click "Create"
3. Enter a name and click "Create"
4. The preset appears in the list

### Managing Presets

- **Built-in preset** — click its button above the parameters to apply it
- **Delete** — delete a custom preset (trash icon)

### Built-in Presets

| Preset | Description |
|--------|----------|
| **Natural** | As natural as possible, used by default |
| **Neutral** | Neutral business tone |
| **Warm** | Soft, friendly speech |
| **Energetic** | Faster and more expressive |
| **Calm** | Slower and steadier |

## Testing

### Synthesis Test

1. Enter text in the field
2. Click "Synthesize"
3. Listen to the result
4. Download the audio if needed

### Caching

- **Cache status** — shows the number of cached phrases
- **Clear** — delete all cached audio
- Caching speeds up repeated synthesis of identical phrases

## TTS Streaming

Streaming endpoints are available for telephony and real-time use:

```
POST /admin/tts/stream  — HTTP chunked streaming
WS /admin/tts/ws/stream — WebSocket streaming
```

Target latency: <500ms to first audio.

---

← [[LLM]] | [[FAQ]] →
