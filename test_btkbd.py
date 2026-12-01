"""Enhetstester for btkbd uten root, D-Bus eller Bluetooth.

Kjør fra scripts/btkbd/:
    python3 -m unittest test_btkbd -v

Alt skrives til midlertidige mapper - ingenting i /run, /var/lib eller
hjemmemappa. evdev brukes bare i testene som trenger det (hoppes over
hvis det mangler).
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import queue
import socket
import stat
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import btkbd

TIMEOUT = 2.0

try:
    import evdev  # noqa: F401
    HAVE_EVDEV = True
except ImportError:
    HAVE_EVDEV = False


def setUpModule():
    # Ikke la loggmeldinger fra btkbd fylle testutskriften.
    global _log_patch
    _log_patch = mock.patch.object(btkbd, "log", lambda msg: None)
    _log_patch.start()


def tearDownModule():
    _log_patch.stop()


class FakeStdin:
    """Iterabel stdin der testen bestemmer når hver linje kommer."""

    def __init__(self):
        self.q: queue.Queue = queue.Queue()

    def feed(self, line):
        self.q.put(line)

    def eof(self):
        self.q.put(None)

    def __iter__(self):
        while True:
            line = self.q.get()
            if line is None:
                return
            yield line + "\n"


def make_console():
    stdin = FakeStdin()
    out = io.StringIO()
    return btkbd.Console(stream=stdin, interactive=True, out=out), stdin, out


def ask_in_thread(console, prompt="btkbd> "):
    """Starter console.ask i egen tråd (som REPL-ens executor gjør)."""
    result: queue.Queue = queue.Queue()
    t = threading.Thread(target=lambda: result.put(console.ask(prompt)),
                         daemon=True)
    t.start()
    return result


def wait_for(predicate, timeout=TIMEOUT):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("tidsavbrudd")
        time.sleep(0.01)


# --------------------------------------------------------------------------
# Console
# --------------------------------------------------------------------------

class ConsoleTest(unittest.TestCase):

    def test_urgent_question_gets_line_before_waiting_repl(self):
        console, stdin, out = make_console()
        repl = ask_in_thread(console)
        wait_for(lambda: "btkbd> " in out.getvalue())

        answers: queue.Queue = queue.Queue()
        console.ask_urgent("Kode: ", answers.put)
        self.assertIn("\nKode: ", out.getvalue(), "prompten skal vises straks")

        stdin.feed("123456")
        self.assertEqual(answers.get(timeout=TIMEOUT), "123456")
        # REPL-prompten skrives på nytt etter svaret
        wait_for(lambda: out.getvalue().endswith("btkbd> "))
        self.assertTrue(repl.empty(), "REPL-en skal ikke ha fått koden")

        stdin.feed("list")
        self.assertEqual(repl.get(timeout=TIMEOUT), "list")

    def test_cancel_returns_next_line_to_repl(self):
        console, stdin, out = make_console()
        repl = ask_in_thread(console)
        answers: queue.Queue = queue.Queue()
        q = console.ask_urgent("Bekreft? ", answers.put)

        self.assertTrue(console.cancel(q))
        self.assertFalse(console.cancel(q), "andre avbrudd er no-op")
        stdin.feed("status")
        self.assertEqual(repl.get(timeout=TIMEOUT), "status")
        self.assertTrue(answers.empty(), "avbrutt spørsmål skal ikke få svar")

    def test_cancel_after_answer_is_noop(self):
        console, stdin, _out = make_console()
        answers: queue.Queue = queue.Queue()
        q = console.ask_urgent("Kode: ", answers.put)
        stdin.feed("1")
        answers.get(timeout=TIMEOUT)
        self.assertFalse(console.cancel(q))

    def test_close_releases_waiting_repl(self):
        console, _stdin, _out = make_console()
        repl = ask_in_thread(console)
        console.close()
        self.assertIsNone(repl.get(timeout=TIMEOUT))
        self.assertIsNone(console.ask("btkbd> "))

    def test_eof_answers_urgent_with_none(self):
        console, stdin, _out = make_console()
        answers: queue.Queue = queue.Queue()
        console.ask_urgent("Kode: ", answers.put)
        stdin.eof()
        self.assertIsNone(answers.get(timeout=TIMEOUT))

    def test_non_interactive_never_asks(self):
        out = io.StringIO()
        console = btkbd.Console(stream=FakeStdin(), interactive=False, out=out)
        answers = []
        self.assertIsNone(console.ask_urgent("Kode: ", answers.append))
        self.assertEqual(answers, [None])
        self.assertIsNone(console.ask("btkbd> "))
        self.assertEqual(out.getvalue(), "")


# --------------------------------------------------------------------------
# Parringsagentens beslutninger
# --------------------------------------------------------------------------

class AgentDecisionTest(unittest.TestCase):

    def test_is_yes(self):
        for svar in ("j", "J", " ja ", "y", "yes"):
            self.assertTrue(btkbd.is_yes(svar), svar)
        for svar in (None, "", "n", "nei", "123456", "jo"):
            self.assertFalse(btkbd.is_yes(svar), svar)

    def test_parse_passkey(self):
        self.assertEqual(btkbd.parse_passkey("123456"), 123456)
        self.assertEqual(btkbd.parse_passkey(" 000042 "), 42)
        for svar in (None, "", "abc", "1234567", "-1", "12 34"):
            self.assertIsNone(btkbd.parse_passkey(svar), svar)


class AgentLogicTest(unittest.TestCase):

    def setUp(self):
        self.console, self.stdin, self.out = make_console()
        self.no_code = False
        self.logic = btkbd.AgentLogic(self.console,
                                      no_code=lambda: self.no_code)
        self.results: queue.Queue = queue.Queue()

    def reply(self, *args):
        self.results.put(("ok",) + args)

    def fail(self, kind):
        self.results.put(("fail", kind))

    def test_confirmation_yes(self):
        self.logic.request_confirmation(123456, self.reply, self.fail)
        self.assertIn("123456", self.out.getvalue())
        self.stdin.feed("j")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("ok",))

    def test_confirmation_default_is_reject(self):
        self.logic.request_confirmation(1, self.reply, self.fail)
        self.stdin.feed("")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Rejected"))

    def test_authorization_asks_outside_no_code(self):
        self.logic.request_authorization(self.reply, self.fail)
        self.assertIn("[j/N]", self.out.getvalue())
        self.stdin.feed("n")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Rejected"))

    def test_no_code_mode_accepts_without_asking(self):
        self.no_code = True
        self.logic.request_confirmation(654321, self.reply, self.fail)
        self.logic.request_authorization(self.reply, self.fail)
        self.assertEqual(self.results.get_nowait(), ("ok",))
        self.assertEqual(self.results.get_nowait(), ("ok",))
        self.assertEqual(self.out.getvalue(), "")

    def test_no_code_does_not_skip_passkey(self):
        # Passkey-metoden har ingen ja/nei - den må fortsatt spørre.
        self.no_code = True
        self.logic.request_passkey(self.reply, self.fail)
        self.assertIn("Skriv koden", self.out.getvalue())

    def test_passkey_retries_until_valid(self):
        self.logic.request_passkey(self.reply, self.fail)
        self.stdin.feed("abc")
        self.stdin.feed("012345")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("ok", 12345))
        self.assertIn("Må være", self.out.getvalue())

    def test_pincode(self):
        self.logic.request_pincode(self.reply, self.fail)
        self.stdin.feed(" 0000 ")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("ok", "0000"))

    def test_cancel_sends_canceled_and_frees_console(self):
        repl = ask_in_thread(self.console)
        self.logic.request_confirmation(1, self.reply, self.fail)
        self.logic.cancel()
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Canceled"))
        self.stdin.feed("list")
        self.assertEqual(repl.get(timeout=TIMEOUT), "list")
        self.assertTrue(self.results.empty())

    def test_cancel_after_answer_sends_nothing(self):
        self.logic.request_confirmation(1, self.reply, self.fail)
        self.stdin.feed("j")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("ok",))
        self.logic.cancel()
        self.assertTrue(self.results.empty())

    def test_new_request_cancels_previous_pending(self):
        # Authorization og så Confirmation før den første er besvart: den
        # første får Canceled, og Cancel fra verten treffer den andre.
        self.logic.request_authorization(self.reply, self.fail)
        self.logic.request_confirmation(42, self.reply, self.fail)
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Canceled"))
        self.assertTrue(self.results.empty())
        self.logic.cancel()
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Canceled"))
        self.assertTrue(self.results.empty())
        repl = ask_in_thread(self.console)
        self.stdin.feed("list")
        self.assertEqual(repl.get(timeout=TIMEOUT), "list",
                         "ingen spørsmål skal henge igjen og spise linjen")

    def test_overlapping_request_answer_goes_to_newest(self):
        self.logic.request_authorization(self.reply, self.fail)
        self.logic.request_confirmation(42, self.reply, self.fail)
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("fail", "Canceled"))
        self.stdin.feed("j")
        self.assertEqual(self.results.get(timeout=TIMEOUT), ("ok",))
        self.logic.cancel()
        self.assertTrue(self.results.empty())

    def test_without_terminal_rejects_as_canceled(self):
        console = btkbd.Console(stream=FakeStdin(), interactive=False,
                                out=io.StringIO())
        logic = btkbd.AgentLogic(console)
        logic.request_confirmation(1, self.reply, self.fail)
        self.assertEqual(self.results.get_nowait(), ("fail", "Canceled"))


# --------------------------------------------------------------------------
# Paringsvindu
# --------------------------------------------------------------------------

class FakeBluez:
    def __init__(self):
        self.calls = []
        self.pairable = False
        self.discoverable = False

    def set_pairable(self, on):
        self.pairable = on
        self.calls.append(("Pairable", on))

    def set_discoverable(self, on, timeout=None):
        if timeout is not None:
            self.calls.append(("DiscoverableTimeout", timeout))
        self.discoverable = on
        self.calls.append(("Discoverable", on))


class PairingWindowTest(unittest.IsolatedAsyncioTestCase):

    async def test_open_and_stop(self):
        bz = FakeBluez()
        w = btkbd.PairingWindow(bz)
        w.open(120)
        self.assertTrue(w.is_open and bz.pairable and bz.discoverable)
        self.assertIn(("DiscoverableTimeout", 120), bz.calls)
        self.assertFalse(w.no_code)
        w.close("stoppet")
        self.assertFalse(w.is_open or bz.pairable or bz.discoverable)

    async def test_no_code_flag_reset_on_close(self):
        w = btkbd.PairingWindow(FakeBluez())
        w.open(60, no_code=True)
        self.assertTrue(w.no_code)
        w.close("vert tilkoblet")
        self.assertFalse(w.no_code)

    async def test_timeout_closes(self):
        bz = FakeBluez()
        w = btkbd.PairingWindow(bz)
        w.open(0.05)
        await asyncio.sleep(0.15)
        self.assertFalse(w.is_open)
        self.assertFalse(bz.pairable)

    async def test_close_when_closed_is_noop(self):
        bz = FakeBluez()
        w = btkbd.PairingWindow(bz)
        w.close("avslutter")
        self.assertEqual(bz.calls, [])

    async def test_reopen_replaces_timer(self):
        bz = FakeBluez()
        w = btkbd.PairingWindow(bz)
        w.open(0.05)
        w.open(10)
        await asyncio.sleep(0.15)
        self.assertTrue(w.is_open, "første timer skal ikke lukke det nye vinduet")
        w.close("stoppet")

    def test_parse_pair_command(self):
        p = btkbd.parse_pair_command
        self.assertEqual(p(""), ("open", 120, False))
        self.assertEqual(p("60"), ("open", 60, False))
        self.assertEqual(p("uten-kode"), ("open", 120, True))
        self.assertEqual(p("uten-kode 30"), ("open", 30, True))
        self.assertEqual(p("stopp"), ("stop", None, False))
        for bad in ("0", "abc", "uten-kode x", "60 70", "99999"):
            self.assertIsNone(p(bad), bad)


# --------------------------------------------------------------------------
# Husket vert og målvalg
# --------------------------------------------------------------------------

class HostStoreTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "btkbd")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_and_permissions(self):
        self.assertIsNone(btkbd.load_last_host(self.state))
        btkbd.save_last_host(self.state, "aa:bb:cc:dd:ee:ff")
        self.assertEqual(btkbd.load_last_host(self.state), "AA:BB:CC:DD:EE:FF")
        mode = stat.S_IMODE(os.stat(self.state).st_mode)
        self.assertEqual(mode, 0o700)
        self.assertEqual(os.listdir(self.state), ["last_host"])

    def test_invalid_mac_not_saved_or_loaded(self):
        btkbd.save_last_host(self.state, "ikke-en-mac")
        self.assertFalse(os.path.exists(self.state))
        os.makedirs(self.state)
        with open(os.path.join(self.state, "last_host"), "w") as fh:
            fh.write("søppel\n")
        self.assertIsNone(btkbd.load_last_host(self.state))

    def test_default_state_dir(self):
        with mock.patch.dict(os.environ, {"STATE_DIRECTORY": "/x/btkbd"}):
            self.assertEqual(btkbd.default_state_dir(), "/x/btkbd")
        env = {k: v for k, v in os.environ.items() if k != "STATE_DIRECTORY"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(btkbd.default_state_dir(), "/var/lib/btkbd")

    def test_choose_target_priority(self):
        a, b = "AA:AA:AA:AA:AA:AA", "BB:BB:BB:BB:BB:BB"
        c = btkbd.choose_target
        self.assertEqual(c(a, b, {b}), a, "--connect vinner")
        self.assertEqual(c(None, b, {a, b}), b, "lagret og paret")
        self.assertEqual(c(None, b, {b.lower()}), b)
        self.assertIsNone(c(None, b, {a}), "lagret men ikke paret ignoreres")
        self.assertIsNone(c(None, None, {a}))

    def test_is_computer(self):
        self.assertTrue(btkbd.is_computer(0x7A010C))   # laptop
        self.assertTrue(btkbd.is_computer(0x000104))   # desktop
        self.assertFalse(btkbd.is_computer(0x240404))  # hodetelefoner
        self.assertFalse(btkbd.is_computer(0))


# --------------------------------------------------------------------------
# Transport (socketpair i stedet for L2CAP)
# --------------------------------------------------------------------------

def pair_of_channels():
    """(vår ctrl, vår intr, vertens ctrl, vertens intr)"""
    c1, c2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    i1, i2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    return c1, i1, c2, i2


class TransportTest(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.states = []
        self.paired = {"AA:AA:AA:AA:AA:AA", "BB:BB:BB:BB:BB:BB"}
        self.t = btkbd.HidTransport(on_state_change=self.states.append,
                                    is_paired=lambda a: a in self.paired)
        self.socks = []

    async def asyncTearDown(self):
        await self.t.disconnect()
        for s in self.socks:
            s.close()

    def channels(self):
        chans = pair_of_channels()
        self.socks.extend(chans)
        return chans

    async def test_unpaired_rejected(self):
        c, i, hc, hi = self.channels()
        self.assertFalse(self.t._on_incoming(c, i, "CC:CC:CC:CC:CC:CC"))
        self.assertFalse(self.t.connected)
        self.assertEqual(c.fileno(), -1, "socket skal være lukket")
        self.assertEqual(self.states, [])

    async def test_attach_and_send(self):
        c, i, hc, hi = self.channels()
        self.assertTrue(self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA"))
        self.assertTrue(self.t.connected)
        self.assertEqual(self.t.peer, "AA:AA:AA:AA:AA:AA")
        await self.t.send(btkbd.CONSUMER_REPORT_ID, b"\x20")
        hi.settimeout(TIMEOUT)
        self.assertEqual(hi.recv(64), bytes([0xA1, 3, 0x20]))
        self.assertEqual(self.states, [True])

    async def test_serve_ctrl_answers_get_protocol(self):
        c, i, hc, hi = self.channels()
        self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA")
        hc.send(bytes([btkbd.HIDP_GET_PROTOCOL]))
        hc.settimeout(TIMEOUT)
        loop = asyncio.get_running_loop()
        data = await loop.run_in_executor(None, hc.recv, 64)
        self.assertEqual(data, bytes([btkbd.HIDP_DATA, 0x01]))

    async def test_newest_connection_wins(self):
        c1, i1, hc1, hi1 = self.channels()
        c2, i2, hc2, hi2 = self.channels()
        self.t._on_incoming(c1, i1, "AA:AA:AA:AA:AA:AA")
        old_task = self.t._serve_task
        self.t._on_incoming(c2, i2, "BB:BB:BB:BB:BB:BB")
        await asyncio.sleep(0.01)

        self.assertEqual(self.t.peer, "BB:BB:BB:BB:BB:BB")
        self.assertIs(self.t.ctrl, c2)
        self.assertEqual(c1.fileno(), -1, "gammel control-kanal lukket")
        self.assertEqual(i1.fileno(), -1, "gammel interrupt-kanal lukket")
        self.assertTrue(old_task.done())
        self.assertEqual(self.states, [True, False, True])

        # En sen feil fra den gamle forbindelsen skal ikke rive ned den nye.
        self.t._detach(c1)
        self.assertTrue(self.t.connected)
        self.assertEqual(self.states, [True, False, True])

    async def test_host_closing_ctrl_detaches(self):
        c, i, hc, hi = self.channels()
        self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA")
        hc.close()
        await asyncio.wait_for(self.t.wait_disconnected(), TIMEOUT)
        self.assertFalse(self.t.connected)
        self.assertIsNone(self.t.peer)
        self.assertEqual(self.states, [True, False])

    async def test_virtual_cable_unplug_detaches(self):
        c, i, hc, hi = self.channels()
        self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA")
        hc.send(bytes([btkbd.HIDP_HID_CONTROL | 0x05]))
        await asyncio.wait_for(self.t.wait_disconnected(), TIMEOUT)
        self.assertFalse(self.t.connected)

    async def test_virtual_cable_unplug_calls_on_unplug(self):
        unplugged = []
        self.t.on_unplug = unplugged.append
        c, i, hc, hi = self.channels()
        self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA")
        hc.send(bytes([btkbd.HIDP_HID_CONTROL | 0x05]))
        await asyncio.wait_for(self.t.wait_disconnected(), TIMEOUT)
        self.assertEqual(unplugged, ["AA:AA:AA:AA:AA:AA"])

    async def test_host_closing_does_not_call_on_unplug(self):
        unplugged = []
        self.t.on_unplug = unplugged.append
        c, i, hc, hi = self.channels()
        self.t._on_incoming(c, i, "AA:AA:AA:AA:AA:AA")
        hc.close()
        await asyncio.wait_for(self.t.wait_disconnected(), TIMEOUT)
        self.assertEqual(unplugged, [])

    async def test_admit_waits_for_pairing_while_window_open(self):
        # BlueZ merker verten som paret litt etter at kanalene er åpnet.
        self.t.pairing_open = lambda: True
        loop = asyncio.get_running_loop()
        loop.call_later(0.05, self.paired.add, "CC:CC:CC:CC:CC:CC")
        c, i, hc, hi = self.channels()
        with mock.patch.object(btkbd, "PAIR_RECHECK_DELAY", 0.02):
            ok = await self.t._admit(c, i, "CC:CC:CC:CC:CC:CC")
        self.assertTrue(ok)
        self.assertEqual(self.t.peer, "CC:CC:CC:CC:CC:CC")

    async def test_admit_gives_up_after_retries(self):
        self.t.pairing_open = lambda: True
        calls = []
        self.t.is_paired = lambda a: calls.append(a) or False
        c, i, hc, hi = self.channels()
        with mock.patch.object(btkbd, "PAIR_RECHECK_DELAY", 0):
            self.assertFalse(await self.t._admit(c, i, "CC:CC:CC:CC:CC:CC"))
        self.assertEqual(c.fileno(), -1)
        # første sjekk + PAIR_RECHECK_TRIES nye + _on_incoming sin
        self.assertEqual(len(calls), btkbd.PAIR_RECHECK_TRIES + 2)

    async def test_admit_strict_outside_window(self):
        self.t.pairing_open = lambda: False
        calls = []
        self.t.is_paired = lambda a: calls.append(a) or False
        c, i, hc, hi = self.channels()
        self.assertFalse(await self.t._admit(c, i, "CC:CC:CC:CC:CC:CC"))
        self.assertEqual(c.fileno(), -1)
        self.assertEqual(len(calls), 2)  # ingen nye forsøk

    async def test_disconnect_when_idle_is_noop(self):
        await self.t.disconnect()
        self.assertEqual(self.states, [])


# --------------------------------------------------------------------------
# REPL
# --------------------------------------------------------------------------

class FailingBluez(FakeBluez):
    def set_pairable(self, on):
        raise btkbd.DBusError("org.bluez.Error.Failed")


class ReplTest(unittest.IsolatedAsyncioTestCase):

    async def run_repl(self, lines, transport=None, window=None, target=None):
        # EOF sendes først når en markør-kommando er behandlet; ellers kan
        # EOF nå Console før REPL-en har spurt, og linjene går tapt.
        console, stdin, _ = make_console()
        for line in lines + ["slutt-markor"]:
            stdin.feed(line)
        transport = transport or btkbd.HidTransport()
        window = window or btkbd.PairingWindow(FakeBluez())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            task = asyncio.create_task(
                btkbd.repl(console, None, transport, None, target, window))
            deadline = time.monotonic() + TIMEOUT
            while "slutt-markor" not in out.getvalue():
                self.assertLess(time.monotonic(), deadline, "tidsavbrudd")
                self.assertFalse(task.done(), "REPL-en døde")
                await asyncio.sleep(0.01)
            stdin.eof()
            await asyncio.wait_for(task, TIMEOUT)
        return out.getvalue()

    async def test_disconnect_clears_target(self):
        t = btkbd.HidTransport(is_paired=lambda a: True)
        c1, c2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        i1, i2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(c2.close)
        self.addCleanup(i2.close)
        t._on_incoming(c1, i1, "AA:AA:AA:AA:AA:AA")
        target = {"mac": "AA:AA:AA:AA:AA:AA"}
        out = await self.run_repl(["disconnect"], transport=t, target=target)
        self.assertIn("Koblet fra.", out)
        self.assertFalse(t.connected)
        self.assertIsNone(target["mac"],
                          "reconnect_loop skal ikke koble straks til igjen")

    async def test_pair_dbus_error_does_not_kill_repl(self):
        bz = FailingBluez()
        window = btkbd.PairingWindow(bz)
        out = await self.run_repl(["pair uten-kode", "pair stopp", "nope"],
                                  window=window, target={"mac": None})
        self.assertIn("Klarte ikke åpne paringsvinduet", out)
        self.assertFalse(window.is_open)
        self.assertFalse(window.no_code)
        self.assertIn("Paringsvinduet er ikke åpent.", out)
        self.assertIn("Ukjent kommando: nope", out, "REPL-en lever videre")


# --------------------------------------------------------------------------
# Report descriptor, mediataster og SDP
# --------------------------------------------------------------------------

def parse_descriptor(desc: bytes):
    """Minimal HID-descriptor-parser: returnerer {report_id: input-bits}
    og listen av Consumer-usages, og sjekker at samlingene er balanserte."""
    bits: dict[int, int] = {}
    consumer_usages = []
    size = count = 0
    report_id = 0
    usage_page = 0
    depth = 0
    i = 0
    while i < len(desc):
        prefix = desc[i]
        n = {0: 0, 1: 1, 2: 2, 3: 4}[prefix & 0x03]
        data = int.from_bytes(desc[i + 1:i + 1 + n], "little")
        tag = prefix & 0xFC
        i += 1 + n
        if tag == 0x04:            # Usage Page
            usage_page = data
        elif tag == 0x08 and usage_page == 0x0C and n == 1 and depth > 0:
            consumer_usages.append(data)
        elif tag == 0x74:          # Report Size
            size = data
        elif tag == 0x94:          # Report Count
            count = data
        elif tag == 0x84:          # Report ID
            report_id = data
        elif tag == 0x80:          # Input
            bits[report_id] = bits.get(report_id, 0) + size * count
        elif tag == 0xA0:          # Collection
            depth += 1
        elif tag == 0xC0:          # End Collection
            depth -= 1
            if depth < 0:
                raise AssertionError("ubalansert End Collection")
    if depth != 0:
        raise AssertionError("ubalansert Collection")
    return bits, consumer_usages


class DescriptorTest(unittest.TestCase):

    def test_report_lengths_match_packing(self):
        bits, _ = parse_descriptor(btkbd.REPORT_DESCRIPTOR)
        self.assertEqual(bits[btkbd.KEYBOARD_REPORT_ID],
                         8 * len(btkbd.KeyboardState().report()))
        self.assertEqual(bits[btkbd.MOUSE_REPORT_ID], 8 * 7)
        self.assertEqual(bits[btkbd.CONSUMER_REPORT_ID],
                         8 * len(btkbd.ConsumerState().report()))

    def test_consumer_usages_in_bit_order(self):
        # Parseren teller bare 1-byte Consumer-usages inne i en samling, så
        # samlingens egen usage og musas AC Pan (2 byte) er ikke med.
        _, usages = parse_descriptor(btkbd.REPORT_DESCRIPTOR)
        self.assertEqual(usages, [u for _n, u in btkbd.CONSUMER_KEYS])
        self.assertEqual(usages, [0xCD, 0xB5, 0xB6, 0xB7, 0xE2, 0xE9, 0xEA])

    def test_consumer_state(self):
        cc = btkbd.ConsumerState()
        self.assertTrue(cc.press(0x01))
        self.assertFalse(cc.press(0x01))
        self.assertTrue(cc.press(0x40))
        self.assertEqual(cc.report(), bytes([0x41]))
        self.assertTrue(cc.release(0x01))
        self.assertFalse(cc.release(0x01))
        cc.clear()
        self.assertEqual(cc.report(), b"\x00")

    @unittest.skipUnless(HAVE_EVDEV, "python-evdev mangler")
    def test_media_keys_mapping(self):
        from evdev import ecodes as e
        cmap = btkbd.build_consumer_map()
        self.assertEqual(cmap[e.KEY_PLAYPAUSE], 0x01)
        self.assertEqual(cmap[e.KEY_MUTE], 0x10)
        self.assertEqual(cmap[e.KEY_VOLUMEUP], 0x20)
        self.assertEqual(cmap[e.KEY_VOLUMEDOWN], 0x40)
        keymap = btkbd.build_keymap()
        for code in (e.KEY_MUTE, e.KEY_VOLUMEUP, e.KEY_VOLUMEDOWN):
            self.assertNotIn(code, keymap, "skal gå som mediatast")
        self.assertFalse(set(cmap) & set(keymap))

    def test_sdp_name_is_escaped(self):
        name = "a<b&\"c'"
        root = ET.fromstring(btkbd.sdp_record(name).encode())
        self.assertEqual(
            root.find("./attribute[@id='0x0100']/text").get("value"), name)


# --------------------------------------------------------------------------
# Statusfil (waybar)
# --------------------------------------------------------------------------

class StatusFileTest(unittest.TestCase):

    def test_exactly_four_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = os.path.join(tmp, "run-btkbd")
            path = os.path.join(d, "status.json")
            with mock.patch.object(btkbd, "STATUS_DIR", d), \
                    mock.patch.object(btkbd, "STATUS_PATH", path):
                btkbd.write_status(True, True, "AA:BB:CC:DD:EE:FF", "Gamingpc")
                with open(path) as fh:
                    data = json.load(fh)
                self.assertEqual(data, {"mode": "remote", "connected": True,
                                        "peer": "AA:BB:CC:DD:EE:FF",
                                        "name": "Gamingpc"})
                btkbd.clear_status()
                self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
