<!--
source: a799d193ec9f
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

### Piper TTS (CPU)

Fast CPU synthesis with pre-trained voices:

| Voice | Description | Language |
|-------|----------|------|
| **Dmitry** | Male voice, medium quality | Russian |
| **Irina** | Female voice, medium quality | Russian |

## Choosing a Voice

1. Choose the engine (XTTS or Piper)
2. Choose a voice from the list
3. Click "Apply"

The current voice is shown in the section header.

## XTTS Parameters

| Parameter | Description | Range | Default |
|----------|----------|----------|--------------|
| **Speed** | Speech rate | 0.5 - 2.0 | 1.0 |
| **Temperature** | Variability | 0.1 - 1.0 | 0.7 |
| **Top K** | Sampling | 1 - 100 | 50 |
| **Top P** | Nucleus sampling | 0.0 - 1.0 | 0.85 |
| **Repetition Penalty** | Penalty for repetition | 1.0 - 2.0 | 1.0 |
| **Length Penalty** | Penalty for length | 0.5 - 2.0 | 1.0 |

## Presets

> **Workspace filtering:** Custom presets are filtered by the `workspace_id` from the JWT. Built-in (builtin) presets are available in every workspace.

### Creating a Preset

1. Adjust the parameters
2. Click "Save as preset"
3. Enter a name
4. The preset appears in the list

### Managing Presets

- **Load** — apply the preset's parameters
- **Update** — save the current parameters to the preset
- **Delete** — delete the preset

### Built-in Presets

| Preset | Description |
|--------|----------|
| **Default** | Balanced settings |
| **Fast** | Fast synthesis, lower quality |
| **Quality** | High quality, slower |
| **Expressive** | Emotional speech |

## Testing

### Synthesis Test

1. Enter text in the field
2. Click "Synthesize"
3. Listen to the result
4. Download the audio if needed

### Caching

- **Cache status** — shows the number of cached phrases
- **Clear cache** — delete all cached audio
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
