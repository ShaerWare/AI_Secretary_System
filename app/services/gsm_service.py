"""
GSM Service for SIM7600E-H modem integration.

Handles AT commands, call management, and SMS via serial port.
Auto-switches to mock mode when hardware is not available.

AT port: /dev/ttyUSB2 (115200 baud)
Audio port: /dev/ttyUSB4 (future PR)

Hardware notes (SIM7600E-H):
- Network mode is AT+CNMP=<network_mode> (gsm_config.network_mode, default 2 = auto).
  14 is WCDMA-only: on an operator without 3G (e.g. Motiv) it leaves the modem
  unregistered (+CPSI: NO SERVICE). 13 = GSM-only.
- ATH does NOT hangup answered incoming calls — use AT+CHUP
- AT+CSCS="UTF-8" not supported — use PDU mode for Cyrillic SMS
- ModemManager must be disabled: systemctl disable ModemManager
"""

import asyncio
import collections
import logging
import re
import time as _time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple


try:
    import serial
    import serial.tools.list_ports

    PYSERIAL_AVAILABLE = True
except ImportError:
    PYSERIAL_AVAILABLE = False


logger = logging.getLogger(__name__)

# Network mode names from AT+CNSMOD?
NETWORK_MODES = {
    0: "No service",
    1: "GSM",
    2: "GPRS",
    3: "EGPRS (EDGE)",
    4: "WCDMA",
    5: "HSDPA",
    6: "HSUPA",
    7: "HSDPA+HSUPA",
    8: "LTE",
    9: "TDS-CDMA",
    10: "TDS-HSDPA",
    11: "TDS-HSUPA",
    12: "TDS-HSDPA+HSUPA",
    15: "LTE-CA",
}


# ============== Data Classes ==============


@dataclass
class CallInfo:
    """Active call tracking."""

    id: str
    direction: str  # incoming / outgoing
    caller_number: str
    state: str  # ringing / active / completed / missed / failed
    started_at: datetime
    answered_at: Optional[datetime] = None


@dataclass
class GSMStatus:
    """GSM module status snapshot."""

    state: str = "disconnected"
    signal_strength: Optional[int] = None  # 0-31, 99=unknown
    signal_percent: Optional[int] = None
    sim_status: Optional[str] = None
    network_name: Optional[str] = None
    network_registered: bool = False
    phone_number: Optional[str] = None
    module_info: Optional[str] = None
    last_error: Optional[str] = None
    mock_mode: bool = False
    network_mode: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "signal_strength": self.signal_strength,
            "signal_percent": self.signal_percent,
            "sim_status": self.sim_status,
            "network_name": self.network_name,
            "network_registered": self.network_registered,
            "phone_number": self.phone_number,
            "module_info": self.module_info,
            "last_error": self.last_error,
            "mock_mode": self.mock_mode,
            "network_mode": self.network_mode,
        }


# ============== PDU Helpers ==============


def _encode_phone_pdu(number: str) -> Tuple[str, int, str]:
    """Encode phone number for PDU format.

    Returns (encoded_number_hex, digit_count, type_byte).
    """
    num = number.lstrip("+")
    num_type = "91" if number.startswith("+") else "81"
    digit_count = len(num)
    if len(num) % 2 == 1:
        num += "F"
    swapped = ""
    for i in range(0, len(num), 2):
        swapped += num[i + 1] + num[i]
    return swapped, digit_count, num_type


def _build_sms_pdu(number: str, message: str) -> Tuple[str, int]:
    """Build SMS-SUBMIT PDU with UCS2 encoding for Cyrillic support.

    Returns (pdu_hex_string, tpdu_length_in_bytes).
    """
    # SCA: 00 = use default SMSC
    pdu = "00"
    # First octet: 11 = SMS-SUBMIT with validity period
    pdu += "11"
    # MR: 00 = message reference
    pdu += "00"

    # Destination Address
    encoded_num, digit_count, num_type = _encode_phone_pdu(number)
    pdu += f"{digit_count:02X}"
    pdu += num_type
    pdu += encoded_num

    # PID: 00
    pdu += "00"
    # DCS: 08 = UCS2 encoding
    pdu += "08"
    # VP: AA = 4 days validity
    pdu += "AA"

    # User Data
    msg_ucs2 = message.encode("utf-16-be").hex().upper()
    udl = len(message) * 2  # UCS2 = 2 bytes per char
    pdu += f"{udl:02X}"
    pdu += msg_ucs2

    # TPDU length = total bytes minus SCA (1 byte = '00')
    tpdu_len = (len(pdu) - 2) // 2
    return pdu, tpdu_len


def _is_ascii_only(text: str) -> bool:
    """Check if text contains only GSM 7-bit compatible characters."""
    try:
        text.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _decode_ucs2_hex(hex_str: str) -> str:
    """Decode UCS2 hex string to text."""
    try:
        return bytes.fromhex(hex_str).decode("utf-16-be")
    except (ValueError, UnicodeDecodeError):
        return hex_str


def _normalize_sms_number(raw: str) -> str:
    """Normalize a sender number read from SMS (text mode + CSCS="UCS2").

    The modem returns the number as UCS2 hex (e.g. 003700370039...); decode it
    and ensure an E.164-style '+' prefix for plain digit numbers.
    """
    s = (raw or "").strip()
    if not s:
        return "unknown"
    # UCS2 hex (CSCS="UCS2"): only Latin/Cyrillic code points, so a short
    # service number like "0500" is not mistaken for hex
    if re.fullmatch(r"(?:0[04][0-9A-Fa-f]{2})+", s):
        decoded = _decode_ucs2_hex(s)
        if decoded != s and decoded.isprintable():
            s = decoded.strip()
    if s.startswith("+") or not s.isdigit():
        return s
    # Alphanumeric senders ("MOTIV", "T-Bank") arrive as concatenated decimal
    # character codes: "7779847386" = 77 79 84 73 86 = "MOTIV". Never turn
    # those into a phone number — an auto-reply would go to a stranger.
    alpha = _decode_decimal_ascii(s)
    if alpha:
        return alpha
    if len(s) == 11 and s.startswith("8"):
        return "+7" + s[1:]  # Russian national format 8XXXXXXXXXX
    if 7 <= len(s) <= 15:
        return "+" + s
    return s


def _decode_decimal_ascii(digits: str) -> Optional[str]:
    """Decode "7779847386" → "MOTIV" (concatenated decimal codes 32..126).

    Returns None unless the whole string splits into printable codes and the
    result has a letter. Real national numbers fail: "89045..." → 89, then 04x.
    """
    n = len(digits)
    # best[i] = decoded text for digits[:i]
    best: List[Optional[str]] = [None] * (n + 1)
    best[0] = ""
    for i in range(n):
        if best[i] is None or digits[i] == "0":
            continue
        for width in (2, 3):
            j = i + width
            if j > n:
                break
            code = int(digits[i:j])
            if 32 <= code <= 126 and best[j] is None:
                best[j] = best[i] + chr(code)
    text = best[n]
    if text and any(c.isalpha() for c in text) and len(text) >= 2:
        return text
    return None


def is_phone_number(number: str) -> bool:
    """True for a dialable phone number (not an alphanumeric sender like "MOTIV")."""
    return bool(re.fullmatch(r"\+?\d{7,15}", (number or "").strip()))


def _probe_at_port(path: str) -> bool:
    """Open a serial port briefly and check whether a modem answers AT."""
    if not PYSERIAL_AVAILABLE:
        return False
    try:
        with serial.Serial(path, 115200, timeout=1.0) as ser:
            ser.reset_input_buffer()
            ser.write(b"AT\r\n")
            deadline = _time.time() + 2.0
            while _time.time() < deadline:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if line == "OK":
                    return True
                if line.startswith("ERROR") or line.startswith("+CME"):
                    return False
    except Exception:
        return False
    return False


def detect_at_port() -> Optional[str]:
    """Find the modem AT port.

    Tries stable by-id symlinks first (SIM7600 AT interface is if02-port0),
    then probes /dev/ttyUSB* and /dev/ttyACM* devices with "AT".
    """
    by_id = Path("/dev/serial/by-id")
    if by_id.is_dir():
        for link in sorted(by_id.glob("usb-*if02-port0")):
            if _probe_at_port(str(link)):
                return str(link)
    candidates = sorted(Path("/dev").glob("ttyUSB[0-9]*")) + sorted(
        Path("/dev").glob("ttyACM[0-9]*")
    )
    for dev in candidates:
        if _probe_at_port(str(dev)):
            return str(dev)
    return None


def detect_audio_port() -> Optional[str]:
    """Find the modem audio port (SIM7600 audio interface is if04-port0).

    USB interfaces of SIM7600: 0 DIAG, 1 NMEA, 2 AT, 3 modem (PPP), 4 audio (PCM).
    Falls back to the ttyUSBn+2 device next to the detected AT port.
    """
    by_id = Path("/dev/serial/by-id")
    if by_id.is_dir():
        for link in sorted(by_id.glob("usb-*if04-port0")):
            if link.exists():
                return str(link)
    at_port = detect_at_port()
    if at_port:
        real = Path(at_port).resolve()
        m = re.search(r"tty(?:USB|ACM)(\d+)$", real.name)
        if m:
            candidate = Path(f"/dev/ttyUSB{int(m.group(1)) + 2}")
            if candidate.exists():
                return str(candidate)
    return None


_URC_PREFIXES = ("RING", "+CRING", "+CLIP:", "+CMTI:", "NO CARRIER", "BUSY", "VOICE CALL:")


def _is_urc(line: str) -> bool:
    """Unsolicited result codes the monitor loop handles."""
    return line.startswith(_URC_PREFIXES)


# ============== Main Service ==============


class GSMService:
    """
    GSM Service for SIM7600E-H modem.

    Features:
    - AT command communication via serial port
    - Call management (dial, answer, hangup)
    - SMS sending (PDU mode for Cyrillic, text mode for ASCII)
    - SMS reading from SIM with UCS2 decode
    - DTMF tone sending during calls
    - Background monitoring for incoming calls and SMS
    - Mock mode when hardware unavailable
    """

    def __init__(
        self,
        port: str = "/dev/ttyUSB2",
        baud_rate: int = 115200,
        mock_mode: bool = False,
        network_mode: int = 2,
    ):
        self.port = port
        # AT+CNMP value: 2 auto (LTE + CSFB to GSM), 13 GSM only, 14 WCDMA only, 38 LTE only
        self.network_mode = network_mode
        self.baud_rate = baud_rate
        self._force_mock = mock_mode

        # Serial connection (sync pyserial, wrapped in executor for async)
        self._serial: Optional["serial.Serial"] = None
        # Every read/write of the port goes through this lock — two threads
        # reading one tty at once make pyserial fail with "device reports
        # readiness to read but returned no data (multiple access on port?)".
        self._serial_lock = asyncio.Lock()
        # Unsolicited lines (RING, +CMTI, ...) seen while an AT command was
        # running; the monitor loop dispatches them. deque.append is thread-safe.
        self._pending_urcs: "collections.deque[str]" = collections.deque()

        # State
        self.state: str = "disconnected"
        self.active_call: Optional[CallInfo] = None
        self.last_error: Optional[str] = None

        # Background monitor
        self._monitor_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

        # Callbacks (set by router/orchestrator)
        self.on_incoming_call: Optional[Callable] = None
        self.on_call_ended: Optional[Callable] = None
        self.on_sms_received: Optional[Callable] = None
        self.on_caller_id: Optional[Callable] = None  # (call_id, number) after +CLIP
        self.on_call_updated: Optional[Callable] = None  # (call_id, call_info) when answered

        # Outgoing-call CLCC polling throttle
        self._last_clcc_check: float = 0.0

        # Serial reconnect cooldown (monotonic timestamp; 0 = allowed now)
        self._reconnect_blocked_until: float = 0.0

        logger.info(f"📞 GSMService created: port={port}, baud={baud_rate}")

    @property
    def mock_mode(self) -> bool:
        """True when running without real hardware."""
        return self._force_mock or not PYSERIAL_AVAILABLE or self._serial is None

    # ================================================================
    # Callback dispatch
    # ================================================================

    async def _fire_callback(
        self,
        cb: Optional[Callable],
        *args,
        name: str = "callback",
    ) -> None:
        """Invoke a callback; await it when it returns a coroutine.

        Sync callbacks (e.g. GSMVoiceCallService) run inline; async ones
        (DB persistence) are awaited so event order matches callback order.
        """
        if cb is None:
            return
        try:
            result = cb(*args)
            if asyncio.iscoroutine(result) or asyncio.isfuture(result):
                await result
        except Exception as e:
            logger.error(f"{name} callback error: {e}")

    # ================================================================
    # Lifecycle
    # ================================================================

    async def initialize(self) -> bool:
        """Initialize GSM modem. Returns True on success."""
        logger.info("📞 Initializing GSM modem...")
        self.state = "initializing"

        if self._force_mock or not PYSERIAL_AVAILABLE:
            reason = "forced" if self._force_mock else "pyserial not installed"
            logger.info(f"📞 GSM mock mode ({reason})")
            self.state = "ready"
            return True

        # Check port exists
        if not Path(self.port).exists():
            logger.warning(f"⚠️ Serial port {self.port} not found — mock mode")
            self.state = "ready"
            return True

        # Open serial port
        try:
            loop = asyncio.get_event_loop()
            self._serial = await loop.run_in_executor(
                None,
                lambda: serial.Serial(
                    port=self.port,
                    baudrate=self.baud_rate,
                    timeout=2,
                    write_timeout=3,
                ),
            )

            await asyncio.sleep(0.5)  # Let port settle

            # Test basic AT command
            ok, _ = await self.execute_at("AT")
            if not ok:
                logger.error("❌ Modem not responding to AT")
                self.state = "error"
                self.last_error = "Modem not responding"
                return False

            # Enable verbose error reporting
            await self.execute_at("AT+CMEE=2")

            # Network mode (see class docstring); 3G-only (14) breaks on operators without 3G
            await self.execute_at(f"AT+CNMP={self.network_mode}")
            await asyncio.sleep(3)  # Wait for network re-registration

            # Enable caller ID display
            await self.execute_at("AT+CLIP=1")

            # Extended ring format (shows VOICE/DATA type)
            await self.execute_at("AT+CRC=1")

            # SMS: PDU mode (for UCS2 Cyrillic support)
            await self.execute_at("AT+CMGF=0")

            # Enable new SMS notification via URC
            await self.execute_at("AT+CNMI=2,1,0,0,0")

            # NOTE: old SMS on the SIM are imported to the DB by the
            # gsm-sms-sync task (modules/telephony/startup.py), never wiped blindly.

            self.state = "ready"
            logger.info("✅ GSM modem initialized (hardware mode)")

            # Start background monitor
            self._start_monitor()
            return True

        except Exception as e:
            logger.error(f"❌ GSM init failed: {e}")
            self.state = "error"
            self.last_error = str(e)
            return False

    async def shutdown(self) -> None:
        """Graceful shutdown."""
        logger.info("📞 Shutting down GSM service...")
        self._stop_event.set()

        if self._monitor_task and not self._monitor_task.done():
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass

        if self._serial and self._serial.is_open:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._serial.close)

        self.state = "disconnected"
        logger.info("✅ GSM service shut down")

    # ================================================================
    # AT Command Layer
    # ================================================================

    async def execute_at(
        self,
        command: str,
        timeout: float = 5.0,
    ) -> Tuple[bool, List[str]]:
        """
        Send AT command and read response.

        Returns (success, response_lines).
        """
        if self.mock_mode:
            return await self._mock_at(command)

        async with self._serial_lock:
            try:
                return await self._execute_at_locked(command, timeout)
            except asyncio.TimeoutError:
                logger.warning(f"AT timeout: {command}")
                return False, [f"TIMEOUT after {timeout}s"]
            except Exception as e:
                # Device-level failure (USB re-enumeration, disconnected modem):
                # reopen the port once and retry the command.
                logger.error(f"AT error: {e}")
                if _time.time() >= self._reconnect_blocked_until:
                    if await self._reconnect_locked():
                        try:
                            return await self._execute_at_locked(command, timeout)
                        except Exception as e2:
                            logger.error(f"AT error after reconnect: {e2}")
                            return False, [f"ERROR: {e2}"]
                    self._reconnect_blocked_until = _time.time() + 15.0
                return False, [f"ERROR: {e}"]

    async def _execute_at_locked(self, command: str, timeout: float) -> Tuple[bool, List[str]]:
        """Raw AT send+receive. Caller must hold _serial_lock. Raises on device errors."""
        loop = asyncio.get_event_loop()
        lines = await asyncio.wait_for(
            loop.run_in_executor(None, self._serial_send, command),
            timeout=timeout,
        )
        success = any("OK" in ln for ln in lines)
        has_error = any(
            ln.startswith("ERROR") or ln.startswith("+CME ERROR") or ln.startswith("+CMS ERROR")
            for ln in lines
        )

        if has_error:
            success = False

        logger.debug(f"AT [{command}] → {lines}")
        return success, lines

    async def _reconnect_locked(self) -> bool:
        """Reopen the serial port after a device-level failure.

        Caller must hold _serial_lock. The modem loses its AT settings on USB
        re-enumeration, so the init sequence is re-applied. Any call interrupted
        by the reset is finalized (missed/failed) either way.
        """
        ok = False
        try:
            if not PYSERIAL_AVAILABLE:
                raise RuntimeError("pyserial not available")
            if self._serial is not None:
                try:
                    self._serial.close()
                except Exception:
                    pass
                # Keep the closed object (not None) so mock_mode stays False
                # when the reopen attempt fails.

            if not Path(self.port).exists():
                raise RuntimeError(f"serial port {self.port} does not exist")

            loop = asyncio.get_event_loop()
            self._serial = await loop.run_in_executor(
                None,
                lambda: serial.Serial(
                    port=self.port,
                    baudrate=self.baud_rate,
                    timeout=2,
                    write_timeout=3,
                ),
            )
            await asyncio.sleep(0.5)

            ok, _ = await self._execute_at_locked("AT", timeout=3.0)
            if not ok:
                raise RuntimeError("modem does not answer AT after reopen")

            # Re-apply the init sequence (settings are lost after a modem reset)
            await self._execute_at_locked("AT+CMEE=2", timeout=3.0)
            await self._execute_at_locked(f"AT+CNMP={self.network_mode}", timeout=3.0)
            await asyncio.sleep(3.0)  # network re-registration
            await self._execute_at_locked("AT+CLIP=1", timeout=3.0)
            await self._execute_at_locked("AT+CRC=1", timeout=3.0)
            await self._execute_at_locked("AT+CMGF=0", timeout=3.0)
            await self._execute_at_locked("AT+CNMI=2,1,0,0,0", timeout=3.0)

            self.last_error = None
            if self.state not in ("in_call", "incoming_call"):
                self.state = "ready"
            ok = True
            logger.info("🔄 GSM modem reconnected (serial reopened, settings re-applied)")

        except Exception as e:
            # Retried every 15 s while the modem is away: log each reason once
            level = logging.DEBUG if str(e) == self.last_error else logging.ERROR
            logger.log(level, f"❌ GSM reconnect failed: {e}")
            self.last_error = str(e)
            ok = False
            # Reopened but not answering yet (still booting): close it, so the
            # monitor retries instead of listening to an uninitialised modem.
            if self._serial is not None:
                try:
                    self._serial.close()
                except Exception:
                    pass

        # A modem reset kills any in-flight call; finalize it so the admin UI
        # and the DB don't keep a phantom "active" call.
        if self.active_call:
            ended = self.active_call
            ended.state = "missed" if ended.direction == "incoming" else "failed"
            ended.ended_at = datetime.utcnow()
            self.active_call = None
            if self.state in ("in_call", "incoming_call"):
                self.state = "ready"
            logger.warning(f"📞 Звонок {ended.id} прерван переподключением модема ({ended.state})")
            await self._fire_callback(self.on_call_ended, ended, name="on_call_ended")

        return ok

    async def _try_reconnect(self) -> bool:
        """Cooldown-guarded reconnect for the monitor loop."""
        if _time.time() < self._reconnect_blocked_until:
            return False
        async with self._serial_lock:
            if _time.time() < self._reconnect_blocked_until:
                return False
            ok = await self._reconnect_locked()
            if not ok:
                self._reconnect_blocked_until = _time.time() + 15.0
            return ok

    def _drain_input(self) -> None:
        """Read whatever the modem already sent into _pending_urcs (blocking, executor).

        Caller must hold _serial_lock.
        """
        assert self._serial is not None
        while self._serial.in_waiting > 0:
            raw = self._serial.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="ignore").strip()
            if line:
                self._pending_urcs.append(line)

    def _serial_send(self, command: str) -> List[str]:
        """Blocking serial send+receive (runs in executor)."""
        assert self._serial is not None
        # Keep pending URCs instead of flushing them away
        self._drain_input()

        # Send command
        self._serial.write((command + "\r\n").encode("utf-8"))

        # Read response lines until OK/ERROR
        lines: List[str] = []
        while True:
            raw = self._serial.readline()
            if not raw:
                break  # Timeout (no more data)

            line = raw.decode("utf-8", errors="ignore").strip()
            if not line:
                continue

            lines.append(line)
            if _is_urc(line):
                self._pending_urcs.append(line)

            if (
                line in ("OK", "ERROR")
                or line.startswith("+CME ERROR")
                or line.startswith("+CMS ERROR")
            ):
                break

        return lines

    # ================================================================
    # Status
    # ================================================================

    async def get_status(self) -> GSMStatus:
        """Query modem for current status."""
        status = GSMStatus(state=self.state, mock_mode=self.mock_mode)

        if self.state not in ("ready", "incoming_call", "in_call"):
            status.last_error = self.last_error
            return status

        # SIM status
        ok, lines = await self.execute_at("AT+CPIN?")
        if ok:
            for ln in lines:
                if "+CPIN:" in ln:
                    status.sim_status = ln.split(":")[1].strip()

        # Signal strength
        ok, lines = await self.execute_at("AT+CSQ")
        if ok:
            for ln in lines:
                if "+CSQ:" in ln:
                    try:
                        rssi = int(ln.split(":")[1].split(",")[0].strip())
                        if rssi != 99:
                            status.signal_strength = rssi
                            status.signal_percent = min(int((rssi / 31) * 100), 100)
                    except (ValueError, IndexError):
                        pass

        # Network registration
        ok, lines = await self.execute_at("AT+CREG?")
        if ok:
            for ln in lines:
                if "+CREG:" in ln:
                    try:
                        parts = ln.split(",")
                        if len(parts) >= 2:
                            stat = int(parts[1].strip())
                            status.network_registered = stat in (1, 5)
                    except (ValueError, IndexError):
                        pass

        # Operator name
        ok, lines = await self.execute_at("AT+COPS?")
        if ok:
            for ln in lines:
                if "+COPS:" in ln:
                    match = re.search(r'"([^"]+)"', ln)
                    if match:
                        status.network_name = match.group(1)

        # Own phone number
        ok, lines = await self.execute_at("AT+CNUM")
        if ok:
            for ln in lines:
                if "+CNUM:" in ln:
                    match = re.search(r'"(\+?[0-9]+)"', ln)
                    if match:
                        status.phone_number = match.group(1)

        # Module info
        ok, lines = await self.execute_at("ATI")
        if ok:
            info_lines = [ln for ln in lines if ln not in ("OK", "") and not ln.startswith("AT")]
            if info_lines:
                status.module_info = " / ".join(info_lines)

        # Network mode (2G/3G/LTE)
        ok, lines = await self.execute_at("AT+CNSMOD?")
        if ok:
            for ln in lines:
                if "+CNSMOD:" in ln:
                    try:
                        mode_num = int(ln.split(",")[1].strip())
                        status.network_mode = NETWORK_MODES.get(mode_num, f"Unknown({mode_num})")
                    except (ValueError, IndexError):
                        pass

        status.last_error = self.last_error
        return status

    async def get_network_mode(self) -> Optional[str]:
        """Get current network mode string."""
        ok, lines = await self.execute_at("AT+CNSMOD?")
        if ok:
            for ln in lines:
                if "+CNSMOD:" in ln:
                    try:
                        mode_num = int(ln.split(",")[1].strip())
                        return NETWORK_MODES.get(mode_num, f"Unknown({mode_num})")
                    except (ValueError, IndexError):
                        pass
        return None

    # ================================================================
    # Call Management
    # ================================================================

    async def dial(self, number: str) -> Tuple[bool, str]:
        """
        Dial a number. Returns (success, call_id_or_error).
        """
        if self.active_call:
            return False, "Уже есть активный звонок"

        # The modem rejects spaces/dashes/brackets in ATD ("+7 904 ..." → ERROR)
        number = re.sub(r"[^\d+*#]", "", number or "")
        if not number:
            return False, "Пустой номер"

        logger.info(f"📞 Набираем {number}...")
        ok, lines = await self.execute_at(f"ATD{number};", timeout=30.0)

        if ok:
            call_id = f"call_{uuid.uuid4().hex[:12]}"
            self.active_call = CallInfo(
                id=call_id,
                direction="outgoing",
                caller_number=number,
                state="ringing",
                started_at=datetime.utcnow(),
            )
            self.state = "in_call"
            logger.info(f"✅ Звонок инициирован: {call_id}")
            return True, call_id
        else:
            error = " ".join(lines) if lines else "Не удалось позвонить"
            logger.warning(f"❌ Не удалось позвонить на {number}: {error}")
            return False, error

    async def answer(self) -> bool:
        """Answer incoming call."""
        if not self.active_call or self.active_call.state != "ringing":
            return False

        logger.info(f"📞 Отвечаем на звонок от {self.active_call.caller_number}...")
        ok, _ = await self.execute_at("ATA")

        if ok:
            self.active_call.state = "active"
            self.active_call.answered_at = datetime.utcnow()
            self.state = "in_call"
            logger.info("✅ Звонок принят")
            await self._fire_callback(
                self.on_call_updated,
                self.active_call.id,
                self.active_call,
                name="on_call_updated",
            )
            return True

        return False

    async def hangup(self) -> bool:
        """Hang up current call. Uses AT+CHUP (ATH doesn't work for answered incoming calls)."""
        logger.info("📞 Завершаем звонок...")
        ok, _ = await self.execute_at("AT+CHUP")

        if ok and self.active_call:
            ended_call = self.active_call
            self.active_call = None
            self.state = "ready"
            logger.info("✅ Звонок завершён")

            await self._fire_callback(self.on_call_ended, ended_call, name="on_call_ended")
            return True

        return ok

    def get_active_call(self) -> Optional[Dict]:
        """Get active call info as dict."""
        if not self.active_call:
            return None

        now = datetime.utcnow()
        duration = int((now - self.active_call.started_at).total_seconds())
        return {
            "id": self.active_call.id,
            "direction": self.active_call.direction,
            "caller_number": self.active_call.caller_number,
            "state": self.active_call.state,
            "started_at": self.active_call.started_at.isoformat(),
            "duration_seconds": duration,
            "transcript": [],
        }

    # ================================================================
    # DTMF
    # ================================================================

    async def send_dtmf(self, digits: str) -> bool:
        """Send DTMF tones during active call."""
        if not self.active_call or self.active_call.state != "active":
            return False

        for digit in digits:
            if digit in "0123456789*#ABCD":
                ok, _ = await self.execute_at(f'AT+VTS="{digit}"', timeout=3.0)
                if not ok:
                    return False
                await asyncio.sleep(0.3)
        return True

    # ================================================================
    # SMS
    # ================================================================

    async def send_sms(self, number: str, text: str) -> Tuple[bool, Optional[str]]:
        """Send SMS. Uses PDU mode for Cyrillic, text mode for ASCII-only.

        Returns (success, error_message).
        """
        logger.info(f"📱 Отправляем SMS на {number}...")

        if self.mock_mode:
            await asyncio.sleep(0.3)
            logger.info("✅ SMS отправлено (mock)")
            return True, None

        number = re.sub(r"[^\d+]", "", number or "")
        if not number:
            return False, "Пустой номер"

        # Use PDU mode for all messages (reliable for both Latin and Cyrillic)
        return await self._send_sms_pdu(number, text)

    async def _send_sms_pdu(self, number: str, text: str) -> Tuple[bool, Optional[str]]:
        """Send SMS via PDU mode with UCS2 encoding."""
        # Ensure PDU mode
        await self.execute_at("AT+CMGF=0")

        pdu, tpdu_len = _build_sms_pdu(number, text)

        async with self._serial_lock:
            for attempt in (1, 2):
                try:
                    loop = asyncio.get_event_loop()
                    result = await asyncio.wait_for(
                        loop.run_in_executor(None, self._serial_send_sms_pdu, pdu, tpdu_len),
                        timeout=30.0,
                    )
                    if result:
                        logger.info("✅ SMS отправлено (PDU)")
                        return True, None
                    return False, "SMS отправка не удалась"
                except asyncio.TimeoutError:
                    return False, "Таймаут отправки SMS"
                except Exception as e:
                    # Device-level failure: reopen the port and retry once
                    logger.error(f"SMS PDU device error: {e}")
                    if attempt == 1 and _time.time() >= self._reconnect_blocked_until:
                        if await self._reconnect_locked():
                            continue
                        self._reconnect_blocked_until = _time.time() + 15.0
                    return False, str(e)

    def _serial_send_sms_pdu(self, pdu: str, tpdu_len: int) -> bool:
        """Blocking PDU SMS send (runs in executor)."""
        assert self._serial is not None
        self._drain_input()

        # Send CMGS with TPDU length
        self._serial.write(f"AT+CMGS={tpdu_len}\r\n".encode("utf-8"))

        # Wait for ">" prompt
        deadline = _time.time() + 5
        while _time.time() < deadline:
            raw = self._serial.readline()
            if b">" in raw:
                break
        else:
            return False

        # Send PDU + Ctrl+Z
        self._serial.write(pdu.encode("ascii") + b"\x1a")

        # Wait for +CMGS: or ERROR
        deadline = _time.time() + 30
        while _time.time() < deadline:
            raw = self._serial.readline()
            line = raw.decode("utf-8", errors="ignore").strip()
            if "+CMGS:" in line:
                return True
            if "ERROR" in line:
                logger.warning(f"SMS PDU error: {line}")
                return False

        return False

    async def read_sms(self, index: int) -> Optional[Dict]:
        """Read a single SMS from SIM by index. Decodes UCS2 if needed."""
        # Text mode for reading; CSCS=UCS2 makes the modem return the number
        # and body as UCS2 hex deterministically (CSCS is a volatile setting).
        await self.execute_at('AT+CSCS="UCS2"')
        await self.execute_at("AT+CMGF=1")
        ok, lines = await self.execute_at(f"AT+CMGR={index}", timeout=5.0)
        # Switch back to PDU mode
        await self.execute_at("AT+CMGF=0")

        if not ok or not lines:
            return None

        header = None
        data_lines = []
        for ln in lines:
            if "+CMGR:" in ln:
                header = ln
            elif ln not in ("OK", "") and header is not None:
                data_lines.append(ln)

        if not header:
            return None

        # Extract number from header: +CMGR: "<stat>","<number>"[,<alpha>][,<scts>]
        number_match = re.search(r'"([^"]*)",\s*"([^"]*)"', header)
        number = "unknown"
        status_str = "unknown"
        if number_match:
            status_str = number_match.group(1)
            number = _normalize_sms_number(number_match.group(2))

        # Try to decode UCS2 hex content
        text = ""
        for dl in data_lines:
            if all(c in "0123456789ABCDEFabcdef" for c in dl) and len(dl) > 10:
                text += _decode_ucs2_hex(dl)
            else:
                text += dl

        return {
            "index": index,
            "number": number,
            "status": status_str,
            "text": text,
            "raw_header": header,
        }

    async def read_all_sms(self) -> List[Dict]:
        """Read all SMS from SIM (per-message status, decoded numbers)."""
        # CSCS=UCS2 makes the modem return numbers/bodies as UCS2 hex.
        await self.execute_at('AT+CSCS="UCS2"')
        await self.execute_at("AT+CMGF=1")
        ok, lines = await self.execute_at('AT+CMGL="ALL"', timeout=10.0)
        await self.execute_at("AT+CMGF=0")

        if not ok:
            return []

        messages: List[Dict] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith("+CMGL:"):
                # Parse index
                idx_match = re.match(r"\+CMGL:\s*(\d+)", line)
                index = int(idx_match.group(1)) if idx_match else -1

                # Parse quoted fields: <stat>, <number>, [<alpha>], [<scts>]
                quoted = re.findall(r'"([^"]*)"', line)
                status_str = quoted[0] if quoted else "unknown"
                number = _normalize_sms_number(quoted[1]) if len(quoted) > 1 else "unknown"

                # Next line is text (possibly UCS2 hex)
                text = ""
                if i + 1 < len(lines) and lines[i + 1] not in ("OK", ""):
                    raw_text = lines[i + 1]
                    if all(c in "0123456789ABCDEFabcdef" for c in raw_text) and len(raw_text) > 10:
                        text = _decode_ucs2_hex(raw_text)
                    else:
                        text = raw_text
                    i += 2
                else:
                    i += 1

                messages.append(
                    {
                        "index": index,
                        "number": number,
                        "status": status_str,
                        "text": text,
                        "raw_header": line,
                    }
                )
            else:
                i += 1

        return messages

    async def delete_sms(self, index: int) -> bool:
        """Delete SMS from SIM by index."""
        ok, _ = await self.execute_at(f"AT+CMGD={index}")
        return ok

    async def delete_all_sms(self) -> bool:
        """Delete all SMS from SIM."""
        ok, _ = await self.execute_at("AT+CMGD=1,4", timeout=10.0)
        return ok

    async def list_sms_from_modem(self, status: str = "ALL") -> List[Dict]:
        """List SMS stored on modem. Returns parsed list."""
        return await self.read_all_sms()

    # ================================================================
    # Background Monitor
    # ================================================================

    def _start_monitor(self) -> None:
        """Start background serial monitor."""
        if not self._monitor_task or self._monitor_task.done():
            self._stop_event.clear()
            self._monitor_task = asyncio.create_task(self._monitor_loop())
            logger.info("📡 GSM background monitor started")

    async def _monitor_loop(self) -> None:
        """Read serial port for unsolicited messages (RING, SMS, etc.)."""
        while not self._stop_event.is_set():
            try:
                lines: List[str] = []
                # A failed reconnect leaves the port closed, and a closed port
                # raises nothing here: retry until the modem is back (the
                # cooldown in _try_reconnect limits it to once per 15 s).
                if self._serial and not self._serial.is_open and not self._serial_lock.locked():
                    await self._try_reconnect()
                if self._serial and self._serial.is_open and not self._serial_lock.locked():
                    async with self._serial_lock:
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, self._drain_input)
                while self._pending_urcs:
                    lines.append(self._pending_urcs.popleft())

                # Dispatch outside the lock: handlers send AT commands themselves
                for line in lines:
                    if "RING" in line or "CRING" in line:
                        await self._handle_ring()
                    elif "+CLIP:" in line:
                        await self._handle_clip(line)
                    elif "NO CARRIER" in line:
                        await self._handle_no_carrier()
                    elif "+CMTI:" in line:
                        await self._handle_new_sms(line)
                    elif "VOICE CALL: BEGIN" in line:
                        logger.info("📞 Voice call audio channel active")
                    elif "VOICE CALL: END" in line:
                        logger.info(f"📞 {line}")
                    elif "BUSY" in line:
                        logger.info("📞 Remote busy")
                        await self._handle_no_carrier()

                # Track outgoing calls: the modem sends no URC when the remote
                # side answers, so poll AT+CLCC while the call is dialing.
                if (
                    self.active_call
                    and self.active_call.direction == "outgoing"
                    and self.active_call.state == "ringing"
                    and _time.time() - self._last_clcc_check >= 2.0
                ):
                    await self._check_outgoing_answered()

                await asyncio.sleep(0.2)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                # Device-level failure — try to reopen the serial port
                await self._try_reconnect()
                await asyncio.sleep(1)

    async def _handle_ring(self) -> None:
        """Handle incoming RING."""
        if self.active_call and self.active_call.state == "ringing":
            return  # Already tracking this call

        call_id = f"call_{uuid.uuid4().hex[:12]}"
        self.active_call = CallInfo(
            id=call_id,
            direction="incoming",
            caller_number="Unknown",
            state="ringing",
            started_at=datetime.utcnow(),
        )
        self.state = "incoming_call"
        logger.info(f"📞 Входящий звонок: {call_id}")

        await self._fire_callback(self.on_incoming_call, self.active_call, name="on_incoming_call")

    async def _handle_clip(self, line: str) -> None:
        """Handle +CLIP (caller ID) — update active call number."""
        if self.active_call and self.active_call.caller_number == "Unknown":
            match = re.search(r'"(\+?[0-9]+)"', line)
            if match:
                self.active_call.caller_number = match.group(1)
                logger.info(f"📞 Caller ID: {self.active_call.caller_number}")
                await self._fire_callback(
                    self.on_caller_id,
                    self.active_call.id,
                    self.active_call.caller_number,
                    name="on_caller_id",
                )

    async def _check_outgoing_answered(self) -> None:
        """Poll AT+CLCC to detect the remote side answering an outgoing call."""
        self._last_clcc_check = _time.time()
        if not self.active_call:
            return
        ok, lines = await self.execute_at("AT+CLCC", timeout=3.0)
        if not ok:
            return
        for ln in lines:
            if not ln.startswith("+CLCC:"):
                continue
            # +CLCC: <idx>,<dir>,<stat>,... — dir: 0=outgoing, 1=incoming;
            # stat: 0=active, 3=alerting(outgoing), 4=incoming
            parts = [p.strip() for p in ln.split(":", 1)[1].split(",")]
            if len(parts) < 3:
                continue
            try:
                call_dir = int(parts[1])
                call_state = int(parts[2])
            except ValueError:
                continue
            if call_dir == 0 and call_state == 0 and self.active_call.state == "ringing":
                self.active_call.state = "active"
                self.active_call.answered_at = datetime.utcnow()
                logger.info(f"📞 Исходящий звонок принят: {self.active_call.id}")
                await self._fire_callback(
                    self.on_call_updated,
                    self.active_call.id,
                    self.active_call,
                    name="on_call_updated",
                )

    async def _handle_no_carrier(self) -> None:
        """Handle NO CARRIER — call ended by remote side."""
        if self.active_call:
            ended_call = self.active_call
            was_ringing = ended_call.state == "ringing"
            self.active_call = None
            self.state = "ready"

            # Never record a bare "ringing" as completed — an unanswered
            # call was missed (incoming) or failed (outgoing).
            if was_ringing:
                state = "missed" if ended_call.direction == "incoming" else "failed"
            else:
                state = "completed"
            logger.info(f"📞 Звонок завершён (NO CARRIER): {state}")

            ended_call.state = state
            await self._fire_callback(self.on_call_ended, ended_call, name="on_call_ended")

    async def _handle_new_sms(self, line: str) -> None:
        """Handle +CMTI — new SMS received. Read it and fire callback."""
        logger.info(f"📱 Новое SMS: {line}")

        # Parse index: +CMTI: "SM",0
        match = re.search(r'"[^"]*",\s*(\d+)', line)
        if match:
            index = int(match.group(1))
            sms = await self.read_sms(index)
            if sms:
                logger.info(f"📱 SMS от {sms['number']}: {sms['text'][:50]}")
                # Delete from SIM to prevent overflow
                await self.delete_sms(index)

            await self._fire_callback(
                self.on_sms_received, sms or {"raw": line}, name="on_sms_received"
            )

    def _handle_incoming_sms(self, line: str) -> None:
        """Handle +CMT — new SMS received (legacy, kept for compatibility)."""
        logger.info(f"📱 Новое SMS: {line}")
        if self.on_sms_received:
            try:
                self.on_sms_received(line)
            except Exception as e:
                logger.error(f"on_sms_received callback error: {e}")

    # ================================================================
    # Mock AT Responses
    # ================================================================

    async def _mock_at(self, command: str) -> Tuple[bool, List[str]]:
        """Simulated AT responses for development without hardware."""
        await asyncio.sleep(0.05)
        cmd = command.upper().split("=")[0].split("?")[0]

        if cmd == "AT":
            return True, ["OK"]
        elif cmd == "AT+CPIN":
            return True, ["+CPIN: READY", "OK"]
        elif cmd == "AT+CSQ":
            return True, ["+CSQ: 22,0", "OK"]
        elif cmd == "AT+CREG":
            return True, ["+CREG: 0,1", "OK"]
        elif cmd == "AT+COPS":
            return True, ['+COPS: 0,0,"MegaFon"', "OK"]
        elif cmd == "AT+CNUM":
            return True, ['+CNUM: "","+79992862779",145', "OK"]
        elif cmd == "ATI":
            return True, ["SIMCOM_SIM7600E-H", "Revision:SIM7600M22_V2.0.1", "OK"]
        elif cmd == "AT+CNSMOD":
            return True, ["+CNSMOD: 0,7", "OK"]
        elif cmd in (
            "AT+CMGF",
            "AT+CSCS",
            "AT+CLIP",
            "AT+CNMP",
            "AT+CMEE",
            "AT+CRC",
            "AT+CNMI",
            "AT+CMGD",
            "AT+CPCMREG",
            "AT+CSDVC",
            "AT+CLVL",
            "AT+CHUP",
        ) or cmd.startswith("ATD"):
            return True, ["OK"]
        elif cmd == "ATA":
            if self.active_call:
                return True, ["OK"]
            return False, ["NO CARRIER"]
        elif cmd == "AT+CLCC":
            if self.active_call:
                d = "1" if self.active_call.direction == "incoming" else "0"
                s = "0" if self.active_call.state == "active" else "4"
                return True, [
                    f'+CLCC: 1,{d},{s},0,0,"{self.active_call.caller_number}",129',
                    "OK",
                ]
            return True, ["OK"]
        elif cmd == "AT+CMGL" or cmd.startswith("AT+CMGS") or cmd == "AT+VTS":
            return True, ["OK"]
        else:
            return True, ["OK"]
