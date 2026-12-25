<!--
source: 78e1eb24ccbc
name: GSM Telephony
title: AI Secretary on the Phone: Calls and SMS via a GSM Modem — Sekretar24
description: Telephony for the AI secretary via the SIM7600E-H GSM module: answering calls, an AI answering machine and SMS. Connecting and configuring the module.
-->
# GSM Telephony

Manage the SIM7600E-H GSM module for voice calls and SMS.

## Screenshot

<!-- Insert a screenshot of the GSM page -->
![GSM](images/gsm.png)

## Concept

The system supports GSM telephony via the SIM7600E-H module:
- Answering incoming voice calls
- AI answering machine
- Sending and receiving SMS
- Missed call notifications

### Architecture

```
Incoming call → GSM module → STT → LLM → TTS → GSM module → Caller
                     ↓
              SMS notifications
```

## Tabs

### Status

GSM module information:

| Parameter | Description |
|----------|----------|
| **State** | Disconnected / Initializing / Ready / In Call |
| **Signal** | Signal strength (0-100%) |
| **SIM** | SIM card status (Ready / PIN / PUK) |
| **Network** | Operator name, registration |
| **Number** | SIM phone number |

#### Quick actions

| Button | Description |
|--------|----------|
| 🔌 **Initialize** | Connect to the module (shown while the module is not connected) |
| 📞 **Call** | Dial a number |
| 📴 **Hang up** | End the current call (in the "Active call" card) |

### Calls

Call history:

| Column | Description |
|---------|----------|
| **Direction** | Incoming / Outgoing |
| **Number** | Caller's number |
| **Status** | Completed / Missed / Failed |
| **Start** | Start time |
| **Duration** | Call duration |

### SMS

#### Sending SMS

| Field | Description |
|------|----------|
| **Number** | Recipient's number (+7...) |
| **Text** | Message text (up to 160 Latin characters, up to 70 Cyrillic — Cyrillic is sent in UCS2) |

#### Conversations

Messages are grouped by the contact's number: the list of conversations is on the left, the dialog with a reply field on the right. The "Read SMS from SIM" button fetches the messages stored on the SIM card.

| Column | Description |
|---------|----------|
| **Direction** | Incoming / Outgoing |
| **Number** | Contact's number |
| **Text** | Content |
| **Time** | Date and time |
| **Status** | Delivered / Pending / Failed |

### Settings

The tab shows whether the voice assistant service is active ("Service active" / "Service unavailable") and its settings (the "Save" button):

| Parameter | Description |
|----------|----------|
| **LLM provider** | "Default (system)", vLLM (local) or one of the cloud providers |
| **TTS engine** | XTTS v2 (voice cloning, GPU) or Piper (ready-made voices, CPU) |
| **Piper voice** | Irina (female) or Dmitri (male) |
| **Auto-answer** | Answer calls automatically; rings before answering |
| **Auto-reply to incoming SMS** | The assistant receives an SMS, generates a reply via the LLM and sends an SMS back |
| **Greeting** | The assistant's first phrase when answering a call |
| **System prompt** | Instruction for the LLM: role, answer style, restrictions |
| **Knowledge base (RAG)** | Off / All collections / Selected collections |

The module parameters below are not shown in the interface — they are set via the API (`GET/PUT /admin/gsm/config`).

#### Ports

| Parameter | Description | Default |
|----------|----------|--------------|
| **AT port** | Port for AT commands | empty — detected automatically (`/dev/serial/by-id/…-if02-port0`) |
| **Audio port** | Port for PCM audio | empty — detected automatically (`/dev/serial/by-id/…-if04-port0`) |
| **Baud rate** | Port speed | 115200 |
| **Network mode** (`network_mode_cnmp`) | `AT+CNMP`: 2 — auto (LTE + GSM), 13 — GSM only, 14 — 3G only | 2 |

The `/dev/ttyUSB*` numbers can shift after the modem reconnects, so the ports are found through the stable `/dev/serial/by-id/` links. Don't set «3G only» if the operator has no 3G network (Motiv, for example): the modem stays without a network, and neither SMS nor calls go through.

#### Auto-answer

| Parameter | Description |
|----------|----------|
| **Auto-answer** | Enable automatic answering |
| **Rings before answer** | Number of rings |
| **Greeting** | Greeting text |
| **Farewell** | Farewell text |
| **Busy** | Message when busy |

#### Number filtering

| Parameter | Description |
|----------|----------|
| **Whitelist** | Allowed numbers (if empty — all) |
| **Blacklist** | Blocked numbers |

#### SMS notifications

| Parameter | Description |
|----------|----------|
| **Enable** | Send SMS notifications |
| **Notification number** | Where to send them |
| **Missed call template** | Text for a missed call |
| **Voicemail template** | Text for a voice message |

#### Timeouts

| Parameter | Description | Default |
|----------|----------|--------------|
| **Silence** | Silence timeout (sec) | 5 |
| **Max. duration** | Maximum call length (sec) | 300 |

### Debug

A console for sending AT commands directly to the module.

#### Quick commands

| Command | Description |
|---------|----------|
| `AT` | Connection check |
| `ATI` | Module information |
| `AT+CSQ` | Signal strength |
| `AT+CPIN?` | SIM status |
| `AT+COPS?` | Current operator |
| `AT+CREG?` | Network registration |

#### Available ports

List of detected serial ports:
- `/dev/ttyUSB*` — USB serial
- `/dev/ttyACM*` — ACM modems

## Voice calls — PCM audio

Audio between the modem and the system is transferred as PCM (Pulse Code Modulation) over the modem's audio port (USB interface 4, usually `/dev/ttyUSB4`).

### PCM parameters

| Parameter | Value |
|----------|----------|
| **Sample rate** | 8000 Hz |
| **Bit depth** | 16-bit signed LE |
| **Channels** | 1 (mono) |
| **Frame** | 20ms = 320 bytes |

### SIM7600E-H burst pattern

The SIM7600E-H sends PCM data in "bursts": 1-2 frames of real audio followed by 8-10 empty (zero) frames. When analyzing silence/speech, empty frames are skipped — only non-zero frames are used.

### Voice call pipeline

```
Incoming call
  → AT+CLIP identifies the number
  → AT+CPCMREG=1 enables PCM
  → PCM read → STT (Vosk) → text
  → LLM (vLLM/Cloud) → reply
  → TTS (XTTS/Piper) → PCM write → modem → caller
  → AT+CPCMREG=0 disables PCM
```

### Diagnostics

The `scripts/test_pcm_audio.py` script tests PCM audio without starting the orchestrator:

```bash
python scripts/test_pcm_audio.py
```

It prints the RMS level of each frame, statistics of empty/non-zero frames, and computes the average audio level.

### Known issues

| Issue | Status | Description |
|----------|--------|----------|
| Silence on incoming calls | In progress (#558) | The PCM burst pattern is handled, but full two-way audio is still being tested |
| Outgoing calls to mobile numbers | Tariff limitation | Dropped by the network; a tariff with unlimited calls is needed |
| `ATH` does not hang up | Workaround | Use `AT+CHUP` instead of `ATH` |

## Hardware

### SIM7600E-H

| Specification | Value |
|----------------|----------|
| **Networks** | 4G LTE, 3G, 2G |
| **Voice** | VoLTE, CS Voice |
| **SMS** | Text, PDU |
| **Interface** | USB, UART |
| **Power** | 5V, 2A |

### Connection

```
SIM7600E-H          Computer
    USB  ─────────── USB port

After connecting, these ports appear (by USB interface):
if00 /dev/ttyUSB0 - Diagnostic
if01 /dev/ttyUSB1 - GPS NMEA
if02 /dev/ttyUSB2 - AT Commands  ← Used
if03 /dev/ttyUSB3 - Modem (PPP)
if04 /dev/ttyUSB4 - Audio PCM    ← Used
```

The ttyUSB number can shift (the AT port may end up on ttyUSB3, for example) — the system finds the ports by interface number on its own.

### Requirements

- USB cable
- SIM card with an active plan
- Antenna (LTE + GPS optional)
- 5V 2A power (via USB or external)

## API Endpoints

| Method | Endpoint | Description |
|-------|----------|----------|
| GET | `/admin/gsm/status` | Module status |
| GET | `/admin/gsm/internet-status` | Internet connection status and the current LLM backend |
| POST | `/admin/gsm/initialize` | Initialize |
| GET | `/admin/gsm/config` | Get config |
| PUT | `/admin/gsm/config` | Update config |
| GET | `/admin/gsm/calls` | List calls |
| GET | `/admin/gsm/calls/active` | Active call |
| GET | `/admin/gsm/calls/{id}` | Call by ID |
| POST | `/admin/gsm/calls/answer` | Answer |
| POST | `/admin/gsm/calls/hangup` | Hang up |
| POST | `/admin/gsm/calls/dial` | Dial |
| GET | `/admin/gsm/sms` | List SMS |
| POST | `/admin/gsm/sms` | Send SMS |
| POST | `/admin/gsm/sms/read-modem` | Read SMS from the SIM |
| POST | `/admin/gsm/sms/clear-modem` | Clear SMS on the SIM |
| GET | `/admin/gsm/conversations` | List conversations |
| GET | `/admin/gsm/conversations/{number}` | Conversation with a number |
| POST | `/admin/gsm/dtmf` | Send DTMF tones during a call |
| POST | `/admin/gsm/at` | AT command |
| GET | `/admin/gsm/ports` | List ports |
| GET | `/admin/gsm/voice-call/status` | Voice assistant status |
| GET/PUT | `/admin/gsm/voice-call/config` | Voice assistant settings (the "Settings" tab) |

## Statuses

### Module

| Status | Description |
|--------|----------|
| `disconnected` | Module not connected |
| `initializing` | Initializing |
| `ready` | Ready |
| `incoming_call` | Incoming call |
| `in_call` | In a call |
| `error` | Error |

### Calls

| Status | Description |
|--------|----------|
| `ringing` | Ringing |
| `active` | In progress |
| `completed` | Completed |
| `missed` | Missed |
| `failed` | Failed |

---

← [[Telegram]] | [[Audit]] →
