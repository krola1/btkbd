# btkbd

[English](README.md) | **Norsk**

Gjør laptopen til et ekte Bluetooth-tastatur og mus. Datamaskinen du kobler til ser den
som en helt vanlig HID-enhet — ingen programvare på mottakersiden, virker også på
maskiner uten nett. Den virker *ikke* i BIOS/UEFI-oppsett: det krever
boot-protokollen, som btkbd ikke støtter. Den virker først når operativsystemet
på verten har startet.

Fra en Windows-laptop: bruk [BleHid](https://github.com/abhishek-raj/windows-ble-hid) —
se [Windows](#windows).

## Avhengigheter

```fish
sudo pacman -S python-dbus python-gobject python-evdev bluez bluez-utils
```

## 1. Konfigurer BlueZ

Trengs bare første gang (eller etter en BlueZ-oppdatering som nullstiller
drop-in-fila). Kjører du `sudo ./btkbd.py` og input-pluginet fortsatt er
aktivt, oppdager btkbd det selv ved oppstart, viser nøyaktig hva den vil
endre, spør om bekreftelse, og kjører oppsettet før den fortsetter — du
trenger ikke kjøre `--setup` manuelt først. Vil du gjøre det som et eget
steg (f.eks. for å ha unnagjort restarten i forkant), går det fortsatt fint:

```fish
sudo ./btkbd.py --setup
```

`setup-bluez.sh` er bare en wrapper rundt samme kommando.

Oppsettet gjør to ting: deaktiverer `input`-pluginet i `bluetoothd` (som ellers
okkuperer L2CAP-portene 17 og 19 fordi den normalt *tar imot* tastaturer), og
setter Class of Device til `0x0025C0` slik at verter gjenkjenner deg som
tastatur + pekeenhet.

> Mens dette er aktivt kan ikke laptopen selv bruke Bluetooth-tastatur eller
> -mus. BT-lyd er upåvirket — det er en annen plugin.
> `sudo ./btkbd.py --setup --undo` reverserer alt.

Det skriver til `/etc` og starter `bluetooth.service` på nytt — en omstart
som kobler ned hodetelefoner og alt annet som er tilkoblet der og da. Det er
en systemendring som lever videre etter at programmet er avsluttet, derfor
spør den før den gjør det, selv når den kjøres automatisk fra vanlig
oppstart. Har du automatisert oppsettet ditt (f.eks. som tjeneste), tar
`--yes` bort bekreftelsen også i det automatiske løpet.

## 2. Start

```fish
sudo ./btkbd.py --list          # se hvilke enheter som plukkes opp
sudo ./btkbd.py --name "Min laptop"
```

btkbd husker den siste verten den var koblet til (i
`/var/lib/btkbd/last_host`), og kobler til den automatisk ved neste oppstart.
Rekkefølgen er:

1. `--connect MAC`, hvis du har gitt det
2. husket vert, så lenge BlueZ fortsatt har den som paret
3. ellers: har du parede datamaskiner, spør btkbd hvilken du vil koble til
   (nummer), eller Enter for å vente på en innkommende tilkobling. Lista
   viser bare datamaskiner, ikke hodetelefoner o.l.

Husket vert oppdateres hver gang en forbindelse kommer opp, også når
verten kobler seg til selv.

## 3. Par med en vert

Start `btkbd.py` **først**, i et terminalvindu — SDP-posten må være publisert
før verten kan se deg som tastatur, og paringen besvares i terminalen.

Laptopen er bare synlig og parbar i et **paringsvindu**. Utenfor vinduet
avviser den nye paringer, og bare verter som allerede er paret får koble til.

- Første gang (ingen husket vert, ingen valgt fra lista) åpnes et vindu på
  300 s automatisk.
- Ellers åpner du det selv i btkbd-vinduet:

| Kommando | Effekt |
|---|---|
| `pair` | åpne paringsvindu i 120 s |
| `pair 60` | åpne paringsvindu i 60 s |
| `pair uten-kode` | paring med ett klikk på verten, ingen bekreftelse her |
| `pair stopp` | lukk vinduet |

Vinduet lukkes når tiden går ut, ved `pair stopp`, når første HID-forbindelse
kommer opp, og når btkbd avsluttes.

Legg så til en Bluetooth-enhet på verten (i Windows: Innstillinger →
Bluetooth → Legg til enhet). Verten viser en sekssifret kode og spør om den stemmer. Samme kode vises i btkbd-vinduet —
du trenger ikke taste den, bare bekrefte:

```
[btkbd] Bekreft kode 123456 - stemmer det med det verten viser? [j/N] j
```

Bekreft også på verten. Spørsmålet vises med en gang, også om
btkbd står og venter på en kommando (`btkbd> `), og svaret ditt går til
paringen, ikke til kommandolinjen. Avbryter verten paringen, forsvinner
spørsmålet, og neste linje du skriver går til kommandolinjen igjen.

Med `pair uten-kode` svarer btkbd ja automatisk, så ett klikk på verten holder.
Bruk det bare når du vet hvilken vert som parer — i det vinduet kan
hvem som helst innen rekkevidde pare.

Bruker verten eldre PIN-kode-paring (verter uten Secure Simple Pairing),
spør btkbd i stedet: `[btkbd] Skriv PIN-kode fra verten:`.

Kjører btkbd uten terminal (som tjeneste), åpnes aldri noe paringsvindu, og
paringsspørsmål avvises. Par interaktivt først.

**Har du paret med en eldre versjon av btkbd?** HID-beskrivelsen er utvidet
med mediataster, og verter leser den som regel bare ved paring. Fjern
enheten på verten (i Bluetooth-innstillingene), og par på nytt én gang
med `pair`. Uten det virker tastatur og mus som før, men mediatastene ikke.

Etterpå kan du hoppe over paringen og koble rett opp, enten med flagget:

```fish
sudo ./btkbd.py --connect AA:BB:CC:DD:EE:FF
```

eller mens programmet kjører, skriv `connect AA:BB:CC:DD:EE:FF` (eller
`connect <nummer>` fra `list`) i selve btkbd-vinduet - se «Mens den kjører»
under.

Har btkbd en vert å koble til (husket, `--connect` eller valgt fra listen),
holder den forbindelsen oppe selv: faller den, eller feiler den ved oppstart, prøver den
på nytt automatisk med økende mellomrom (2s, 4s, 8s ... opptil 30s) til den
lykkes.

`disconnect` i btkbd-vinduet, eller å fjerne enheten på verten, stopper dette
til neste gang en forbindelse kommer opp (`connect`, verten kobler seg til,
eller btkbd startes på nytt). Husket vert på disk beholdes.

Bare én forbindelse er oppe om gangen. En ny innkommende forbindelse fra en
paret vert tar over, og står du i REMOTE, slippes tastaturet (tilbake til
LOKAL).

## 4. Bruk

Programmet starter i **LOKAL** modus — ingenting videresendes.

**Hold begge shift-tastene i et halvt sekund og slipp** for å veksle mellom
LOKAL og REMOTE. I REMOTE går alt — taster, touchpad, TrackPoint, mus — til
verten, og ingenting til den lokale kompositoren.

Shift+Shift er valgt fordi det er to rene modifiers: kombinasjonen produserer
ingen tegn og treffer ingen snarvei, verken lokalt eller på verten, så det
gjør ingenting at den lekker gjennom. Shift fungerer fortsatt som shift.

Selve byttet skjer på *slipp*, ikke når holdetiden er nådd — du får en
«klar»-melding når den er armert. Grunnen er at kompositoren må rekke å se
både trykk og slipp; bytter vi midt i et trykk, blir shift hengende lokalt.

Vil du ha noe annet, tar `--toggle` en hvilken som helst kombinasjon av
evdev-navn:

```fish
sudo ./btkbd.py --toggle KEY_LEFTCTRL+KEY_LEFTALT+KEY_LEFTSHIFT
sudo ./btkbd.py --toggle KEY_RIGHTALT+KEY_LEFTMETA
```

Hold deg til rene modifiers (`KEY_LEFTCTRL`, `KEY_LEFTSHIFT`, `KEY_LEFTALT`,
`KEY_LEFTMETA`, `KEY_RIGHTSHIFT`, `KEY_RIGHTALT`, `KEY_RIGHTMETA`). Bruker du
en vanlig tast, får både den lokale maskinen og verten den også — programmet advarer ved
oppstart. `KEY_CAPSLOCK` er teknisk mulig, men da slår caps lock seg på lokalt
hver gang du bytter.

Sikkerhetsnett:

- Overtakelsen skjer bare når ingen taster er nede, så kompositoren sitter aldri igjen
  med en «hengende» modifier. Holder du en annen tast når du slipper
  kombinasjonen, avbrytes byttet.
- Ved bytte tilbake sendes en tom rapport først, slik at ingen tast blir
  stående nede på verten.
- Faller Bluetooth-forbindelsen, slippes tastaturet automatisk.
- Ctrl-C eller `systemctl stop` slipper også alltid.
- Verste fall: SSH inn fra mobilen og `sudo pkill -f btkbd`.

## Mens den kjører

Kjører du interaktivt (ikke som tjeneste), tar btkbd-vinduet imot enkle
kommandoer i tillegg til status-linjene:

| Kommando | Effekt |
|---|---|
| `list` | vis parrede enheter |
| `pair [sek]` / `pair uten-kode [sek]` / `pair stopp` | paringsvindu, se punkt 3 |
| `connect <nr\|MAC>` | koble til - nummer fra `list`, eller en MAC direkte |
| `disconnect` | koble fra nåværende vert |
| `status` | vis modus (LOKAL/REMOTE) og hvem den er tilkoblet |
| `toggle` | bytt LOKAL/REMOTE uten å bruke tastekombinasjonen |
| `quit` | avslutt btkbd (samme som Ctrl-C) |

Kjører btkbd som tjeneste (ingen tty), er verken paringen, enhets-
velgeren eller kommandolinjen tilgjengelig - de krever et terminalvindu å
spørre i. Par først interaktivt, så kobler tjenesten til den huskede verten
automatisk med reconnect-logikken beskrevet i punkt 3.

## Tastaturlayout

Programmet sender HID-usage-koder, altså *posisjoner*, ikke tegn. Verten
bestemmer layouten. Har verten norsk layout, får du `ø æ å` der du
forventer. Har den amerikansk, får du `; ' [`. `KEY_102ND` (`<>|`-tasten ved
venstre shift) er med, så den fungerer også.

## Mediataster

Spill/pause, neste, forrige, stopp, demp og volum opp/ned sendes som
mediataster (HID Consumer Control), så de styrer musikk og volum på
verten i REMOTE. Krever at verten har paret med den nye
HID-beskrivelsen (se punkt 3).

Tastene må komme fram til btkbd som evdev-kodene `KEY_PLAYPAUSE`,
`KEY_NEXTSONG`, `KEY_PREVIOUSSONG`, `KEY_STOPCD`, `KEY_MUTE`, `KEY_VOLUMEUP`
og `KEY_VOLUMEDOWN`. Med keyd leser btkbd «keyd virtual keyboard», så det er
keyd-oppsettet som avgjør hva Fn-tastene blir. Sjekk med `--debug`: hver
mediatast skal gi en linje `mediatast -> ..`.

| Tast | Bit i rapporten |
|---|---|
| `KEY_PLAYPAUSE` | 0x01 |
| `KEY_NEXTSONG` | 0x02 |
| `KEY_PREVIOUSSONG` | 0x04 |
| `KEY_STOPCD` | 0x08 |
| `KEY_MUTE` | 0x10 |
| `KEY_VOLUMEUP` | 0x20 |
| `KEY_VOLUMEDOWN` | 0x40 |

## Statusfil (waybar)

Så lenge btkbd kjører, holder den `/run/btkbd/status.json` oppdatert med
modus, tilkoblingsstatus og navnet på den parrede enheten:

```json
{"mode": "remote", "connected": true, "peer": "AA:BB:CC:DD:EE:FF", "name": "Stasjonær"}
```

Filen skrives på nytt ved hver modus- eller tilkoblingsendring, og fjernes
når btkbd avsluttes - fraværet av filen betyr «kjører ikke». Det gjør det enkelt å vise
LOKAL/REMOTE i en statuslinje som waybar (f.eks. en `custom/btkbd`-modul
med et lite skript som følger filen).

## Nyttige flagg

| Flagg | Effekt |
|---|---|
| `--device /dev/input/event3` | bruk bare bestemte enheter (kan gjentas) |
| `--toggle KEY_LEFTCTRL+KEY_LEFTALT` | annen vekselkombinasjon |
| `--toggle-hold 1.0` | lengre hold før armering |
| `--touchpad-speed 18` | raskere touchpad |
| `--natural-scroll` | snu scrolleretningen |
| `--no-tap` | skru av tap-to-click |
| `--mouse-rate 200` | flere muserapporter per sekund |
| `--no-discoverable` | ikke åpne paringsvindu automatisk første gang |
| `--connect MAC` | koble til denne verten i stedet for den huskede |
| `--debug` | logg rapportene som faktisk sendes |
| `--selftest` | validerer rapportpakking uten Bluetooth |
| `--status` | vis vert/enhet-modus og avslutt (krever ikke root) |

## Som tjeneste

```fish
sudo ln -sf (realpath btkbd.py) /usr/local/bin/btkbd
sudo cp btkbd.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now btkbd
```

Med symlenken følger tjenesten koden i checkouten din. Har du tidligere *kopiert*
`btkbd.py` til `/usr/local/bin/btkbd`, erstatter `ln -sf` kopien.
Unit-fila er derimot en kopi: kopier den på nytt (og kjør
`daemon-reload`) når den endres — den nye har `StateDirectory=btkbd`, som
trengs for å huske verten.

Par interaktivt først (se punkt 3); tjenesten kobler så til den huskede verten.
Merk at du da mister statuslinjene i terminalen — `journalctl -fu btkbd`
viser dem.

## Feilsøking

**`UUID already registered`** eller **`PSM 17 er opptatt`** — input-pluginet
kjører fortsatt. Begge deler har samme årsak: pluginet eier både HID-UUID-en
og portene. Verifiser med:

```fish
./btkbd.py --status
```

Sier den `vert`, har ikke drop-in-fila slått inn. Kjør `sudo ./btkbd.py --setup` og
`sudo systemctl restart bluetooth`. Programmet sjekker dette selv ved
oppstart og kjører oppsettet automatisk (etter bekreftelse) hvis pluginet
fortsatt er aktivt — denne feilen dukker typisk bare opp i et race der
pluginet blir aktivert igjen *etter* at btkbd allerede har startet.

**Verten ser enheten, men som "ukjent"** — Class of Device er ikke satt.
Sjekk `Class` i `/etc/bluetooth/main.conf` og restart `bluetooth`.

**Paret, men ingen forbindelse** — mange verter (særlig Windows) kobler
ikke til av seg selv.
Bruk `--connect <MAC>`, eller klikk på enheten i vertens Bluetooth-liste.

**Verten finner ikke laptopen** — paringsvinduet er ikke åpent. Skriv `pair`
i btkbd-vinduet. `avviser forbindelse fra ... - ikke paret` i loggen betyr at
en vert prøvde å koble til uten å være paret.

**Forbindelsen faller etter noen sekunder** — verten fikk ikke svar på
control-kanalen. Kjør `sudo btmon` i et annet vindu og se hva som sendes rett
før nedkoblingen.

**Pekeren blir værende på laptopen** — sjekk at `sudo ./btkbd.py --list` viser
en linje av typen `touchpad`. Gjør den ikke det, brukes en enhet programmet
ikke kjenner igjen; opprett en issue med utskriften av
`sudo libinput list-devices | grep -A2 Kernel`. `--debug` viser rapportene som faktisk sendes.

**Musen henger etter** — Bluetooth Classic har rundt 7–10 ms latens i praksis.
Godt nok til å skrive og navigere, ikke godt nok til å sikte i skytespill.

## Windows

btkbd kjører ikke på Windows. **Bruk
[BleHid](https://github.com/abhishek-raj/windows-ble-hid) i stedet** — et eget
prosjekt (MIT) som gjør det samme som btkbd, men over Bluetooth Low Energy
(HID over GATT) med Windows sin innebygde Bluetooth-stakk. Ingen driver, ingen
dongle, ingen administratorrettigheter, og ingen programvare på mottakersiden.

Før du tar det i bruk:

- Bluetooth-brikken i Windows-laptopen må støtte LE peripheral-rollen. Sjekk med
  `BleHid.Cli.exe --diagnose` — står det `Peripheral role : False`, virker det ikke
  på den maskinen.
- Når verten er Windows: maskinen dukker opp *to* ganger i «Legg til enhet». Velg
  den som vises som PC, ikke lydenheten. Etter at BleHid er startet på nytt, må
  Windows-verten ofte fjerne enheten og pare på nytt.
- Mangler mediataster, og virker ikke i BIOS/UEFI (samme som btkbd). Linux som
  vert er ikke testet av prosjektet.

Se BleHid sin README for oppdatert status — dette er skrevet ut fra versjon 0.7.0
(november 2026).

Hvorfor ikke btkbd selv: Windows lar ikke programmer bruke de klassiske
Bluetooth-portene (L2CAP PSM 17/19) et tastatur trenger — Microsoft reserverer
dem for sin egen HID-stakk. Det ville krevd en egen kjernedriver.

### Alternativ: via WSL (eksperimentelt, ikke anbefalt)

> **Eksperimentelt, ikke verifisert.** btkbd kjører ikke direkte på Windows:
> Windows slipper ikke vanlige programmer til de L2CAP-portene et
> Bluetooth-tastatur bruker. Tanken her er å kjøre btkbd *inne i* WSL2, og
> låne laptopens Bluetooth-adapter dit med `usbipd-win`. Testen under finner ut
> om det i det hele tatt lar seg gjøre på din maskin, før det bygges noe for
> det.

To ting skiller WSL fra en vanlig Linux-laptop:

1. **Bluetooth-adapteren** er Windows sin. Den må festes til WSL med
   `usbipd-win`, og WSL-kjernen må ha Bluetooth-støtte.
2. **Tastaturet og touchpaden** er også Windows sine — btkbd i WSL ser dem
   ikke. Testen bruker derfor et *virtuelt* tastatur (`uinput`) for å bevise at
   Bluetooth-delen virker. En ekte løsning trenger i tillegg et lite
   Windows-program som fanger tastetrykk og sender dem inn til btkbd.

Mens adapteren er festet til WSL, **mister Windows Bluetooth** — hodetelefoner
o.l. på den laptopen virker ikke før du løsner den igjen (trinn 7).

Du trenger: Windows 10/11 med WSL2, administratorrettigheter, og en *annen*
datamaskin som vert (den du skal styre).

#### Trinn 1 — Windows: installer verktøyene

I PowerShell (som administrator):

```powershell
wsl --update
winget install --exact dorssel.usbipd-win
```

Har du ikke en WSL-distro fra før: `wsl --install archlinux` (eller Ubuntu).

#### Trinn 2 — WSL: har kjernen Bluetooth-støtte?

Dette er den viktigste sjekken. I WSL:

```bash
uname -r
zcat /proc/config.gz | grep -E '^CONFIG_(BT|BT_BREDR|BT_HCIBTUSB|INPUT_EVDEV|INPUT_UINPUT)='
```

Alle fem må stå med `=y` eller `=m`:

| Linje | Trengs til |
|---|---|
| `CONFIG_BT` | Bluetooth i det hele tatt |
| `CONFIG_BT_BREDR` | klassisk Bluetooth (det btkbd bruker) |
| `CONFIG_BT_HCIBTUSB` | USB-adapteren som festes fra Windows |
| `CONFIG_INPUT_EVDEV` | at btkbd kan lese inputenheter |
| `CONFIG_INPUT_UINPUT` | det virtuelle testtastaturet |

**Mangler noen av `BT`-linjene, stopp her** og noter `uname -r` og utskriften.
Da må WSL ha en egenbygd kjerne før resten gir mening — det er et eget,
større steg. Står de med `=m`, last modulene: `sudo modprobe btusb uinput`.

#### Trinn 3 — WSL: systemd og pakker

btkbd snakker med `bluetoothd` via D-Bus og trenger systemd. Sjekk at
`/etc/wsl.conf` inneholder:

```ini
[boot]
systemd=true
```

Har du endret den, kjør `wsl --shutdown` i PowerShell og åpne WSL på nytt.

Installer pakkene (Arch):

```bash
sudo pacman -S python-dbus python-gobject python-evdev bluez bluez-utils linux-firmware usbutils
```

(Ubuntu: `sudo apt install python3-dbus python3-gi python3-evdev bluez linux-firmware usbutils`.)
`linux-firmware` trengs fordi de fleste Intel- og Realtek-adaptere laster
firmware ved oppstart.

#### Trinn 4 — fest Bluetooth-adapteren til WSL

La et WSL-vindu stå åpent. I PowerShell (som administrator):

```powershell
usbipd list
```

Finn linjen med «Bluetooth» (f.eks. `Intel(R) Wireless Bluetooth(R)`), og
noter BUSID-en, f.eks. `2-10`:

```powershell
usbipd bind --busid 2-10
usbipd attach --wsl --busid 2-10
```

Sjekk i WSL:

```bash
lsusb                                          # adapteren skal stå her
sudo dmesg | grep -i -E 'bluetooth|btusb'      # se etter firmware-feil
sudo systemctl enable --now bluetooth
bluetoothctl show                              # skal vise «Controller …» og «Powered: yes»
```

**Viser ikke `bluetoothctl show` noen controller, stopp her** og noter
utskriften av alle fire kommandoene.

#### Trinn 5 — WSL: start btkbd

Klon eller kopier repoet inn i WSL-hjemmemappa (ikke under `/mnt/c` — der
blir rettighetene feil), og kjør oppsettet som på Linux:

```bash
git clone https://github.com/krola1/btkbd.git ~/btkbd
cd ~/btkbd
sudo ./btkbd.py --setup
```

Lagre dette som `~/testtastatur.py` — et virtuelt tastatur som slår på
REMOTE (Shift+Shift), skriver `hei fra wsl` og slår av igjen:

```python
#!/usr/bin/env python3
# Virtuelt tastatur for WSL-testen: btkbd ser ikke Windows-tastaturet,
# så dette later som et tastatur btkbd kan sende videre.
import time
from evdev import UInput, ecodes as e

TEKST = "hei fra wsl"
TASTER = {c: getattr(e, f"KEY_{c.upper()}") for c in set(TEKST) if c != " "}
TASTER[" "] = e.KEY_SPACE
alle = set(TASTER.values()) | {e.KEY_A, e.KEY_Z, e.KEY_ENTER,
                               e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}
ui = UInput({e.EV_KEY: sorted(alle)}, name="wsl-testtastatur")


def trykk(*koder, hold=0.05):
    for k in koder:
        ui.write(e.EV_KEY, k, 1)
    ui.syn()
    time.sleep(hold)
    for k in koder:
        ui.write(e.EV_KEY, k, 0)
    ui.syn()
    time.sleep(0.05)


print("Virtuelt tastatur klart. Start btkbd i et annet vindu og koble til verten.")
input("Trykk Enter her for å sende teksten ... ")
trykk(e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT, hold=0.8)   # til REMOTE
time.sleep(1)
for c in TEKST:
    trykk(TASTER[c])
trykk(e.KEY_ENTER)
time.sleep(1)
trykk(e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT, hold=0.8)   # tilbake til LOKAL
input("Ferdig. Enter avslutter.")
ui.close()
```

Bruk to WSL-vinduer. Det virtuelle tastaturet må finnes *før* btkbd starter:

```bash
# vindu 1
sudo python3 ~/testtastatur.py

# vindu 2
cd ~/btkbd
sudo ./btkbd.py --list                 # skal vise wsl-testtastatur som keyboard
sudo ./btkbd.py --name "Windows-laptop"
```

#### Trinn 6 — par og send

1. På verten: legg til en Bluetooth-enhet og velg «Windows-laptop» (som i
   [3. Par med en vert](#3-par-med-en-vert)). Godkjenn med `j` i vindu 2.
2. Åpne et tekstfelt på verten (f.eks. Notisblokk).
3. Trykk Enter i vindu 1.

**Vellykket:** `hei fra wsl` dukker opp på verten, og vindu 2 viser
`REMOTE` og så `LOKAL`. Da virker Bluetooth-delen i WSL, og det som gjenstår
er Windows-programmet som sender ekte tastetrykk.

#### Trinn 7 — gi Bluetooth tilbake til Windows

I PowerShell:

```powershell
usbipd detach --busid 2-10
usbipd unbind --busid 2-10      # valgfritt: slutter å dele adapteren helt
```

#### Hva resultatet betyr

| Stoppet ved | Betyr | Neste steg |
|---|---|---|
| Trinn 2 (kjernen mangler BT) | Standardkjernen i WSL holder ikke | Bygge egen WSL-kjerne, eller dongle-løsning |
| Trinn 4 (ingen controller) | Adapteren lar seg ikke feste, eller mangler firmware | Se `dmesg`; ev. dongle-løsning |
| Trinn 5 (btkbd starter ikke) | Feilmeldingen fra btkbd sier hvorfor | Ta med feilmeldingen |
| Trinn 6 (paret, men ingen tekst) | Paring virker, HID-trafikken ikke | Kjør med `--debug` og `sudo btmon` |
| Vellykket | Veien via WSL er farbar | Bygge Windows-delen for ekte tastetrykk |
