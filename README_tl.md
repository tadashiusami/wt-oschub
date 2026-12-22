# WebTransport OSC Hub

Isang mababa ang latency na sistema ng OSC relay para sa mga performer ng SuperCollider at mga tagapakinig sa browser gamit ang WebTransport (HTTP/3).

## Mga Katangian

- **Hybrid na Imprastraktura**: Nagre-relay ng data sa pamamagitan ng browser na sumusuporta sa WebTransport, gamit ang Node.js bridge para isama ang SuperCollider environment ng bawat kalahok.
- **Python CLI Bridge**: Ang `local.py` ay nagbibigay ng parehong koneksyon tulad ng bridge.js + browser sa isang Python script — hindi kailangan ng browser.
- **Hybrid na Transportasyon**: Awtomatikong nagpapalit sa pagitan ng Datagram (para sa mabilis na performance data) at Stream (para sa maaasahang paglipat ng SynthDef/Buffer).
- **Paghihiwalay ng Session**: Sinusuportahan ang maraming independyenteng session gamit ang mga Session ID.
- **Mga Abiso sa Pagsali/Pag-alis**: Nagbo-broadcast ang Hub ng `/hub/join <name>` at `/hub/leave <name>` kapag ang mga kalahok ay pumapasok o umaalis sa session.
- **No-Rewrite Mode**: Ang flag na `--no-rewrite` ay nagpapasa ng mga OSC frame nang verbatim nang hindi nirewrite ang address.
- **Suporta sa Tagapakinig ng SuperSonic**: Maaaring magpadala ang mga performer ng mga utos ng scsynth sa mga tagapakinig sa browser na nagpapatakbo ng SuperSonic (scsynth sa loob ng browser). Niro-route ito ng Hub sa nakalaang daan para sa tagapakinig, iniimbak ang mga SynthDef, at inuulit ang mga ito para sa mga huling sumaling tagapakinig.

## Arkitektura ng Sistema

| Bahagi | Paglalarawan |
|--------|-------------|
| **Hub Server** (`wt_oschub.py`) | Python server (aioquic) na nagre-relay ng OSC sa pagitan ng mga kliyente. Namamahala ng mga role na performer/tagapakinig, at nag-iimbak ng mga SynthDef para maulit. |
| **Python Bridge** (`local.py`) | Python CLI bridge — direktang kumokonekta ng SC sa Hub (hindi kailangan ng browser) |
| **Performer Web Client** (`index.html`) | Browser-based na transportasyon na kumokonekta sa Hub bilang performer |
| **Local Bridge** (`bridge.js`) | Node.js bridge na nag-uugnay ng SuperCollider (UDP) at Web Client (WebSocket) |
| **Pahina ng Tagapakinig** (`listener.html`) | Kumokonekta sa Hub bilang tagapakinig, nagpapatakbo ng SuperSonic, at tinutugtog ang natanggap na mga utos ng scsynth. Hindi kailangan ng bridge.js. |

## Mga Role: Performer at Tagapakinig

Tinutukoy ng Hub ang dalawang role sa pamamagitan ng query parameter na `role=`:

| Role | URL parameter | Makapagpapadala | Makatatanggap | Kailangan ng bridge.js |
|------|---------------|-----------------|---------------|------------------------|
| Performer | `role=performer` (default) | Oo | Oo (mula sa ibang performer) | Oo |
| Tagapakinig | `role=listener` | Hindi (itinatapon) | Oo (mula sa mga performer, sa pamamagitan ng stream) | Hindi |

## Demo

Ang pampublikong demo Hub ay available sa `connect.oschub.asia` (port `8443`). Tandaan na ang server na ito ay maaaring hindi laging accessible.

- **Web Client**: Buksan ang [https://connect.oschub.asia/](https://connect.oschub.asia/) sa isang browser na sumusuporta sa WebTransport
- **Python CLI Bridge**: `python local.py connect.oschub.asia --session your-session`

## Mga Kinakailangan

### Para sa mga Operator ng Hub
- Python 3.10+
- Pampublikong server na may nakapirming IP/Domain
- Wastong TLS certificate (hal. Let's Encrypt)

### Para sa mga Performer
- SuperCollider (anumang kapaligiran na gumagamit ng scsynth bilang audio engine)
- **Opsyon A — Python CLI Bridge** (`local.py`): Python 3.10+ at `pip install aioquic`
- **Opsyon B — Browser + Node.js Bridge**: Node.js (para sa `bridge.js`) at browser na may suporta sa WebTransport: Chrome 97+, Edge 98+, Firefox 115+, Opera 83+

### Para sa mga Tagapakinig
- Browser na may suporta sa WebTransport
  - Chrome 97+, Edge 98+, Firefox 115+, Opera 83+
  - **Safari**: Available ang WebTransport nang walang flag sa iOS/macOS 26.4 (Marso 2026) o mas bago
- SuperSonic (naka-load sa `listener.html` — walang kailangang i-install)

> **Tala para sa iOS:** Humihinto ang tunog kapag nag-lock ang screen o napunta sa background ang app. Panatilihing bukas ang screen habang may pagtatanghal.

## Istraktura ng Repository

```
.
├── server/
│   └── wt_oschub.py       # Hub relay server
├── bridge-local/
│   └── bridge.js          # Lokal na UDP-WebSocket bridge (Opsyon B, para sa performer lamang)
├── client-web/
│   ├── index.html         # Web client ng performer (Opsyon B)
│   └── listener.html      # Pahina ng tagapakinig (SuperSonic, hindi kailangan ng bridge.js)
├── local.py               # Python CLI bridge (Opsyon A — hindi kailangan ng browser)
├── .gitignore
├── LICENSE                # GNU GPL v3
└── README.md
```

## Setup at Pagpapatakbo

### A. Para sa Operator ng Hub

I-deploy ang `wt_oschub.py` sa isang pampublikong server:

```bash
cd server
pip install aioquic
python wt_oschub.py --cert /path/to/fullchain.pem --key /path/to/privkey.pem
```

Karagdagang mga opsyon (lahat ay opsyonal):

| Opsyon | Default | Paglalarawan |
|--------|---------|-------------|
| `--port` | 8443 | Port na pinakikinggan ng hub |
| `--no-rewrite` | — | I-disable ang OSC address rewriting (ipasa nang verbatim ang mga frame) |
| `--max-msg-size` | 65536 | Max na laki ng OSC mensahe sa bytes bawat mensahe |
| `--rate-limit` | 200 | Max na mensahe bawat segundo bawat kliyente |
| `--log-level` | INFO | Log level: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `--performer-keys` | `performer_keys.json` katabi ng `wt_oschub.py` | JSON file ng mga performer key bawat session (ginagamit lang kung mayroon; binabasa muli kapag nagbago) |

#### Mga Performer Key (opsyonal)

Nakasulat ang Session ID sa source ng `listener.html`, kaya mababasa ito ng sinumang magbukas ng pahina ng tagapakinig. Para hindi sila makasali bilang performer, bigyan ng performer key ang session: gumawa ng `performer_keys.json` katabi ng `wt_oschub.py` (o ituro ang `--performer-keys` sa ibang file).

```json
{
  "your-session-id": "a-long-random-key"
}
```

- Ang mga performer na sumasali sa session na nakalista ay dapat magpadala ng tugmang key (ang field na **Performer Key** sa `index.html`, o `--key` sa `local.py`). Kung hindi, sasagot ang Hub ng HTTP 403 at walang ire-relay mula sa koneksyong iyon.
- Hindi kailangan ng key ang mga tagapakinig. Ang mga session na wala sa file ay bukas pa rin tulad ng dati.
- Binabasa muli ang file tuwing nagbabago ito, kaya walang restart na kailangan sa pagdagdag o pagpalit ng key. Kung hindi na mabasa ang file dahil sa maling edit, patuloy na gagamitin ng Hub ang dating mga key at magtatala ng error.
- Gumawa ng key gamit ang hal. `openssl rand -hex 16`. Panatilihing pribado ang file (`chmod 600`) at ibigay ang bawat key sa mga performer lamang ng session na iyon.

Pagkatapos ay i-host ang `index.html` sa HTTPS-enabled na web server.

> **Tandaan:** Ang port ng Hub ay default na `8443` at maaaring baguhin gamit ang `--port`. Ang Web Client ay mayroon na ngayong **Hub Port** na input field (default: `8443`) — i-update ito para tumugma sa `--port` kung binago. Hindi na kailangang i-edit ang `index.html`. Ang hostname ng Hub server ay awtomatikong kinukuha mula sa `window.location.hostname` — hindi kailangan ng manuwal na pagpasok ng URL hangga't ang Web server at Hub server ay nasa parehong makina. Kung nasa magkahiwalay na makina, i-edit ang `baseUrl` sa `index.html` nang direkta.

Kung ang server ay nagpapatakbo ng Linux, maaaring gamitin ang systemd para pamahalaan ang `wt_oschub.py` bilang isang serbisyo at mag-iskedyul ng araw-araw na pag-restart. Gumawa ng dalawang file na ito:

`/etc/systemd/system/wt-oschub.service`:
```ini
[Unit]
Description=WebTransport OSC Hub
After=network.target

[Service]
WorkingDirectory=/path/to/server
ExecStart=/usr/bin/python3 /path/to/wt_oschub.py --cert /path/to/fullchain.pem --key /path/to/privkey.pem
Restart=on-failure
User=nobody

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/wt-oschub.timer`:
```ini
[Unit]
Description=Daily restart of WebTransport OSC Hub

[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Pagkatapos ay i-enable at simulan ang pareho:
```bash
systemctl daemon-reload
systemctl enable --now wt-oschub.service
systemctl enable --now wt-oschub.timer
```

> **Tandaan:** I-adjust ang oras ng `OnCalendar` at ang Python path (`which python3`) para tumugma sa iyong kapaligiran.

### B. Para sa Session Manager

Ibahagi ang URL ng Web Client (`index.html`) at isang natatanging Session ID sa mga performer.  
Para sa mga tagapakinig, isulat ang host/port ng Hub at ang parehong Session ID sa `CONFIG` block sa simula ng script ng `listener.html` bago ito i-serve, at pagkatapos ay ibahagi lamang ang URL ng pahina — walang kailangang i-type ang mga tagapakinig. (Para magamit ang isang file sa maraming session, ino-override ng `?id=`, `?host=` at `?port=` sa URL ang `CONFIG`.)  
Ang mga Session ID ay hindi dapat lumampas sa 64 na karakter.

Kung may performer key ang Hub para sa session (tingnan ang *Mga Performer Key* sa seksyon A), ibigay ito sa mga performer lamang — huwag itong ilagay sa `listener.html`.

### C. Para sa mga Performer

#### 1. Setup ng SuperCollider

I-download at i-install ang SuperCollider mula sa [supercollider.github.io](https://supercollider.github.io) kung wala pa. Ilunsad ang SuperCollider at i-boot ang server.

Ang mga mensaheng na-relay mula sa hub ay darating na may OSC address na na-rewrite sa `/remote/<sender_name>/<original_address>` (hal. `/remote/alice/s_new`). Pinapahintulutan nito ang mga tatanggap na malaman kung sino ang nagpadala ng bawat mensahe at hawakan ito nang malinaw sa pamamagitan ng `OSCdef`.

Ang pinakasimpleng setup ay `thisProcess.addOSCRecvFunc` na tumatanggap ng lahat ng remote na mensahe, kumukuha ng orihinal na address, at ipinapasa ang mga ito sa scsynth. Hindi maaaring gamitin ang `OSCdef` dito dahil ito ay tugma sa mga OSC address sa pamamagitan ng eksaktong string — ang `/remote` ay hindi tutugma sa `/remote/alice/s_new`. I-store ang function sa isang variable para maalis ito mamaya kung kinakailangan.

Ang receive port (`57120`) ay tahasang nifi-filter upang maiwasan ang mga salungatan sa iba pang OSC application na nagbabahagi ng parehong sclang instance — halimbawa, ang SuperDirt ay nagrerehistro ng sarili nitong mga handler at maaaring makagambala kung hindi na-filter. Ang sender port ay hindi nifi-filter dahil gumagamit ang `local.py` ng dinamikong itinalagay na UDP port.

Ang mga mensaheng `/ping` ay hinahawakan ng hub at ibinabalik sa nagpadala bilang `/ping/reply` — hindi ito ibino-broadcast sa ibang mga kalahok. Ang relay handler sa ibaba ay hindi na kailangang i-exclude ang `/ping` nang malinaw.

```supercollider
// Store in a variable so it can be removed with thisProcess.removeOSCRecvFunc(~remoteFunc)
~remoteFunc = {|msg, time, addr, recvPort|
    if((addr.ip == "127.0.0.1") && (recvPort == 57120), {
        if(msg[0].asString.beginsWith("/remote/"), {
            var parts = msg[0].asString.split($/).reject({|s| s.isEmpty});
            var cmd = ("/" ++ parts[2..].join("/")).asSymbol;
            var delta = time - thisThread.seconds;
            if(delta > 0, {
                s.sendBundle(delta, [cmd] ++ msg[1..]);
            }, {
                s.sendMsg(cmd, *msg[1..]);
            });
        });
    });
};

thisProcess.addOSCRecvFunc(~remoteFunc);
```

Para alisin ang handler:

```supercollider
thisProcess.removeOSCRecvFunc(~remoteFunc);
```

Para hawakan nang piling-pili ang mga mensahe mula sa isang partikular na nagpadala o utos, suriin ang `parts[1]` (pangalan ng nagpadala) o `cmd` sa loob ng handler:

```supercollider
~remoteFunc = {|msg, time, addr, recvPort|
    if((addr.ip == "127.0.0.1") && (recvPort == 57120), {
        if(msg[0].asString.beginsWith("/remote/"), {
            var parts = msg[0].asString.split($/).reject({|s| s.isEmpty});
            var senderName = parts[1];
            var cmd = ("/" ++ parts[2..].join("/")).asSymbol;
            // example: log sender and command
            (senderName ++ " -> " ++ cmd).postln;
            var delta = time - thisThread.seconds;
            if(delta > 0, {
                s.sendBundle(delta, [cmd] ++ msg[1..]);
            }, {
                s.sendMsg(cmd, *msg[1..]);
            });
        });
    });
};
```

> **Tandaan:** Ang mga OSC Bundle ay ganap na sinusuportahan. Ang hub ay nag-a-parse ng bawat Bundle nang recursive, isinusulat muli ang address ng bawat nakalamang mensahe sa `/remote/<sender_name>/<original_address>`, at pinapanatili ang timetag. Kapag ang isang nagpadala ay gumagamit ng `sendBundle(delta, ...)`, ang sclang sa receiving end ay i-unpack ang Bundle at ipapasa ang timetag bilang argument na `time`. Ang handler sa itaas ay humahawak na nito sa pamamagitan ng `time - thisThread.seconds` — hindi na kailangan ng karagdagang setup. Dahil ang panloob na orasan ng bawat kalahok (`thisThread.seconds`) ay independyente, ang ilang drift ay hindi maiiwasan. Ang paggamit ng sapat na malaking delta (hal. 5 segundo) ay tumutulong na masipsip ang network latency at pagkakaiba ng orasan.

**Mga abiso ng sistema ng hub:** Nagpapadala ang hub ng dalawang mensaheng OSC na direktang (hindi nirewrite ang address) ipinapadala sa lahat ng kalahok:

- `/hub/join <name>` — ipinadala kapag ang isang bagong kalahok ay sumali sa session
- `/hub/leave <name>` — ipinadala kapag ang isang kalahok ay umalis sa session

```supercollider
OSCdef(\hubJoin,  { |msg| ("→ " ++ msg[1] ++ " sumali").postln }, '/hub/join');
OSCdef(\hubLeave, { |msg| ("← " ++ msg[1] ++ " umalis").postln  }, '/hub/leave');
```

Maaari ka ring gumamit ng iba pang SC-compatible na kapaligiran. Katumbas na setup code para sa Python (Supriya) at Clojure (Overtone):

**Python (Supriya):**

```python
import threading
from pythonosc import dispatcher, osc_server
from pythonosc.udp_client import SimpleUDPClient

# Target: ang lokal na Node.js bridge
bridge = SimpleUDPClient("127.0.0.1", 57121)

# Tumatanggap ng /remote/* mensahe at irinerelay ang orihinal na utos sa scsynth
def relay(address, *args):
    parts = address.lstrip("/").split("/")
    # parts = ['remote', 'alice', 's_new', ...]
    if len(parts) >= 3 and parts[0] == "remote":
        cmd = "/" + "/".join(parts[2:])
        bridge.send_message(cmd, list(args))

disp = dispatcher.Dispatcher()
disp.map("/remote/*", relay)

receiver = osc_server.ThreadingOSCUDPServer(("127.0.0.1", 57120), disp)
threading.Thread(target=receiver.serve_forever, daemon=True).start()
```

**Clojure (Overtone):**

```clojure
(ns my-session
  (:use overtone.live
        overtone.osc
        overtone.sc.machinery.synthdef))

;; Target: ang lokal na Node.js bridge
(def bridge (osc-client "127.0.0.1" 57121))

;; Tumatanggap ng /remote/* mensahe at irinerelay ang orihinal na utos sa scsynth
(def receiver (osc-server 57120))
(osc-handle receiver "/remote/*"
  (fn [msg]
    (let [parts (clojure.string/split (:path msg) #"/")
          cmd (str "/" (clojure.string/join "/" (drop 3 parts)))]
      (apply snd cmd (:args msg)))))
```

#### 2. Setup ng Lokal na Bridge

```bash
cd bridge-local
npm install ws
node bridge.js
```

Mga opsyon (lahat ay opsyonal, mga default na value ay ipinapakita):

| Opsyon | Default | Paglalarawan |
|--------|---------|-------------|
| `--sc-port` | 57120 | Port kung saan tumatanggap ng OSC ang SC/sclang |
| `--osc-port` | 57121 | Lokal na UDP port na pinakikinggan ng bridge para sa OSC mula sa SC |
| `--ws-port` | 8080 | WebSocket port na inilalantad ng bridge sa browser |

#### Alternatibo: Python CLI Bridge (local.py)

Pinapalitan ng `local.py` ang parehong bridge.js at index.html sa isang Python script. Hindi kailangan ng browser o Node.js.

```bash
pip install aioquic
python local.py your-hub-server.com --session my-session
```

Mga opsyon:

| Opsyon | Default | Paglalarawan |
|--------|---------|-------------|
| `server` | *(kinakailangan)* | Hostname ng hub server |
| `--port` | 8443 | Port ng hub server |
| `--sc-port` | 57120 | Port na tinatanggap ng SC |
| `--osc-port` | 57121 | Lokal na port na tinatanggap ng OSC |
| `--session` | *(tinanong)* | ID ng session na sasalihan |
| `--name` | *(opsyonal)* | Iyong display name |
| `--key` | *(opsyonal)* | Performer key, kung protektado ang session |
| `--insecure` | — | I-disable ang TLS certificate verification (para sa self-signed na certificate) |

Sa koneksyon, ipinapakita ng console ang iyong itinalaging pangalan at ID. Ang OSC routing (datagram kumpara sa stream) ay sumusunod sa parehong mga patakaran tulad ng browser client. Kung bumaba ang koneksyon, awtomatikong muling kokonekta ang bridge na may exponential backoff (1s → 30s).

> **Tandaan:** Kapag gumagamit ng `local.py`, magpadala ng OSC sa port 57121 (ang `--osc-port`) sa halip na gamitin ang browser. Itakda ang `~bridge = NetAddr("127.0.0.1", 57121)` sa SC tulad ng gagawin mo sa bridge.js.

#### 3. Koneksyon sa Web

Buksan ang URL ng Web Client sa isang browser na sumusuporta sa WebTransport. Ilagay ang Session ID (hindi dapat lumampas sa 64 na karakter), opsyonal ang display name (hindi dapat maglaman ng `/` o lumampas sa 64 na karakter), ang Hub Port (default: `8443`, dapat tumugma sa `--port`), at ang Bridge Port (default: `8080`, dapat tumugma sa `--ws-port`). Pagkatapos ay i-click ang **Connect All**. Ang iyong Client ID at display name ay ipapakita kapag nakakonekta na. Kung bumaba ang koneksyon, ang kliyente ay awtomatikong muling kokonekta na may exponential backoff (1s → 30s). Kung binigyan ka ng organizer ng Performer Key, ilagay rin ito. Hindi sinasabi ng browser kung bakit tinanggihan ng Hub ang koneksyon, kaya ang nawawala o maling key ay lalabas lamang bilang "Opening handshake failed."

#### 4. Pagpapadala ng OSC Message sa Ibang Performer

Ang mga OSC mensaheng ipinadala sa `~bridge` nang **walang** prefix na `/listen/` ay ire-relay sa scsynth ng lahat ng ibang performer.

> **Pagtatalaga ng Node ID:** Sa pagkonekta, binibigyan ng Hub ang bawat performer ng hanay ng node ID ayon sa pagkakasunod ng koneksyon (ika-1: 10000–19999, ika-2: 20000–29999, …). Ipinapadala ang hanay sa mensaheng `/welcome` bilang ika-3 at ika-4 na argumento. Manatili sa iyong itinalagang hanay upang maiwasan ang conflict.

```supercollider
// Target: ang lokal na Node.js bridge
~bridge = NetAddr("127.0.0.1", 57121);

// Tukuyin at ipadala ang SynthDef
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});

~bridge.sendMsg(\d_recv, ~def.asBytes);

// Maghintay ng sandali para ma-load ng lahat ng kalahok ang SynthDef, pagkatapos ay mag-trigger ng nota
~bridge.sendMsg(\s_new, \sine, 11000, 0, 1, \freq, 432);

// Baguhin ang halaga ng parameter
~bridge.sendMsg(\n_set, 11000, \freq, 648);

// I-free ang node
~bridge.sendMsg(\n_free, 11000);
```

Katumbas na sending code para sa Python (Supriya) at Clojure (Overtone):

**Python (Supriya):**

```python
# Tukuyin ang SynthDef at i-compile sa bytes
@synthdef()
def sine_synth(freq=440, amp=0.2):
    sig = SinOsc.ar(frequency=freq) * amp
    Out.ar(bus=0, source=Pan2.ar(sig))

bridge.send_message("/d_recv", [sine_synth.compile()])

# Maghintay ng sandali para ma-load ng lahat ng kalahok ang SynthDef, pagkatapos ay mag-trigger ng nota
bridge.send_message("/s_new", ["sine-synth", 11000, 0, 1, "freq", 432])

# Baguhin ang halaga ng parameter
bridge.send_message("/n_set", [11000, "freq", 648])

# I-free ang node
bridge.send_message("/n_free", [11000])
```

**Clojure (Overtone):**

```clojure
;; Tukuyin ang SynthDef
(defsynth sine-synth [freq 440 amp 0.2]
  (out 0 (pan2 (* amp (sin-osc freq)))))

(osc-send bridge "/d_recv" (synthdef-bytes (:sdef sine-synth)))

;; Maghintay ng sandali para ma-load ng lahat ng kalahok ang SynthDef, pagkatapos ay mag-trigger ng nota
(osc-send bridge "/s_new" "sine-synth" 11000 0 1 "freq" 432)

;; Baguhin ang halaga ng parameter
(osc-send bridge "/n_set" 11000 "freq" 648)

;; I-free ang node
(osc-send bridge "/n_free" 11000)
```

> **Tandaan:** Ang `synthdef-bytes` ay ibinibigay ng `overtone.sc.machinery.synthdef` at nagse-serialize ng SynthDef sa binary format na inaasahan ng scsynth.

#### 5. Pagsukat ng Latency (/ping)

Ang sinumang kalahok ay maaaring sukatin ang round-trip latency sa pamamagitan ng pagpapadala ng mensaheng `/ping` na may timestamp. Inuulit ito ng hub pabalik bilang `/ping/reply` na may lahat ng argument na napanatili. Tandaan na ang `local.py` ay nagpapadala ng no-argument `/ping` keepalive tuwing 20 segundo — i-filter sa pamamagitan ng pagsuri ng `msg.size > 1`:

```supercollider
// Patuloy na sukatin ang latency at i-update ang ~latency bawat 2 segundo
~pingTimes = Array.newClear(10);
~pingIndex = 0;

OSCdef(\pingReply, { |msg|
    if(msg.size > 1, {  // balewalain ang keepalive ping (walang timestamp arg)
        var rtt = Date.getDate.rawSeconds - msg[1].asFloat;
        var latency = rtt / 2;
        ~pingTimes[~pingIndex % 10] = latency;
        ~pingIndex = ~pingIndex + 1;
        if(~pingIndex >= 10) {
            var valid = ~pingTimes.select({ |v| v.notNil });
            ~latency = valid.maxItem * 1.5;  // pinakamasamang kaso × 1.5 safety margin
            ("latency updated: " ++ ~latency.round(0.001) ++ "s").postln;
        };
    });
}, '/ping/reply');

~pingRoutine = Routine({
    loop {
        ~bridge.sendMsg('/ping', Date.getDate.rawSeconds);
        2.wait;
    };
}).play(SystemClock);

// Ihinto ang pag-ping:
// ~pingRoutine.stop;
```

#### 6. Pagpapadala ng OSC sa mga Tagapakinig ng SuperSonic

Lagyan ng prefix na `/listen/` ang anumang OSC address para i-route ito sa mga tagapakinig sa browser na nagpapatakbo ng SuperSonic. Tinatanggal ng Hub ang prefix bago ipasa, kaya ang natatanggap ng mga tagapakinig ay ang orihinal na utos ng scsynth.

```supercollider
~bridge = NetAddr("127.0.0.1", 57121);

// Ipadala ang SynthDef sa mga tagapakinig (iniimbak ng Hub at inuulit para sa mga huling sumali)
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});
~bridge.sendMsg('/listen/d_recv', ~def.asBytes);

// Magpatunog ng nota (gamitin ang iyong itinalagang hanay ng node ID, hal. 10001–19999 para sa ika-1 performer)
~bridge.sendMsg('/listen/s_new', \sine, 10001, 0, 1, \freq, 432);

// Baguhin ang parameter
~bridge.sendMsg('/listen/n_set', 10001, \freq, 648);

// I-free ang node
~bridge.sendMsg('/listen/n_free', 10001);
```

**Ano ang ginagawa ng Hub sa mga mensaheng `/listen/`:**

| Prefix ng address | Aksyon ng Hub |
|------|------|
| `/listen/d_recv` | Tinatanggal ang prefix, ipinapasa sa mga tagapakinig sa framed stream, at **iniimbak** para maulit sa mga huling sumali |
| `/listen/g_new`, `/listen/g_freeAll` | Tinatanggal ang prefix, ipinapasa, at **iniimbak** sa init set para maulit sa mga huling sumali |
| `/listen/s_new`, `/listen/n_set`, atbp. | Tinatanggal ang prefix, ipinapasa sa mga tagapakinig lamang. Hindi iniimbak. |

> **Tala sa timetag:** May kanya-kanyang orasan ang browser ng tagapakinig at ang makina ng performer. Para sa mga bundle na sensitibo sa timetag, (a) ipadala nang walang timetag at tanggapin ang maliit na paglihis sa timing, o (b) magdagdag ng 0.2–0.5 s na palugit at tiyaking naka-sync sa NTP ang mga makina.

### D. Para sa mga Tagapakinig

1. Buksan ang `listener.html` sa isang browser na sumusuporta sa WebTransport.
2. Naitakda na ng organizer ang address ng Hub at ang Session ID, kaya walang kailangang ilagay.
3. I-click ang **Makinig** (Listen). Dito tinatawag ang `sonic.init()` — kailangan ng aksyon ng user para sa audio ng browser.
4. Kumokonekta ang pahina bilang `role=listener`, tumatanggap ng OSC sa WebTransport stream, at ipinapasa ang bawat mensahe sa `sonic.sendOSC()`.

Sumusunod ang teksto ng pahina sa locale ng browser (en, ja, zh, ko, id, th, tl, vi); sa ibang locale, Ingles ang ipapakita.

> **Stream framing:** May 4-byte big-endian na length prefix ang lahat ng mensahe sa mga tagapakinig. Awtomatiko itong pina-parse ng `listener.html`. Kung gagawa ng sariling pahina ng tagapakinig, alisin ang unang 4 na byte para makuha ang raw na OSC bytes na ipapasa sa SuperSonic.

## Mga Teknikal na Tala

### Routing ng Traffic

**Daan ng Performer → Performer** (walang prefix na `/listen/`):

Ang mga mensahe ay niro-route sa **WebTransport Stream** kung:
- Ang mensahe ay isang **OSC Bundle** (palaging ipinapadala sa pamamagitan ng Stream para sa maaasahang paghahatid ng timetag)
- Ang OSC address ay nagsisimula sa `/d_` (SynthDef), `/b_` (Buffer), o `/sy` (Sync — para sa maaasahang paghahatid ng async command synchronization)
- Ang laki ng data ay lumalagpas sa 1000 bytes

Kung hindi, ang **Datagram** ay ginagamit para sa pinakamababang latency.

**Daan ng Performer → Tagapakinig** (prefix na `/listen/`):

Gumagamit ang lahat ng mensahe ng **WebTransport Stream** na may 4-byte big-endian na length prefix. Hindi gumagamit ng datagram para sa mga tagapakinig dahil maaaring ilang kilobyte ang SynthDef, at ang paghahalo ng stream at datagram ay maaaring magpadating sa `/d_recv` at `/s_new` nang wala sa ayos, na magdudulot ng "SynthDef not found" sa SuperSonic.

### Pag-synchronize ng Async Command

Ang scsynth ay nagpoproseso ng maraming utos nang asynchronously — kabilang ang `/d_recv` (pag-load ng SynthDef), `/b_alloc` (paglaan ng buffer), at `/b_gen` (pagbuo ng buffer). Ang simpleng `/sync` mula sa nagpadala ay nagkukumpirma lamang na ang **sariling scsynth ng nagpadala** ay natapos sa pagproseso ng queue nito — hindi na handa ang lahat ng remote na kalahok.

Ang `/sync` ay maaaring ilapat nang pantay sa anumang kombinasyon ng async na utos. Halimbawa, para matiyak na na-load ng lahat ng kalahok ang SynthDef at napunan ang buffer bago magsimula ang playback:

```supercollider
~bridge.sendMsg(\d_recv, ~def.asBytes);       // async: mag-load ng SynthDef
~bridge.sendMsg(\b_alloc, 0, 1024, 1);        // async: maglaan ng buffer (1024 frame)
~bridge.sendMsg(\b_gen, 0, \sine1, 0, 1.0/1, 1.0/2, 1.0/3, 1.0/4, 1.0/5, 1.0/6);  // async: punuin ng additive sine partial
~bridge.sendMsg(\sync, 5678);                 // hintayin ang lahat ng nasa itaas
```

Ang mas matibay na diskarte ay posible gamit ang `/who` at mga client ID. Ang proseso ay ganito:

1. Ang bawat kalahok ay nagpapatakbo ng setup code sa ibaba bago magsimula ang session. Kapag dumating ang `/sync`, ipinoproseso ito sa sarili nilang scsynth at bino-broadcast ang `/synced` pabalik sa pamamagitan ng hub kapag kinumpirma ng kanilang scsynth na kumpleto ang queue. Ginagamit ang `thisProcess.addOSCRecvFunc` dito sa parehong dahilan tulad ng pangkalahatang relay handler — hindi maaasahan ang `OSCdef` na mag-filter ayon sa port.
2. Ang nagpadala ay nagta-query ng `/who` para malaman ang bilang ng kalahok, pagkatapos ay nagpapadala ng mga async na utos na sinusundan ng `/sync`.
3. Ang nagpadala ay binibilang ang mga papasok na tugon ng `/synced` at nagpapatuloy lamang kapag sumagot ang lahat ng kalahok.

**Setup ng kalahok (patakbuhin bago magsimula ang session, sclang):**

```supercollider
// Kapag dumating ang /remote/*/sync mula sa hub, ipasa sa lokal na scsynth
// at i-broadcast ang /synced pabalik sa pamamagitan ng hub kapag kumpleto ang queue.
OSCdef(\forwardSync, {|msg|
    var parts = msg[0].asString.split($/).reject({|s| s.isEmpty});
    if((parts.size >= 3) && (parts[2] == 'sync'), {
        var syncId = msg[1];
        OSCdef(\waitAndReply, {|msg2|
            // Tugon ng scsynth: ['/done', '/sync', syncId]
            if((msg2[1] == '/sync') && (msg2[2] == syncId), {
                ~bridge.sendMsg('/synced', syncId);  // i-broadcast sa pamamagitan ng hub
                OSCdef(\waitAndReply).free;
            });
        }, '/done');
        s.sendMsg('/sync', syncId);  // ipasa sa lokal na scsynth
    });
}, nil);
```

**Workflow ng nagpadala (sclang):**

```supercollider
~bridge = NetAddr("127.0.0.1", 57121);
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});

// Hakbang 1: i-query ang bilang ng kalahok
OSCdef(\whoReply, {|msg|
    var count = msg.size - 1;  // ang msg[0] ay '/who/reply', ang natitira ay mga pangalan ng kalahok
    var received = 0;

    // Hakbang 3: bilangin ang mga tugon ng /synced mula sa lahat ng kalahok
    OSCdef(\collectSynced, {|msg2|
        received = received + 1;
        if(received >= count, {
            ~bridge.sendMsg(\s_new, \sine, 11000, 0, 1, \freq, 432);
            OSCdef(\collectSynced).free;
        });
    }, '/synced');

    // Hakbang 2: magpadala ng mga async na utos at /sync
    ~bridge.sendMsg(\d_recv, ~def.asBytes);
    ~bridge.sendMsg(\sync, 1234);

    OSCdef(\whoReply).free;
}, '/who/reply');

~bridge.sendMsg('/who');
```

> **Tandaan:** Ang mga tugon ng `/synced` mula sa mga kalahok ay bino-broadcast sa pamamagitan ng hub at tinatanggap ng `OSCdef(\collectSynced)` ng nagpadala sa port 57120. Ang sariling `/synced` ng nagpadala (mula sa kanilang lokal na scsynth sa pamamagitan ng `\forwardSync`) ay binibilang din, kaya ang `count` ay dapat sumalamin sa lahat ng kalahok kasama ang nagpadala kung sila rin ay nagpapatakbo ng `\forwardSync`.

### Pamamahala ng Node at Mga FAILURE IN SERVER Message

Kapag ang mga remote na kalahok ay nagpapadala ng mga OSC command tulad ng `/s_new` o `/n_free`, ang Post window ng sclang ay maaaring magpakita ng mga mensahe tulad ng:

```
FAILURE IN SERVER /n_free Node 11000 not found
FAILURE IN SERVER /s_new duplicate node ID
```

Lumilitaw ang mga ito dahil ang sclang ay nagpapanatili ng sarili nitong panloob na talahanayan ng pamamahala ng node, na ina-update ng mga feedback message (tulad ng `/n_end`) na ipinapadala ng scsynth pabalik sa kliyente na nag-isyu ng utos. Kapag ang mga utos ay dumating sa pamamagitan ng hub mula sa mga remote na kalahok, ang feedback ng scsynth ay hindi inire-route pabalik sa hub patungo sa sclang ng bawat kalahok — kaya ang talahanayan ng sclang ay lumalayo sa aktwal na estado ng scsynth.

Ang mahalagang caveat ay ang **mga mensaheng ito lamang ay hindi nagpapahiwatig kung na-process nang tama ng scsynth ang utos o hindi**. Ang isang `FAILURE IN SERVER` na mensahe ay maaaring sumasalamin sa isang tunay na error sa scsynth (tulad ng duplicate node ID na sanhi ng paggamit ng parehong ID ng dalawang kalahok), o maaaring simpleng resulta ng talahanayan ng sclang na hindi naka-sync sa aktwal na estado ng scsynth. Hindi naitatangi ng teksto ng mensahe ang dalawa.

Para suriin nang direkta ang aktwal na estado ng scsynth, gamitin ang:

```supercollider
s.queryAllNodes;
```

### Paggamit ng Buffer at Pagbabahagi ng Sample

Para sa wavetable o maikling generative na buffer (hal. additive synthesis sa pamamagitan ng `/b_gen`), ang pagpapadala ng `/b_alloc` at `/b_gen` sa pamamagitan ng hub ay gumagana nang mabuti — ang mga ito ay kinabibilangan lamang ng maliliit na dami ng parameter data at mabilis na nakukumpleto sa scsynth ng bawat kalahok.

Para sa mga pre-recorded na audio sample, ang paglipat ng aktwal na audio data sa pamamagitan ng hub ay hindi inirerekomenda. Ang mga audio file ay karaniwang malaki, at ang pag-route ng mga ito sa pamamagitan ng WebTransport ay magdudulot ng makabuluhang latency at maaaring mapahirapan ang koneksyon. Sa halip, ipamahagi ang mga sample file sa lahat ng kalahok bago magsimula ang session (hal. sa pamamagitan ng file sharing) at hayaan ang bawat kalahok na mag-load ng mga ito nang lokal gamit ang `/b_allocRead`:

```supercollider
// Ang bawat kalahok ay lokal na naglo-load ng sample — hindi ipinadala sa pamamagitan ng hub
s.sendMsg(\b_allocRead, 0, "/path/to/shared-sample.wav");
```

Ang `/sync` ay maaari pa ring gamitin para kumpirmahin na natapos ng lahat ng kalahok ang pag-load bago magsimula ang playback.

### Mga TLS Certificate

Ang WebTransport ay nangangailangan ng wastong TLS certificate. Para sa mga pampublikong server, inirerekomenda ang [Let's Encrypt](https://letsencrypt.org). Tandaan na ang **mga Cloudflare Origin CA certificate ay kasalukuyang hindi compatible** sa WebTransport at magdudulot ng mga error sa koneksyon. Para sa lokal na development, ilunsad ang Chrome gamit ang:

```
--origin-to-force-quic-on=yourdomain.com:8443
```

### Mga Kinakailangan sa Firewall / Port

Ang mga sumusunod na port ay dapat na bukas sa Hub server:

| Port | Protocol | Layunin |
|------|----------|---------|
| 8443 (o custom) | **UDP** | WebTransport (QUIC/HTTP3) — pangunahing port ng Hub. Baguhin gamit ang `--port`. |
| 80 | TCP | Let's Encrypt HTTP-01 challenge (pag-isyu at pag-renew ng certificate). Hindi kinakailangan kung gumagamit ng DNS-01 challenge o pre-issued na certificate. |
| 443 | TCP | HTTPS para sa pag-host ng `index.html`. Hindi kinakailangan kung naka-host sa isang hiwalay na server. |

> **Tandaan:** Ang WebTransport ay tumatakbo sa QUIC, na gumagamit ng **UDP** — hindi TCP. Tiyaking pinapayagan ng iyong firewall ang UDP traffic sa Hub port, dahil ito ay madalas na nakalimutan.

## Lisensya

Ang proyektong ito ay lisensyado sa ilalim ng GNU GPL v3 — tingnan ang file na [LICENSE](LICENSE) para sa mga detalye.
