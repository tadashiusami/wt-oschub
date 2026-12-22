"""
wt_oschub.py
WebTransport (HTTP/3) OSC Relay Server — with SuperSonic listener support
License: GNU GPL v3
"""

import asyncio
import hmac
import json
import logging
import argparse
import os
import random
import string
import struct
import time
from collections import defaultdict
from urllib.parse import urlparse, parse_qs
from aioquic.asyncio import serve
from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import (
    DatagramReceived,
    H3Event,
    HeadersReceived,
    WebTransportStreamDataReceived
)

logger = logging.getLogger("oschub")

MAX_NAME_LENGTH = 64        # max display name length in characters
MAX_SESSION_ID_LENGTH = 64  # max session ID length in characters
NODE_ID_RANGE = 10000       # node ID range per performer (1st: 10000–19999, etc.)
DEFAULT_PERFORMER_KEYS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "performer_keys.json")


# ─────────────────────── Performer keys ─────────────────────────────
#
# A JSON object mapping session IDs to performer keys:
#     {"fa9d6d92184800d9": "some-long-random-key", ...}
# Performers joining a listed session must send the matching key (?key=).
# Listeners never need a key. Sessions not listed stay open as before.
# The file is re-read whenever it changes, so no restart is needed.

class PerformerKeys:
    def __init__(self, path: str | None):
        self.path = path
        self._mtime: float | None = None
        self._keys: dict[str, str] = {}

    def _reload(self):
        if not self.path:
            return
        try:
            mtime = os.stat(self.path).st_mtime
        except FileNotFoundError:
            if self._keys:
                logger.warning(f"[KEYS] {self.path} removed — all sessions are open")
            self._keys, self._mtime = {}, None
            return
        if mtime == self._mtime:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) and v for k, v in data.items()):
                raise ValueError('expected {"session_id": "key", ...} with non-empty keys')
        except (OSError, ValueError) as e:
            # Keep the previous keys: a broken edit must not open protected sessions
            logger.error(f"[KEYS] Could not load {self.path}: {e} — keeping previous keys")
            return
        self._keys, self._mtime = data, mtime
        logger.info(f"[KEYS] Loaded {len(data)} protected session(s) from {self.path}")

    def check(self, session_id: str, key: str) -> bool:
        """True if a performer may join session_id with this key."""
        self._reload()
        expected = self._keys.get(session_id)
        if expected is None:
            return True  # unprotected session
        return hmac.compare_digest(key.encode("utf-8"), expected.encode("utf-8"))

# ─────────────────────── OSC helper functions ───────────────────────

def encode_varint(value: int) -> bytes:
    """Encodes an integer as a QUIC/HTTP3 variable-length integer."""
    if value <= 63: return bytes([value])
    elif value <= 16383: return ((value | 0x4000).to_bytes(2, 'big'))
    elif value <= 1073741823: return ((value | 0x80000000).to_bytes(4, 'big'))
    else: return ((value | 0xC000000000000000).to_bytes(8, 'big'))

def generate_client_id() -> str:
    """Generates a short random alphanumeric client ID (e.g. 'a3f2')."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=4))

def encode_osc_string(s: str) -> bytes:
    """Encodes a string in OSC format (null-terminated, padded to 4 bytes)."""
    b = s.encode('utf-8') + b'\x00'
    pad = (4 - len(b) % 4) % 4
    return b + b'\x00' * pad

def build_osc_message(address: str, *args) -> bytes:
    """Builds a minimal OSC message with string arguments."""
    msg = encode_osc_string(address)
    type_tag = ',' + 's' * len(args)
    msg += encode_osc_string(type_tag)
    for arg in args:
        msg += encode_osc_string(str(arg))
    return msg

def rewrite_ping_to_reply(data: bytes) -> bytes:
    """/ping address rewritten to /ping/reply. Arguments are preserved as-is."""
    try:
        end = data.index(b'\x00')
        if data[:end].decode('utf-8') != '/ping':
            return data
        # '/ping' = 5 chars + null = 6 bytes → padded to 8 bytes
        new_addr = b'/ping/reply\x00'  # 12 bytes, already 4-byte aligned
        return new_addr + data[8:]
    except Exception:
        return data

def parse_osc_address(data: bytes) -> str:
    """Extracts the OSC address from a raw OSC message.

    Returns '' for bundles or malformed data.
    """
    if not data or data[0:1] != b'/':
        return ''
    try:
        end = data.index(b'\x00')
        return data[:end].decode('utf-8')
    except Exception:
        return ''

def rewrite_osc_address(data: bytes, sender_name: str, original_address: str) -> bytes:
    """Rewrites the OSC address to /remote/<sender_name>/<original_address>.

    The original address portion (padded to 4-byte boundary) is replaced with
    the new address. All arguments following the address are preserved as-is.
    OSC bundles are handled by rewrite_bundle.
    """
    try:
        orig_len = len(original_address.encode('utf-8')) + 1  # +1 for null terminator
        orig_padded = orig_len + (4 - orig_len % 4) % 4

        new_address = f'/remote/{sender_name}/{original_address.lstrip("/")}'
        new_address_bytes = encode_osc_string(new_address)

        return new_address_bytes + data[orig_padded:]
    except Exception:
        return data

def rewrite_bundle(data: bytes, sender_name: str, _depth: int = 0) -> bytes:
    """Recursively rewrite OSC addresses within an OSC bundle.

    Preserves the bundle header (including timetag) and rewrites each
    contained OSC message address. Nested bundles are handled recursively.
    Returns the original data unchanged on any parse error.
    """
    if _depth > 8 or len(data) < 16:
        return data
    # '#bundle\0' (8 bytes) + timetag (8 bytes)
    header = data[:16]
    pos = 16
    result = header
    while pos + 4 <= len(data):
        size = struct.unpack('>I', data[pos:pos + 4])[0]
        pos += 4
        if size == 0 or pos + size > len(data):
            break
        elem = data[pos:pos + size]
        pos += size
        if elem[:7] == b'#bundle':
            rewritten_elem = rewrite_bundle(elem, sender_name, _depth + 1)
        else:
            orig_addr = parse_osc_address(elem)
            rewritten_elem = rewrite_osc_address(elem, sender_name, orig_addr)
        result += struct.pack('>I', len(rewritten_elem)) + rewritten_elem
    return result

def strip_listen_prefix(data: bytes) -> bytes:
    """Rewrites /listen/XXX → /XXX in the OSC address field.

    OSC strings are null-terminated and padded to a 4-byte boundary,
    so the address field length may change. Everything after the address
    (type tags, arguments) is preserved verbatim.
    """
    try:
        end = data.index(b'\x00')
        addr = data[:end].decode('utf-8', errors='replace')
        if not addr.startswith('/listen/'):
            return data
        # '/listen/s_new' → '/s_new'  ('/listen' is 7 chars)
        new_addr = addr[7:]
        if not new_addr.startswith('/'):
            new_addr = '/' + new_addr
        new_bytes = new_addr.encode('utf-8') + b'\x00'
        old_field_len = ((end + 1) + 3) // 4 * 4
        new_field_len = (len(new_bytes) + 3) // 4 * 4
        new_padded = new_bytes.ljust(new_field_len, b'\x00')
        return new_padded + data[old_field_len:]
    except Exception:
        return data

def frame_message(data: bytes) -> bytes:
    """Prepend a 4-byte big-endian length prefix for stream framing.

    All messages sent to listeners use this format so the listener page
    can reliably split the byte stream into individual OSC messages.
    """
    return struct.pack('>I', len(data)) + data


# ─────────────────────── Session state ──────────────────────────────

class SessionState:
    """Server-side state kept per session for SuperSonic listener support."""

    def __init__(self):
        # /d_recv messages stored by content hash (deduplicated)
        self.synthdefs: dict[bytes, bytes] = {}
        # /g_new, /g_freeAll etc. — ordered, deduplicated
        self.init_msgs: list[bytes] = []
        # Number of performers ever connected (used for node ID range assignment)
        self.performer_count: int = 0

_session_state: dict[str, SessionState] = defaultdict(SessionState)


# ─────────────────────── Protocol ───────────────────────────────────

class OSCHubProtocol(QuicConnectionProtocol):
    # {session_id: {client_id: protocol}}  — performers only
    sessions = defaultdict(dict)

    # {session_id: set of listener protocol instances}
    _listeners: dict[str, set] = defaultdict(set)

    # Configurable limits (set from main() after arg parsing)
    max_msg_size: int = 65536  # bytes
    rate_limit: int = 200      # messages per second per client
    no_rewrite: bool = False   # set by --no-rewrite flag
    performer_keys = PerformerKeys(None)  # set by --performer-keys

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._http = H3Connection(self._quic, enable_webtransport=True)
        self.session_id = None
        self.client_id = None
        self.display_name = None
        self.role: str = "performer"       # "performer" | "listener"
        self.joined: bool = False          # True only after the Hub accepted the join
        self.node_id_base: int | None = None
        self.webtransport_stream_id = None
        self._rate_count = 0
        self._rate_window = 0.0
        self._stream_buffers: dict = {}    # {stream_id: bytes}

    # ── Event dispatch ───────────────────────────────────────────────

    def quic_event_received(self, event: H3Event):
        if self._http is None:
            return

        for http_event in self._http.handle_event(event):
            if isinstance(http_event, HeadersReceived):
                self._on_connect(http_event)

            elif isinstance(http_event, DatagramReceived):
                if not self.joined or self.role == "listener":
                    return  # not accepted (e.g. 403), or listener: receive-only
                if not self._check_limits(http_event.data):
                    continue
                address = parse_osc_address(http_event.data)
                logger.debug(f"Datagram received: {address} ({len(http_event.data)} bytes)")
                if address == '/who' or self._bundle_contains_who(http_event.data):
                    self._handle_who()
                elif address == '/ping':
                    self._handle_ping(http_event.data)
                elif address.startswith('/listen/'):
                    self._route_to_listeners(http_event.data, address)
                else:
                    self.broadcast_data(http_event.data, is_datagram=True)

            elif isinstance(http_event, WebTransportStreamDataReceived):
                if not self.joined or self.role == "listener":
                    return  # not accepted (e.g. 403), or listener: receive-only
                sid = http_event.stream_id
                buf = self._stream_buffers.get(sid, b'') + http_event.data
                if len(buf) > OSCHubProtocol.max_msg_size:
                    logger.warning(
                        f"[LIMIT] Stream buffer overflow ({len(buf)} bytes) "
                        f"from '{self.display_name}' — dropped"
                    )
                    self._stream_buffers.pop(sid, None)
                    continue
                if not http_event.stream_ended:
                    self._stream_buffers[sid] = buf
                    continue
                self._stream_buffers.pop(sid, None)
                if not self._check_limits(buf):
                    continue
                address = parse_osc_address(buf)
                logger.info(f"Stream received: {address} ({len(buf)} bytes)")
                if address == '/who' or self._bundle_contains_who(buf):
                    self._handle_who()
                elif address == '/ping':
                    self._handle_ping(buf)
                elif address.startswith('/listen/'):
                    self._route_to_listeners(buf, address)
                else:
                    self.broadcast_data(buf, is_datagram=False)

    # ── Connection setup ─────────────────────────────────────────────

    def _on_connect(self, http_event: HeadersReceived):
        headers = dict(http_event.headers)
        path = headers.get(b":path", b"/").decode()
        params = parse_qs(urlparse(path).query)

        session_id = params.get('id', [''])[0].strip()
        if not session_id:
            return

        if len(session_id) > MAX_SESSION_ID_LENGTH:
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"400")]
            )
            self.transmit()
            logger.warning(
                f"[!] Rejected session ID: too long ({len(session_id)} chars, "
                f"max {MAX_SESSION_ID_LENGTH})"
            )
            return

        role_param = params.get('role', ['performer'])[0].strip()
        self.role = role_param if role_param in ("performer", "listener") else "performer"

        self.session_id = session_id
        self.webtransport_stream_id = http_event.stream_id

        if self.role == "listener":
            self._on_connect_listener(http_event, params)
        else:
            self._on_connect_performer(http_event, params)

    def _on_connect_performer(self, http_event, params):
        # Protected sessions require the performer key (listeners never do)
        key = params.get('key', [''])[0]
        if not self.performer_keys.check(self.session_id, key):
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"403")]
            )
            self.transmit()
            logger.warning(
                f"[!] Rejected performer in session '{self.session_id}': "
                + ("missing performer key" if not key else "wrong performer key")
            )
            self.session_id = None  # not joined: keep it out of /who and leave handling
            return

        # Generate a unique client ID within the session
        existing_ids = set(self.sessions[self.session_id].keys())
        for _ in range(10):
            self.client_id = generate_client_id()
            if self.client_id not in existing_ids:
                break
        else:
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"503")]
            )
            self.transmit()
            logger.warning(
                f"[!] Could not assign unique client ID in session "
                f"'{self.session_id}' — rejected"
            )
            return

        raw_name = params.get('name', [''])[0].strip()
        display_name = raw_name if raw_name else self.client_id

        if len(display_name) > MAX_NAME_LENGTH:
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"400")]
            )
            self.transmit()
            logger.warning(
                f"[!] Rejected name: too long ({len(display_name)} chars, "
                f"max {MAX_NAME_LENGTH})"
            )
            return

        if '/' in display_name:
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"400")]
            )
            self.transmit()
            logger.warning(
                f"[!] Rejected name '{display_name}': '/' not allowed in names"
            )
            return

        existing_names = {p.display_name for p in self.sessions[self.session_id].values()}
        if display_name in existing_names:
            self._http.send_headers(
                stream_id=http_event.stream_id,
                headers=[(b":status", b"409")]
            )
            self.transmit()
            logger.warning(
                f"[!] Rejected duplicate name '{display_name}' in session "
                f"'{self.session_id}'"
            )
            return

        self.display_name = display_name
        self.sessions[self.session_id][self.client_id] = self
        self.joined = True

        # Assign node ID range
        state = _session_state[self.session_id]
        state.performer_count += 1
        self.node_id_base = NODE_ID_RANGE * state.performer_count

        self._http.send_headers(
            stream_id=http_event.stream_id,
            headers=[
                (b":status", b"200"),
                (b"sec-webtransport-http3-draft", b"draft02")
            ]
        )

        welcome_msg = build_osc_message(
            '/welcome', self.client_id, self.display_name,
            str(self.node_id_base), str(self.node_id_base + NODE_ID_RANGE - 1)
        )
        self._send_to_self_stream(welcome_msg)

        join_msg = build_osc_message('/hub/join', self.display_name)
        self._broadcast_raw(join_msg)

        logger.info(
            f"[JOIN] performer session={self.session_id} "
            f"id={self.client_id} name={self.display_name} "
            f"node_range={self.node_id_base}–{self.node_id_base + NODE_ID_RANGE - 1}"
        )

    def _on_connect_listener(self, http_event, params):
        self._listeners[self.session_id].add(self)
        self.joined = True

        self._http.send_headers(
            stream_id=http_event.stream_id,
            headers=[
                (b":status", b"200"),
                (b"sec-webtransport-http3-draft", b"draft02")
            ]
        )
        self.transmit()

        logger.info(
            f"[JOIN] listener  session={self.session_id} "
            f"(active: {len(self._listeners[self.session_id])})"
        )

        # Replay stored SynthDefs and init messages to late-joining listener
        asyncio.get_event_loop().call_soon(self._replay_init)

    # ── Late-join replay ─────────────────────────────────────────────

    def _replay_init(self):
        state = _session_state.get(self.session_id)
        if not state:
            return
        replay = list(state.synthdefs.values()) + state.init_msgs
        if replay:
            logger.info(
                f"[REPLAY] → listener session={self.session_id} "
                f"({len(state.synthdefs)} SynthDef(s), {len(state.init_msgs)} init msg(s))"
            )
        for raw in replay:
            try:
                self._stream_to_self_framed(raw)
            except Exception as e:
                logger.error(f"[REPLAY] stream error: {e}")

    # ── Listener routing ─────────────────────────────────────────────

    def _route_to_listeners(self, data: bytes, address: str):
        """Strip /listen/ prefix and forward to all listeners via framed stream.

        /listen/d_recv    → stored in session state (replayed to late-joiners)
        /listen/g_new,
        /listen/g_freeAll → stored in init_msgs (replayed to late-joiners)
        all others         → forwarded only, not stored
        """
        listener_data = strip_listen_prefix(data)
        state = _session_state[self.session_id]

        if address.startswith('/listen/d_recv'):
            state.synthdefs[listener_data] = listener_data
            logger.info(
                f"[STORE] SynthDef session={self.session_id} "
                f"({len(listener_data)} bytes, total={len(state.synthdefs)})"
            )
        elif address.startswith(('/listen/g_new', '/listen/g_freeAll')):
            if listener_data not in state.init_msgs:
                state.init_msgs.append(listener_data)

        for client in list(self._listeners[self.session_id]):
            try:
                client._stream_to_self_framed(listener_data)
            except Exception as e:
                logger.error(
                    f"[relay→listener] session={self.session_id}: {e}"
                )

    # ── Send helpers ─────────────────────────────────────────────────

    def _check_limits(self, data: bytes) -> bool:
        """Returns False (and logs) if the message exceeds size or rate limits."""
        if len(data) > OSCHubProtocol.max_msg_size:
            logger.warning(
                f"[LIMIT] Oversized message ({len(data)} bytes) "
                f"from '{self.display_name}' — dropped"
            )
            return False
        now = time.monotonic()
        if now - self._rate_window >= 1.0:
            self._rate_count = 0
            self._rate_window = now
        self._rate_count += 1
        if self._rate_count > OSCHubProtocol.rate_limit:
            logger.warning(
                f"[LIMIT] Rate limit exceeded by '{self.display_name}' "
                f"({self._rate_count} msg/s) — dropped"
            )
            return False
        return True

    def _bundle_contains_who(self, data: bytes, _depth: int = 0) -> bool:
        """Returns True if data is an OSC bundle containing a /who message."""
        if _depth > 8:
            return False
        if data[:7] != b'#bundle' or len(data) < 16:
            return False
        pos = 16
        while pos + 4 <= len(data):
            size = struct.unpack('>I', data[pos:pos + 4])[0]
            pos += 4
            if size == 0 or pos + size > len(data):
                break
            elem = data[pos:pos + size]
            pos += size
            if elem[:7] == b'#bundle':
                if self._bundle_contains_who(elem, _depth + 1):
                    return True
            elif parse_osc_address(elem) == '/who':
                return True
        return False

    def _broadcast_raw(self, data: bytes):
        """Send raw OSC data (no address rewriting) to all other performers via stream."""
        for client in list(self.sessions.get(self.session_id, {}).values()):
            if client is not self:
                try:
                    out_id = client._quic.get_next_available_stream_id(is_unidirectional=True)
                    header = encode_varint(0x54) + encode_varint(client.webtransport_stream_id)
                    client._quic.send_stream_data(
                        stream_id=out_id, data=header + data, end_stream=True
                    )
                    client.transmit()
                except Exception as e:
                    logger.error(f"Broadcast-raw error: {e}")

    def _send_to_self(self, data: bytes):
        """Sends an OSC message to this client only via Datagram."""
        try:
            self._http.send_datagram(self.webtransport_stream_id, data)
            self.transmit()
        except Exception as e:
            logger.error(f"Send-to-self error: {e}")

    def _send_to_self_stream(self, data: bytes):
        """Sends an OSC message to this client only via reliable unidirectional stream."""
        try:
            out_id = self._quic.get_next_available_stream_id(is_unidirectional=True)
            header = encode_varint(0x54) + encode_varint(self.webtransport_stream_id)
            self._quic.send_stream_data(
                stream_id=out_id, data=header + data, end_stream=True
            )
            self.transmit()
        except Exception as e:
            logger.error(f"Send-to-self-stream error: {e}")

    def _stream_to_self_framed(self, data: bytes):
        """Send data to this client via stream with a 4-byte big-endian length prefix.

        Used exclusively for listener delivery so the listener page can split
        the byte stream into individual OSC messages.
        """
        try:
            framed = frame_message(data)
            out_id = self._quic.get_next_available_stream_id(is_unidirectional=True)
            header = encode_varint(0x54) + encode_varint(self.webtransport_stream_id)
            self._quic.send_stream_data(
                stream_id=out_id, data=header + framed, end_stream=True
            )
            self.transmit()
        except Exception as e:
            logger.error(f"Stream-to-self-framed error: {e}")

    def _handle_who(self):
        """Replies to the sender with the list of display names in the session."""
        if not self.session_id:
            return
        display_names = [p.display_name for p in self.sessions[self.session_id].values()]
        reply = build_osc_message('/who/reply', *display_names)
        self._send_to_self(reply)
        logger.info(f"[/who] Replied to '{self.display_name}' with {display_names}")

    def _handle_ping(self, data: bytes):
        """Replies to the sender with /ping/reply, preserving all arguments."""
        reply = rewrite_ping_to_reply(data)
        self._send_to_self(reply)
        logger.debug(f"[/ping] Replied to '{self.display_name}'")

    def broadcast_data(self, data, is_datagram=True):
        """Relays received data to all other performers in the same session.

        The OSC address is rewritten to /remote/<display_name>/<original_address>
        so that recipients can identify the sender and route messages via OSCdef.
        Rewriting is skipped when --no-rewrite is active.
        """
        if not self.session_id:
            return

        if OSCHubProtocol.no_rewrite:
            rewritten = data
        elif data[:7] == b'#bundle':
            rewritten = rewrite_bundle(data, self.display_name)
        else:
            original_address = parse_osc_address(data)
            if not original_address:
                rewritten = data  # non-OSC binary: pass through unchanged
            else:
                rewritten = rewrite_osc_address(data, self.display_name, original_address)

        clients = self.sessions.get(self.session_id, {})

        for cid, client in clients.items():
            if client is not self:
                try:
                    if is_datagram:
                        client._http.send_datagram(client.webtransport_stream_id, rewritten)
                    else:
                        out_id = client._quic.get_next_available_stream_id(is_unidirectional=True)
                        header = encode_varint(0x54) + encode_varint(client.webtransport_stream_id)
                        client._quic.send_stream_data(
                            stream_id=out_id, data=header + rewritten, end_stream=True
                        )
                    client.transmit()
                except Exception as e:
                    logger.error(f"Relay error in session {self.session_id}: {e}")

    # ── Disconnect ───────────────────────────────────────────────────

    def connection_lost(self, exc):
        """Clean up session data and notify peers when a client disconnects."""
        self._stream_buffers.clear()

        if self.role == "listener" and self.session_id:
            self._listeners[self.session_id].discard(self)
            logger.info(
                f"[LEAVE] listener  session={self.session_id} "
                f"(remaining: {len(self._listeners[self.session_id])})"
            )
        elif (self.session_id and self.client_id
              and self.sessions.get(self.session_id, {}).get(self.client_id) is self):
            # Only performers that actually joined (rejected ones never registered)
            self.sessions[self.session_id].pop(self.client_id, None)
            remaining = self.sessions.get(self.session_id, {})
            if remaining:
                leave_msg = build_osc_message('/hub/leave', self.display_name)
                for client in list(remaining.values()):
                    try:
                        out_id = client._quic.get_next_available_stream_id(is_unidirectional=True)
                        header = encode_varint(0x54) + encode_varint(client.webtransport_stream_id)
                        client._quic.send_stream_data(
                            stream_id=out_id, data=header + leave_msg, end_stream=True
                        )
                        client.transmit()
                    except Exception:
                        pass
            else:
                del self.sessions[self.session_id]
            logger.info(
                f"[LEAVE] performer session={self.session_id} "
                f"id={self.client_id} name={self.display_name}"
            )

        super().connection_lost(exc)


# ─────────────────────── Entry point ────────────────────────────────

async def main():
    parser = argparse.ArgumentParser(description="WebTransport OSC Hub Server")
    parser.add_argument("--host", default="0.0.0.0", help="Listen host")
    parser.add_argument("--port", type=int, default=8443, help="Listen port")
    parser.add_argument("--cert", required=True, help="Path to TLS certificate (fullchain.pem)")
    parser.add_argument("--key", required=True, help="Path to TLS private key (privkey.pem)")
    parser.add_argument("--max-msg-size", type=int, default=65536,
                        help="Max OSC message size in bytes per message (default: 65536)")
    parser.add_argument("--rate-limit", type=int, default=200,
                        help="Max messages per second per client (default: 200)")
    parser.add_argument("--no-rewrite", action="store_true",
                        help="Disable OSC address rewriting (pass frames through verbatim)")
    parser.add_argument("--performer-keys", default=DEFAULT_PERFORMER_KEYS, metavar="FILE",
                        help="JSON file mapping session IDs to performer keys "
                             "(default: performer_keys.json next to this script; "
                             "used only if it exists; re-read when it changes)")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Log level (default: INFO)")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper()),
        format='%(asctime)s [%(levelname)s] %(message)s'
    )

    OSCHubProtocol.max_msg_size = args.max_msg_size
    OSCHubProtocol.rate_limit = args.rate_limit
    OSCHubProtocol.no_rewrite = args.no_rewrite
    OSCHubProtocol.performer_keys = PerformerKeys(args.performer_keys)
    OSCHubProtocol.performer_keys._reload()
    if not OSCHubProtocol.performer_keys._mtime:
        logger.info(f"[KEYS] No performer keys file ({args.performer_keys}) — all sessions are open")
    logger.info(
        f"Limits: max_msg_size={args.max_msg_size} bytes, "
        f"rate_limit={args.rate_limit} msg/s"
        + (" [no-rewrite]" if args.no_rewrite else "")
    )

    configuration = QuicConfiguration(
        is_client=False,
        alpn_protocols=H3_ALPN,
        max_datagram_frame_size=1500
    )
    configuration.load_cert_chain(certfile=args.cert, keyfile=args.key)

    logger.info(f"Starting WebTransport OSC Hub on {args.host}:{args.port}...")
    await serve(
        args.host,
        args.port,
        configuration=configuration,
        create_protocol=OSCHubProtocol
    )
    await asyncio.Event().wait()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Server stopped.")
