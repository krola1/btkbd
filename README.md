# btkbd

**English** | [Norsk](README.no.md)

Turn a Linux laptop into a real Bluetooth keyboard and mouse. Any computer
sees it as an ordinary HID device — no software is needed on the receiving
side, and it works on machines with no network. It does *not* work in
BIOS/UEFI setup: that requires the boot protocol, which btkbd doesn't
support. It works once the host's operating system has started.

From a Windows laptop: use [BleHid](https://github.com/abhishek-raj/windows-ble-hid) —
see [Windows](#windows).

> Note: btkbd's own prompts, status messages and interactive commands are in
> Norwegian. The commands are listed below with their meaning.

## Dependencies

Arch Linux:

```fish
sudo pacman -S python-dbus python-gobject python-evdev bluez bluez-utils
```

## 1. Configure BlueZ

Only needed the first time (or after a BlueZ update that resets the drop-in
file). If you run `sudo ./btkbd.py` while the input plugin is still active,
btkbd detects it on startup, shows exactly what it will change, asks for
confirmation, and runs the setup before continuing — you don't need to run
`--setup` manually first. If you'd rather do it as a separate step (e.g. to
get the restart out of the way beforehand), that works too:

```fish
sudo ./btkbd.py --setup
```

`setup-bluez.sh` is just a wrapper around the same command.

The setup does two things: it disables the `input` plugin in `bluetoothd`
(which otherwise occupies L2CAP ports 17 and 19, because it normally
*receives* keyboards), and sets the Class of Device to `0x0025C0` so hosts
recognize the laptop as keyboard + pointing device.

> While this is active, the laptop itself can't use Bluetooth keyboards or
> mice. Bluetooth audio is unaffected — that's a different plugin.
> `sudo ./btkbd.py --setup --undo` reverts everything.

It writes to `/etc` and restarts `bluetooth.service` — a restart that
disconnects headphones and anything else connected at the time. Since it's a
system change that outlives the program, it asks before doing it, even when
triggered automatically at startup. If you've automated your setup (e.g. as a
service), `--yes` skips the confirmation in the automatic path as well.

## 2. Start

```fish
sudo ./btkbd.py --list          # see which input devices are picked up
sudo ./btkbd.py --name "My laptop"
```

btkbd remembers the last host it was connected to (in
`/var/lib/btkbd/last_host`) and connects to it automatically on next start.
The order is:

1. `--connect MAC`, if given
2. the remembered host, as long as BlueZ still has it paired
3. otherwise: if you have paired computers, btkbd asks which one to connect
   to (by number), or Enter to wait for an incoming connection. The list only
   shows computers, not headphones etc.

The remembered host is updated every time a connection comes up, including
when the host connects on its own.

## 3. Pair with a host

Start `btkbd.py` **first**, in a terminal window — the SDP record must be
published before the host can see you as a keyboard, and pairing is answered
in the terminal.

The laptop is only visible and pairable during a **pairing window**. Outside
the window it rejects new pairings, and only already-paired hosts may
connect.

- The first time (no remembered host, none chosen from the list) a 300 s
  window opens automatically.
- Otherwise, open it yourself in the btkbd window:

| Command | Effect |
|---|---|
| `pair` | open a pairing window for 120 s |
| `pair 60` | open a pairing window for 60 s |
| `pair uten-kode` | one-click pairing on the host, no confirmation here ("without code") |
| `pair stopp` | close the window ("stop") |

The window closes when time runs out, on `pair stopp`, when the first HID
connection comes up, and when btkbd exits.

Then add a Bluetooth device on the host (on Windows: Settings → Bluetooth →
Add device). The host shows a six-digit code and asks whether it matches. The same code is shown in the
btkbd window — you don't need to type it, just confirm with `j` (yes):

```
[btkbd] Bekreft kode 123456 - stemmer det med det verten viser? [j/N] j
```

Also confirm on the host. The question appears immediately, even
if btkbd is waiting at its command prompt (`btkbd> `), and your answer goes
to the pairing, not the command line. If the host cancels the pairing, the
question disappears and your next line goes to the command line again.

With `pair uten-kode` btkbd answers yes automatically, so a single click on
the host is enough. Only use it when you know which host is pairing — during
that window anyone in range can pair.

If the host uses legacy PIN pairing (hosts without Secure Simple Pairing),
btkbd instead asks: `[btkbd] Skriv PIN-kode fra verten:` ("enter PIN from
host").

When btkbd runs without a terminal (as a service), no pairing window is ever
opened and pairing requests are rejected. Pair interactively first.

**Paired with an older version of btkbd?** The HID descriptor has been
extended with media keys, and hosts usually only read it during pairing.
Remove the device on the host (in its Bluetooth settings) and pair
again once with `pair`. Without that, keyboard and mouse work as before, but
media keys don't.

Afterwards you can skip pairing and connect directly, either with the flag:

```fish
sudo ./btkbd.py --connect AA:BB:CC:DD:EE:FF
```

or, while running, type `connect AA:BB:CC:DD:EE:FF` (or `connect <number>`
from `list`) in the btkbd window — see "While running" below.

When btkbd has a host to connect to (remembered, `--connect`, or chosen from
the list), it keeps the connection up itself: if it drops, or fails at
startup, it retries automatically with increasing delays (2s, 4s, 8s … up to
30s) until it succeeds.

`disconnect` in the btkbd window, or removing the device on the host, stops this
until the next time a connection comes up (`connect`, the host connects, or
btkbd is restarted). The remembered host on disk is kept.

Only one connection is up at a time. A new incoming connection from a paired
host takes over, and if you're in REMOTE, the keyboard is released (back to
LOCAL).

## 4. Usage

The program starts in **LOCAL** mode (`LOKAL`) — nothing is forwarded.

**Hold both Shift keys for half a second and release** to toggle between
LOCAL and REMOTE. In REMOTE everything — keys, touchpad, TrackPoint, mouse —
goes to the host, and nothing to the local compositor.

Shift+Shift was chosen because both are pure modifiers: the combination
produces no character and triggers no shortcut, either locally or on the
host, so it doesn't matter that it leaks through. Shift still works as
Shift.

The actual switch happens on *release*, not when the hold time is reached —
you get a "ready" message when it's armed. The reason is that the compositor
must see both press and release; switching mid-press leaves Shift stuck
locally.

If you want something else, `--toggle` takes any combination of evdev names:

```fish
sudo ./btkbd.py --toggle KEY_LEFTCTRL+KEY_LEFTALT+KEY_LEFTSHIFT
sudo ./btkbd.py --toggle KEY_RIGHTALT+KEY_LEFTMETA
```

Stick to pure modifiers (`KEY_LEFTCTRL`, `KEY_LEFTSHIFT`, `KEY_LEFTALT`,
`KEY_LEFTMETA`, `KEY_RIGHTSHIFT`, `KEY_RIGHTALT`, `KEY_RIGHTMETA`). If you
use a regular key, both the local machine and the host receive it too —
the program warns about this on startup. `KEY_CAPSLOCK` is technically
possible, but then Caps Lock toggles locally every time you switch.

Safety nets:

- The grab only happens when no keys are held, so the local compositor never
  ends up with a "stuck" modifier. If you're holding another key when you
  release the combination, the switch is cancelled.
- When switching back, an empty report is sent first so no key stays pressed
  on the host.
- If the Bluetooth connection drops, the keyboard is released automatically.
- Ctrl-C or `systemctl stop` always releases too.
- Worst case: SSH in from your phone and run `sudo pkill -f btkbd`.

## While running

When running interactively (not as a service), the btkbd window accepts
simple commands in addition to the status lines:

| Command | Effect |
|---|---|
| `list` | show paired devices |
| `pair [sec]` / `pair uten-kode [sec]` / `pair stopp` | pairing window, see section 3 |
| `connect <no\|MAC>` | connect — number from `list`, or a MAC directly |
| `disconnect` | disconnect from the current host |
| `status` | show mode (LOCAL/REMOTE) and who it's connected to |
| `toggle` | switch LOCAL/REMOTE without the key combination |
| `quit` | exit btkbd (same as Ctrl-C) |

When btkbd runs as a service (no tty), pairing, the device picker and the
command line are unavailable — they need a terminal to ask in. Pair
interactively first; the service then connects to the remembered host
automatically using the reconnect logic described in section 3.

## Keyboard layout

The program sends HID usage codes, i.e. *positions*, not characters. The host
decides the layout. If the host uses a Norwegian layout, you get
`ø æ å` where you expect them; with US layout you get `; ' [`. `KEY_102ND`
(the `<>|` key next to left Shift on ISO keyboards) is included, so it works
too.

## Media keys

Play/pause, next, previous, stop, mute and volume up/down are sent as media
keys (HID Consumer Control), so they control music and volume on the host
in REMOTE. Requires the host to have paired with the new HID descriptor
(see section 3).

The keys must reach btkbd as the evdev codes `KEY_PLAYPAUSE`,
`KEY_NEXTSONG`, `KEY_PREVIOUSSONG`, `KEY_STOPCD`, `KEY_MUTE`, `KEY_VOLUMEUP`
and `KEY_VOLUMEDOWN`. If you use keyd, btkbd reads "keyd virtual keyboard",
so your keyd config decides what the Fn keys become. Check with `--debug`:
each media key should produce a line `mediatast -> ..`.

| Key | Bit in report |
|---|---|
| `KEY_PLAYPAUSE` | 0x01 |
| `KEY_NEXTSONG` | 0x02 |
| `KEY_PREVIOUSSONG` | 0x04 |
| `KEY_STOPCD` | 0x08 |
| `KEY_MUTE` | 0x10 |
| `KEY_VOLUMEUP` | 0x20 |
| `KEY_VOLUMEDOWN` | 0x40 |

## Status file (waybar)

While btkbd is running, it keeps `/run/btkbd/status.json` updated with mode,
connection state and the name of the paired device:

```json
{"mode": "remote", "connected": true, "peer": "AA:BB:CC:DD:EE:FF", "name": "Desktop"}
```

The file is rewritten on every mode or connection change, and removed when
btkbd exits — its absence means "not running". This makes it easy to show
LOCAL/REMOTE in a status bar such as waybar (e.g. a `custom/btkbd` module
with a small script that watches the file).

## Useful flags

| Flag | Effect |
|---|---|
| `--device /dev/input/event3` | only use specific devices (repeatable) |
| `--toggle KEY_LEFTCTRL+KEY_LEFTALT` | different toggle combination |
| `--toggle-hold 1.0` | longer hold before arming |
| `--touchpad-speed 18` | faster touchpad |
| `--natural-scroll` | reverse scroll direction |
| `--no-tap` | disable tap-to-click |
| `--mouse-rate 200` | more mouse reports per second |
| `--no-discoverable` | don't open a pairing window automatically the first time |
| `--connect MAC` | connect to this host instead of the remembered one |
| `--debug` | log the reports actually sent |
| `--selftest` | validate report packing without Bluetooth |
| `--status` | show host/device mode and exit (doesn't need root) |

## As a service

```fish
sudo ln -sf (realpath btkbd.py) /usr/local/bin/btkbd
sudo cp btkbd.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now btkbd
```

With the symlink, the service follows the code in your checkout. If you
previously *copied* `btkbd.py` to `/usr/local/bin/btkbd`, `ln -sf` replaces
the copy. The unit file, on the other hand, is a copy: copy it again (and run
`daemon-reload`) when it changes — the current one has
`StateDirectory=btkbd`, which is needed to remember the host.

Pair interactively first (see section 3); the service then connects to the
remembered host. Note that you lose the status lines in the terminal —
`journalctl -fu btkbd` shows them.

## Troubleshooting

**`UUID already registered`** or **`PSM 17 er opptatt`** (PSM 17 is busy) —
the input plugin is still running. Both have the same cause: the plugin owns
both the HID UUID and the ports. Verify with:

```fish
./btkbd.py --status
```

If it says `vert` (host), the drop-in file hasn't taken effect. Run
`sudo ./btkbd.py --setup` and `sudo systemctl restart bluetooth`. The program
checks this itself on startup and runs the setup automatically (after
confirmation) if the plugin is still active — this error typically only shows
up in a race where the plugin is re-enabled *after* btkbd has started.

**The host sees the device, but as "unknown"** — the Class of Device isn't
set. Check `Class` in `/etc/bluetooth/main.conf` and restart `bluetooth`.

**Paired, but no connection** — many hosts (Windows in particular) don't
connect on their own. Use
`--connect <MAC>`, or click the device in the host's Bluetooth list.

**The host can't find the laptop** — the pairing window isn't open. Type
`pair` in the btkbd window. `avviser forbindelse fra ... - ikke paret`
(rejecting connection from … — not paired) in the log means a host tried to
connect without being paired.

**The connection drops after a few seconds** — the host got no reply on the
control channel. Run `sudo btmon` in another window and look at what's sent
just before the disconnect.

**The pointer stays on the laptop** — check that `sudo ./btkbd.py --list`
shows a line of type `touchpad`. If it doesn't, the device isn't recognized;
open an issue with the output of
`sudo libinput list-devices | grep -A2 Kernel`. `--debug` shows the reports
actually sent.

**The mouse lags** — Bluetooth Classic has around 7–10 ms of latency in
practice. Good enough for typing and navigating, not good enough for aiming
in shooters.

## Windows

btkbd doesn't run on Windows. **Use
[BleHid](https://github.com/abhishek-raj/windows-ble-hid) instead** — a separate
project (MIT) that does the same thing as btkbd, but over Bluetooth Low Energy
(HID over GATT) using Windows' built-in Bluetooth stack. No driver, no dongle,
no administrator rights, and no software on the receiving side.

Before you rely on it:

- The Bluetooth radio in the Windows laptop must support the LE peripheral role.
  Check with `BleHid.Cli.exe --diagnose` — if it says `Peripheral role : False`,
  it won't work on that machine.
- With a Windows host: the machine shows up *twice* in "Add device". Pick the one
  shown as a PC, not the audio device. After BleHid restarts, a Windows host often
  has to remove the device and pair again.
- No media keys, and it doesn't work in BIOS/UEFI (same as btkbd). Linux as a host
  hasn't been tested by the project.

See BleHid's README for current status — this is written against version 0.7.0
(November 2026).

Why not btkbd itself: Windows doesn't let programs use the classic Bluetooth
ports (L2CAP PSM 17/19) a keyboard needs — Microsoft reserves them for its own
HID stack. It would take a custom kernel driver.

### Alternative: via WSL (experimental, not recommended)

> **Experimental, not verified.** btkbd doesn't run directly on Windows:
> Windows doesn't let ordinary programs use the L2CAP ports a Bluetooth
> keyboard needs. The idea here is to run btkbd *inside* WSL2 and lend the
> laptop's Bluetooth adapter to it with `usbipd-win`. The test below finds out
> whether that works at all on your machine, before anything is built for it.

Two things set WSL apart from an ordinary Linux laptop:

1. **The Bluetooth adapter** belongs to Windows. It has to be attached to WSL
   with `usbipd-win`, and the WSL kernel needs Bluetooth support.
2. **The keyboard and touchpad** belong to Windows too — btkbd in WSL can't
   see them. The test therefore uses a *virtual* keyboard (`uinput`) to prove
   that the Bluetooth part works. A real solution additionally needs a small
   Windows program that captures keystrokes and sends them to btkbd.

While the adapter is attached to WSL, **Windows loses Bluetooth** —
headphones etc. on that laptop won't work until you detach it (step 7).

You need: Windows 10/11 with WSL2, administrator rights, and a *different*
computer to act as the host (the one you'll control).

#### Step 1 — Windows: install the tools

In PowerShell (as administrator):

```powershell
wsl --update
winget install --exact dorssel.usbipd-win
```

If you don't have a WSL distro yet: `wsl --install archlinux` (or Ubuntu).

#### Step 2 — WSL: does the kernel support Bluetooth?

This is the key check. In WSL:

```bash
uname -r
zcat /proc/config.gz | grep -E '^CONFIG_(BT|BT_BREDR|BT_HCIBTUSB|INPUT_EVDEV|INPUT_UINPUT)='
```

All five must show `=y` or `=m`:

| Line | Needed for |
|---|---|
| `CONFIG_BT` | Bluetooth at all |
| `CONFIG_BT_BREDR` | classic Bluetooth (what btkbd uses) |
| `CONFIG_BT_HCIBTUSB` | the USB adapter attached from Windows |
| `CONFIG_INPUT_EVDEV` | btkbd reading input devices |
| `CONFIG_INPUT_UINPUT` | the virtual test keyboard |

**If any of the `BT` lines are missing, stop here** and note `uname -r` and
the output. WSL then needs a custom-built kernel before the rest makes sense —
a separate, bigger step. If they show `=m`, load the modules:
`sudo modprobe btusb uinput`.

#### Step 3 — WSL: systemd and packages

btkbd talks to `bluetoothd` over D-Bus and needs systemd. Check that
`/etc/wsl.conf` contains:

```ini
[boot]
systemd=true
```

If you changed it, run `wsl --shutdown` in PowerShell and reopen WSL.

Install the packages (Arch):

```bash
sudo pacman -S python-dbus python-gobject python-evdev bluez bluez-utils linux-firmware usbutils
```

(Ubuntu: `sudo apt install python3-dbus python3-gi python3-evdev bluez linux-firmware usbutils`.)
`linux-firmware` is needed because most Intel and Realtek adapters load
firmware at startup.

#### Step 4 — attach the Bluetooth adapter to WSL

Keep a WSL window open. In PowerShell (as administrator):

```powershell
usbipd list
```

Find the line with "Bluetooth" (e.g. `Intel(R) Wireless Bluetooth(R)`) and
note its BUSID, e.g. `2-10`:

```powershell
usbipd bind --busid 2-10
usbipd attach --wsl --busid 2-10
```

Check in WSL:

```bash
lsusb                                          # the adapter should be listed
sudo dmesg | grep -i -E 'bluetooth|btusb'      # look for firmware errors
sudo systemctl enable --now bluetooth
bluetoothctl show                              # should show "Controller …" and "Powered: yes"
```

**If `bluetoothctl show` shows no controller, stop here** and note the
output of all four commands.

#### Step 5 — WSL: start btkbd

Clone or copy the repo into your WSL home directory (not under `/mnt/c` —
permissions end up wrong there), and run the setup as on Linux:

```bash
git clone https://github.com/krola1/btkbd.git ~/btkbd
cd ~/btkbd
sudo ./btkbd.py --setup
```

Save this as `~/testkeyboard.py` — a virtual keyboard that switches to
REMOTE (Shift+Shift), types `hei fra wsl` and switches back:

```python
#!/usr/bin/env python3
# Virtual keyboard for the WSL test: btkbd can't see the Windows keyboard,
# so this pretends to be a keyboard btkbd can forward.
import time
from evdev import UInput, ecodes as e

TEXT = "hei fra wsl"
KEYS = {c: getattr(e, f"KEY_{c.upper()}") for c in set(TEXT) if c != " "}
KEYS[" "] = e.KEY_SPACE
every = set(KEYS.values()) | {e.KEY_A, e.KEY_Z, e.KEY_ENTER,
                              e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}
ui = UInput({e.EV_KEY: sorted(every)}, name="wsl-testkeyboard")


def press(*codes, hold=0.05):
    for k in codes:
        ui.write(e.EV_KEY, k, 1)
    ui.syn()
    time.sleep(hold)
    for k in codes:
        ui.write(e.EV_KEY, k, 0)
    ui.syn()
    time.sleep(0.05)


print("Virtual keyboard ready. Start btkbd in another window and connect the host.")
input("Press Enter here to send the text ... ")
press(e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT, hold=0.8)   # to REMOTE
time.sleep(1)
for c in TEXT:
    press(KEYS[c])
press(e.KEY_ENTER)
time.sleep(1)
press(e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT, hold=0.8)   # back to LOCAL
input("Done. Enter exits.")
ui.close()
```

Use two WSL windows. The virtual keyboard must exist *before* btkbd starts:

```bash
# window 1
sudo python3 ~/testkeyboard.py

# window 2
cd ~/btkbd
sudo ./btkbd.py --list                 # should list wsl-testkeyboard as keyboard
sudo ./btkbd.py --name "Windows laptop"
```

#### Step 6 — pair and send

1. On the host: add a Bluetooth device and pick "Windows laptop" (as in
   [3. Pair with a host](#3-pair-with-a-host)). Confirm with `j` in window 2.
2. Open a text field on the host (e.g. Notepad).
3. Press Enter in window 1.

**Success:** `hei fra wsl` appears on the host, and window 2 shows `REMOTE`
followed by `LOKAL`. The Bluetooth part then works in WSL, and what remains
is the Windows program that sends real keystrokes.

#### Step 7 — give Bluetooth back to Windows

In PowerShell:

```powershell
usbipd detach --busid 2-10
usbipd unbind --busid 2-10      # optional: stop sharing the adapter entirely
```

#### What the result means

| Stopped at | Means | Next step |
|---|---|---|
| Step 2 (kernel lacks BT) | The stock WSL kernel isn't enough | Build a custom WSL kernel, or the dongle approach |
| Step 4 (no controller) | The adapter can't be attached, or lacks firmware | Check `dmesg`; possibly the dongle approach |
| Step 5 (btkbd won't start) | btkbd's error message says why | Bring the error message |
| Step 6 (paired, but no text) | Pairing works, HID traffic doesn't | Run with `--debug` and `sudo btmon` |
| Success | The WSL route is viable | Build the Windows side for real keystrokes |
