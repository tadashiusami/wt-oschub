# WebTransport OSC Hub

WebTransport（HTTP/3）を使用した、SuperCollider パフォーマーとブラウザ上のリスナー向け低レイテンシー OSC 中継システムです。

## 特徴

- **ハイブリッドインフラ**: WebTransport 対応ブラウザを中継クライアントとして使用し、Node.js ブリッジで各参加者の SuperCollider 環境と接続します。
- **Python CLI ブリッジ**: `local.py` を使えば、ブラウザ不要で bridge.js + index.html と同等の接続が Python スクリプト1つで実現できます。
- **ハイブリッド転送**: 演奏データにはデータグラム（低レイテンシー）、SynthDef・Buffer 転送にはストリーム（信頼性重視）を自動的に使い分けます。
- **セッション隔離**: セッション ID による複数の独立したセッションを同時に運用できます。
- **join/leave 通知**: 参加者の入退室時にハブが `/hub/join <name>` および `/hub/leave <name>` をブロードキャストします。
- **ノーリライトモード**: `--no-rewrite` フラグを使うと OSC アドレスを書き換えずにフレームをそのまま転送します。
- **SuperSonicリスナー対応**: パフォーマーがブラウザ上の scsynth（SuperSonic）で動くリスナーへ scsynth コマンドを直接届けられます。ハブはリスナー専用の経路でメッセージを中継し、SynthDef を保存して途中参加者へ再送します。

## システムアーキテクチャ

| コンポーネント | 説明 |
|--------------|------|
| **ハブサーバー**（`wt_oschub.py`） | クライアント間で OSC を中継する Python サーバー。パフォーマー／リスナーの役割管理・SynthDef 再送に対応。 |
| **Python ブリッジ**（`local.py`） | ブラウザ不要で SC をハブへ直接接続する Python CLI ブリッジ |
| **パフォーマー用ウェブクライアント**（`index.html`） | パフォーマーとしてハブに接続するブラウザベースのクライアント |
| **ローカルブリッジ**（`bridge.js`） | SuperCollider（UDP）とウェブクライアント（WebSocket）を接続する Node.js ブリッジ |
| **リスナーページ**（`listener.html`） | リスナーとしてハブに接続し、SuperSonic で受信した scsynth コマンドを再生する。bridge.js 不要。 |

## 役割：パフォーマーとリスナー

ハブは接続 URL の `role=` クエリパラメータで2つの役割を区別します:

| 役割 | URL パラメータ | 送信 | 受信 | bridge.js |
|------|--------------|------|------|-----------|
| パフォーマー | `role=performer`（省略時も同様） | 可 | 可（他のパフォーマーから） | 必要 |
| リスナー | `role=listener` | 不可（破棄） | 可（パフォーマーからのストリーム） | 不要 |

## デモ

公開デモ Hub が `connect.oschub.asia`（ポート `8443`）で利用できます。このサーバーは常時利用できるとは限りません。

- **ウェブクライアント**: WebTransport 対応ブラウザで [https://connect.oschub.asia/](https://connect.oschub.asia/) を開く
- **Python CLI ブリッジ**: `python local.py connect.oschub.asia --session your-session`

## 前提条件

### ハブ運営者向け
- Python 3.10+
- 固定 IP またはドメインを持つ公開サーバー
- 有効な TLS 証明書（例：Let's Encrypt）

### パフォーマー向け
- SuperCollider（scsynth をオーディオエンジンとして使用する環境）
- **オプション A — Python CLI ブリッジ**（`local.py`）: Python 3.10+ および `pip install aioquic`
- **オプション B — ブラウザ + Node.js ブリッジ**: Node.js（`bridge.js` 実行用）と WebTransport 対応ブラウザ: Chrome 97+、Edge 98+、Firefox 115+、Opera 83+

### リスナー向け
- WebTransport 対応ブラウザ
  - Chrome 97+、Edge 98+、Firefox 115+、Opera 83+
  - **Safari**: iOS / macOS 26.4（2026年3月）以降では、フラグなしで WebTransport が使用可能
- SuperSonic（`listener.html` に組み込み — インストール不要）

> **iOS に関する注意:** 画面がロックされたりアプリがバックグラウンドに移行すると音声が止まります。演奏中は画面を点けたままにしてください。

## リポジトリ構成

```
.
├── server/
│   └── wt_oschub.py       # ハブ中継サーバー
├── bridge-local/
│   └── bridge.js          # ローカル UDP-WebSocket ブリッジ（オプション B、パフォーマー専用）
├── client-web/
│   ├── index.html         # パフォーマー用ウェブクライアント（オプション B）
│   └── listener.html      # リスナー用ページ（SuperSonic、bridge.js 不要）
├── local.py               # Python CLI ブリッジ（オプション A — ブラウザ不要）
├── .gitignore
├── LICENSE                # GNU GPL v3
└── README.md
```

## セットアップと実行

### A. ハブ運営者向け

公開サーバーに `wt_oschub.py` をデプロイします:

```bash
cd server
pip install aioquic
python wt_oschub.py --cert /path/to/fullchain.pem --key /path/to/privkey.pem
```

追加オプション（すべて省略可能）:

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--port` | 8443 | ハブの待ち受けポート |
| `--no-rewrite` | — | OSC アドレス書き換えを無効化（フレームをそのまま転送） |
| `--max-msg-size` | 65536 | メッセージ1件あたりの最大サイズ（バイト） |
| `--rate-limit` | 200 | クライアントあたりの最大メッセージ数／秒 |
| `--log-level` | INFO | ログレベル: `DEBUG`、`INFO`、`WARNING`、`ERROR` |
| `--performer-keys` | `wt_oschub.py` と同じフォルダの `performer_keys.json` | セッションごとのパフォーマー用の鍵を書いた JSON ファイル（存在する場合のみ使用。変更すると自動で読み直す） |

#### パフォーマー用の鍵（任意）

セッション ID は `listener.html` のソースに書かれるため、リスナーページを開いた人なら誰でも読めます。そうした人がパフォーマーとして参加するのを防ぐには、セッションにパフォーマー用の鍵を設定します。`wt_oschub.py` と同じフォルダに `performer_keys.json` を作ってください（別の場所に置く場合は `--performer-keys` で指定します）。

```json
{
  "your-session-id": "a-long-random-key"
}
```

- ファイルに載っているセッションに参加するパフォーマーは、一致する鍵を送る必要があります（`index.html` の **Performer Key** 欄、または `local.py` の `--key`）。鍵がない・違う場合、ハブは HTTP 403 を返し、その接続からのデータは一切中継しません。
- リスナーには鍵は不要です。ファイルに載っていないセッションは、これまでどおり誰でも参加できます。
- ファイルは変更されるたびに読み直されるので、鍵の追加や変更に再起動は不要です。編集ミスでファイルが読めなくなった場合、ハブは直前の鍵を使い続け、エラーをログに出します。
- 鍵は `openssl rand -hex 16` などで作ってください。ファイルは他人に読めないようにし（`chmod 600`）、鍵はそのセッションのパフォーマーにだけ渡します。

次に、HTTPS 対応のウェブサーバーで `index.html` をホストします。

> **注意:** ハブのポートはデフォルトで `8443` です。`--port` で変更可能です。ウェブクライアントには **Hub Port** 入力フィールド（デフォルト: `8443`）が追加されたため、`--port` を変更した場合はそちらで合わせてください。`index.html` の直接編集は不要です。ハブサーバーのホスト名は `window.location.hostname` から自動取得されるため、ウェブサーバーとハブサーバーが同一マシンで動作している場合は URL の手動入力は不要です。別マシンの場合は `index.html` の `baseUrl` を直接編集してください。

Linux サーバーでは systemd を使って `wt_oschub.py` をサービスとして管理し、毎日自動再起動することができます。以下の2つのファイルを作成してください:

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

両方を有効化して起動:
```bash
systemctl daemon-reload
systemctl enable --now wt-oschub.service
systemctl enable --now wt-oschub.timer
```

> **注意:** `OnCalendar` の時刻と Python のパス（`which python3`）は環境に合わせて調整してください。

### B. セッション管理者向け

パフォーマーにはウェブクライアント（`index.html`）の URL と固有のセッション ID を共有します。  
リスナー向けには、`listener.html` のスクリプト冒頭にある `CONFIG` にハブのホスト・ポートと同じセッション ID を書いてから配信し、ページの URL だけを共有します（リスナーは何も入力しません）。1つのファイルを複数セッションで使い回す場合は、URL の `?id=`・`?host=`・`?port=` で `CONFIG` を上書きできます。  
セッション ID は 64文字以内にしてください。

ハブにそのセッションのパフォーマー用の鍵を設定した場合（A の「パフォーマー用の鍵」を参照）、鍵はパフォーマーにだけ伝え、`listener.html` には絶対に書かないでください。

### C. パフォーマー向け

#### 1. SuperCollider セットアップ

まだインストールしていない場合は [supercollider.github.io](https://supercollider.github.io) からダウンロード・インストールし、SuperCollider を起動してサーバーをブートします。

ハブから中継されたメッセージは、OSC アドレスが `/remote/<送信者名>/<元のアドレス>`（例：`/remote/alice/s_new`）に書き換えられて届きます。これにより、受信側は誰が送信したかを識別し、`OSCdef` で明示的に処理できます。

最もシンプルな設定は `thisProcess.addOSCRecvFunc` で、全リモートメッセージを受信し、元のアドレスを取り出して scsynth へ転送します。`OSCdef` はここでは使用できません。OSC アドレスを完全一致文字列でマッチするため、`/remote` は `/remote/alice/s_new` にマッチしません。後で削除できるよう、関数を変数に格納します。

受信ポート（`57120`）は、同じ sclang インスタンスを共有する他の OSC アプリケーションとの競合を避けるために明示的にフィルタリングされます。例えば SuperDirt は独自のハンドラを登録しており、フィルタリングしないと干渉する可能性があります。送信ポートはフィルタリングしません。`local.py` は動的に割り当てられた UDP ポートを使用するためです。

`/ping` メッセージはハブが処理し、送信者に `/ping/reply` として返します。他の参加者にはブロードキャストされません。以下のリレーハンドラーから `/ping` を明示的に除外する必要はありません。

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

ハンドラを削除するには:

```supercollider
thisProcess.removeOSCRecvFunc(~remoteFunc);
```

特定の送信者やコマンドだけを選択的に処理するには、ハンドラ内で `parts[1]`（送信者名）または `cmd` を確認します:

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

> **注意:** OSC Bundle は完全に対応しています。ハブはバンドルをネストを含めて再帰的に解析し、含まれる各メッセージのアドレスを `/remote/<送信者名>/<元のアドレス>` に書き換えつつ、timetag を保持します。送信側が `sendBundle(delta, ...)` を使用した場合、受信側の sclang はバンドルを展開し、timetag を `time` 引数として渡します。上記ハンドラはすでに `time - thisThread.seconds` でこれを処理しており、追加の設定は不要です。各参加者の内部クロック（`thisThread.seconds`）は独立しているため、多少のずれは避けられません。十分に大きな delta（例：5秒）を取ることで、ネットワーク遅延やクロック差を吸収できます。

**ハブシステム通知:** ハブは以下の2つの OSC メッセージをアドレス書き換えなしで全参加者に送信します:

- `/hub/join <name>` — 新しい参加者がセッションに参加したとき
- `/hub/leave <name>` — 参加者がセッションを退室したとき

```supercollider
OSCdef(\hubJoin,  { |msg| ("→ " ++ msg[1] ++ " が参加しました").postln }, '/hub/join');
OSCdef(\hubLeave, { |msg| ("← " ++ msg[1] ++ " が退室しました").postln  }, '/hub/leave');
```

他の SC 互換環境も使用できます。Python（Supriya）と Clojure（Overtone）の同等のセットアップコード:

**Python (Supriya):**

```python
import threading
from pythonosc import dispatcher, osc_server
from pythonosc.udp_client import SimpleUDPClient

# 送信先: ローカルの Node.js ブリッジ
bridge = SimpleUDPClient("127.0.0.1", 57121)

# /remote/* メッセージを受信し、元のコマンドを scsynth へ中継する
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

;; 送信先: ローカルの Node.js ブリッジ
(def bridge (osc-client "127.0.0.1" 57121))

;; /remote/* メッセージを受信し、元のコマンドを scsynth へ中継する
(def receiver (osc-server 57120))
(osc-handle receiver "/remote/*"
  (fn [msg]
    (let [parts (clojure.string/split (:path msg) #"/")
          cmd (str "/" (clojure.string/join "/" (drop 3 parts)))]
      (apply snd cmd (:args msg)))))
```

#### 2. ローカルブリッジのセットアップ

```bash
cd bridge-local
npm install ws
node bridge.js
```

オプション（すべて省略可能、デフォルト値を示す）:

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `--sc-port` | 57120 | SC/sclang が OSC を受信するポート |
| `--osc-port` | 57121 | ブリッジが SC からの OSC を受け付けるローカル UDP ポート |
| `--ws-port` | 8080 | ブリッジがブラウザに公開する WebSocket ポート |

#### 代替手段: Python CLI ブリッジ（local.py）

`local.py` は bridge.js と index.html の両方を Python スクリプト1つで置き換えます。ブラウザや Node.js は不要です。

```bash
pip install aioquic
python local.py your-hub-server.com --session my-session
```

オプション:

| オプション | デフォルト | 説明 |
|-----------|-----------|------|
| `server` | （必須） | ハブサーバーのホスト名 |
| `--port` | 8443 | ハブサーバーのポート |
| `--sc-port` | 57120 | SC の受信ポート |
| `--osc-port` | 57121 | ローカル OSC 受信ポート |
| `--session` | （プロンプト） | 参加するセッション ID |
| `--name` | （任意） | 表示名 |
| `--key` | （任意） | パフォーマー用の鍵（保護されたセッションの場合） |
| `--insecure` | — | TLS 証明書の検証を無効化（自己署名証明書用） |

接続が完了すると、割り当てられた名前と ID がコンソールに表示されます。接続が切断された場合は指数バックオフ（1秒〜30秒）で自動再接続します。

> **注意:** `local.py` を使用する場合、OSC の送信先はブリッジポート 57121 です。SC では `~bridge = NetAddr("127.0.0.1", 57121)` と設定してください（bridge.js の場合と同じです）。

#### 3. ウェブ接続

WebTransport 対応ブラウザでウェブクライアントの URL を開き、セッション ID（64文字以下であること）・表示名（任意、`/` を含まず 64文字以下であること）・Hub Port（デフォルト: `8443`、`--port` に合わせてください）・Bridge Port（デフォルト: `8080`、`--ws-port` に合わせてください）を入力して **Connect All** をクリックします。接続が完了するとクライアント ID と表示名が表示されます。接続が切断された場合は指数バックオフ（1秒〜30秒）で自動再接続します。主催者からパフォーマー用の鍵（Performer Key）を受け取っている場合は、それも入力します。ブラウザはハブが接続を拒否した理由を教えてくれないため、鍵がない・違う場合も「Opening handshake failed.」としか表示されません。

#### 4. 他のパフォーマーへの OSC 送信

`/listen/` プレフィックスを**付けない** OSC メッセージは、同セッションの他のパフォーマーへ中継されます。sclang での基本的な使用例:

> **ノード ID の割り当て:** 接続時にハブが接続順でパフォーマーごとにノード ID 範囲を割り当てます（1人目: 10000〜19999、2人目: 20000〜29999 …）。範囲は `/welcome` メッセージの3・4番目の引数として届きます。競合を避けるため、自分の割り当て範囲内のみを使用してください。

```supercollider
// 送信先: ローカルの Node.js ブリッジ
~bridge = NetAddr("127.0.0.1", 57121);

// SynthDef を定義して送信する
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});

~bridge.sendMsg(\d_recv, ~def.asBytes);

// 全参加者が SynthDef を読み込む少し後に音を鳴らす
~bridge.sendMsg(\s_new, \sine, 11000, 0, 1, \freq, 432);

// パラメータを変更する
~bridge.sendMsg(\n_set, 11000, \freq, 648);

// ノードを解放する
~bridge.sendMsg(\n_free, 11000);
```

Python（Supriya）と Clojure（Overtone）の同等の送信コード:

**Python (Supriya):**

```python
# SynthDef を定義してバイト列にコンパイルする
@synthdef()
def sine_synth(freq=440, amp=0.2):
    sig = SinOsc.ar(frequency=freq) * amp
    Out.ar(bus=0, source=Pan2.ar(sig))

bridge.send_message("/d_recv", [sine_synth.compile()])

# 全参加者が SynthDef を読み込む少し後に音を鳴らす
bridge.send_message("/s_new", ["sine-synth", 11000, 0, 1, "freq", 432])

# パラメータを変更する
bridge.send_message("/n_set", [11000, "freq", 648])

# ノードを解放する
bridge.send_message("/n_free", [11000])
```

**Clojure (Overtone):**

```clojure
;; SynthDef を定義する
(defsynth sine-synth [freq 440 amp 0.2]
  (out 0 (pan2 (* amp (sin-osc freq)))))

(osc-send bridge "/d_recv" (synthdef-bytes (:sdef sine-synth)))

;; 全参加者が SynthDef を読み込む少し後に音を鳴らす
(osc-send bridge "/s_new" "sine-synth" 11000 0 1 "freq" 432)

;; パラメータを変更する
(osc-send bridge "/n_set" 11000 "freq" 648)

;; ノードを解放する
(osc-send bridge "/n_free" 11000)
```

> **注意:** `synthdef-bytes` は `overtone.sc.machinery.synthdef` が提供する関数で、SynthDef を scsynth が期待するバイナリ形式にシリアライズします。

#### 5. レイテンシーの計測（/ping）



タイムスタンプ付きの `/ping` メッセージを送信することで、ラウンドトリップのレイテンシーを計測できます。ハブはすべての引数を保持したまま `/ping/reply` として返します。なお、`local.py` は引数なしの `/ping` キープアライブを20秒ごとに送信します。`msg.size > 1` で判定してフィルタリングしてください:

```supercollider
// 2秒ごとに遅延を継続的に計測し、~latency を更新する
~pingTimes = Array.newClear(10);
~pingIndex = 0;

OSCdef(\pingReply, { |msg|
    if(msg.size > 1, {  // キープアライブ ping（引数なし）は除外
        var rtt = Date.getDate.rawSeconds - msg[1].asFloat;
        var latency = rtt / 2;
        ~pingTimes[~pingIndex % 10] = latency;
        ~pingIndex = ~pingIndex + 1;
        if(~pingIndex >= 10) {
            var valid = ~pingTimes.select({ |v| v.notNil });
            ~latency = valid.maxItem * 1.5;  // 最悪ケース × 1.5 の安全マージン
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

// 停止するには:
// ~pingRoutine.stop;
```

#### 6. SuperSonicリスナーへの OSC 送信

OSC アドレスの先頭に `/listen/` を付けると、SuperSonic で動くブラウザリスナーへ転送されます。ハブはプレフィックスを除いて転送するため、リスナーには素の scsynth コマンドが届きます。

```supercollider
~bridge = NetAddr("127.0.0.1", 57121);

// SynthDef をリスナーへ送信（ハブが保存し、途中参加者へ再送）
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});
~bridge.sendMsg('/listen/d_recv', ~def.asBytes);

// 音を鳴らす（割り当て済みノード ID 範囲を使用。例: 1人目は 10001〜19999）
~bridge.sendMsg('/listen/s_new', \sine, 10001, 0, 1, \freq, 432);

// パラメータを変更する
~bridge.sendMsg('/listen/n_set', 10001, \freq, 648);

// ノードを解放する
~bridge.sendMsg('/listen/n_free', 10001);
```

**`/listen/` メッセージに対するハブの動作:**

| アドレスプレフィックス | ハブの処理 |
|----------------------|-----------|
| `/listen/d_recv` | プレフィックスを除いてリスナーへストリーム送信。**保存**して途中参加者へ再送。 |
| `/listen/g_new`、`/listen/g_freeAll` | プレフィックスを除いて転送。**保存**して初期化セットとして再送。 |
| `/listen/s_new`、`/listen/n_set` など | プレフィックスを除いてリスナーへのみ転送。保存しない。 |

> **タイムタグについて:** リスナーのブラウザとパフォーマーのマシンは時計が独立しています。タイムタグ付きバンドルを送る場合は、（a）タイムタグを使わず即時発音として時計のずれを揺れとして受け入れるか、（b）0.2〜0.5秒の余裕を持たせて送り NTP で時計を同期させてください。

### D. リスナー向け

1. WebTransport 対応ブラウザで `listener.html` を開きます。
2. Hub アドレスとセッション ID は主催者が設定済みなので、入力は不要です。
3. **聴く**（Listen）ボタンを押します（ブラウザの音声出力にはユーザー操作が必須なため、ここで `sonic.init()` が呼ばれます）。
4. `role=listener` でハブへ接続し、WebTransport ストリームで OSC を受信して `sonic.sendOSC()` に渡します。

ページの表示言語はブラウザのロケールに合わせます（en, ja, zh, ko, id, th, tl, vi）。それ以外は英語になります。

> **ストリームのフレーミング:** リスナーへ届くメッセージはすべて先頭4バイト big-endian の長さプレフィックス付きです。`listener.html` はこれを自動的に解析します。独自のリスナーページを作る場合は、先頭4バイトを除いた残りのバイト列が OSC データです。

## 技術的な補足

### トラフィックルーティング

**パフォーマー → パフォーマー経路**（`/listen/` プレフィックスなし）:

以下の条件に当てはまるメッセージは **WebTransport ストリーム** で送信されます:
- **OSC Bundle**（timetag の信頼性を保証するため、常にストリームで送信）
- OSC アドレスが `/d_`（SynthDef）、`/b_`（Buffer）、`/sy`（Sync — 非同期コマンド同期用）で始まる場合
- データサイズが 1000 バイトを超える場合

それ以外は最低レイテンシーを優先して **データグラム** が使用されます。

**パフォーマー → リスナー経路**（`/listen/` プレフィックスあり）:

すべてのメッセージが **WebTransport ストリーム**（4バイト big-endian 長さプレフィックス付き）で送信されます。SynthDef のバイト列は数 KB になることが多く、データグラムでリスナーへ届ける場合に `/d_recv` と `/s_new` の到着順が入れ替わると SuperSonic で「SynthDef not found」になるためです。

### 非同期コマンドの同期

scsynth の多くのコマンドは非同期で処理されます（`/d_recv` による SynthDef 読み込み、`/b_alloc` によるバッファ確保、`/b_gen` によるバッファ生成など）。送信者側での単純な `/sync` は、**送信者自身の scsynth** のキューが完了したことしか確認できず、リモート参加者の準備完了は保証しません。

`/sync` は任意の非同期コマンドの組み合わせに対して一様に適用できます。例えば、全参加者が SynthDef の読み込みとバッファの充填を完了してから再生を開始するには:

```supercollider
~bridge.sendMsg(\d_recv, ~def.asBytes);       // 非同期: SynthDef 読み込み
~bridge.sendMsg(\b_alloc, 0, 1024, 1);        // 非同期: バッファ確保（1024 フレーム）
~bridge.sendMsg(\b_gen, 0, \sine1, 0, 1.0/1, 1.0/2, 1.0/3, 1.0/4, 1.0/5, 1.0/6);  // 非同期: 加算合成正弦波で充填
~bridge.sendMsg(\sync, 5678);                 // 上記すべての完了を待つ
```

`/who` とクライアント ID を使うことで、より確実な同期が可能です。フローは以下の通りです:

1. 各参加者はセッション開始前に以下のセットアップコードを実行します。`/sync` が届いたら自分の scsynth へ転送し、scsynth がキューの完了を確認したらハブ経由で `/synced` をブロードキャストします。ポートによるフィルタリングが `OSCdef` では確実に動作しないため、ここでは `thisProcess.addOSCRecvFunc` を使用しています。
2. 送信者は `/who` で参加者数を取得してから、非同期コマンドと `/sync` を送信します。
3. 送信者は受信した `/synced` の返信を数え、全参加者から揃ったら次へ進みます。

**参加者セットアップ（セッション開始前に実行、sclang）:**

```supercollider
// ハブから /remote/*/sync が届いたらローカルの scsynth へ転送し、
// キューが完了したらハブ経由で /synced をブロードキャストする。
OSCdef(\forwardSync, {|msg|
    var parts = msg[0].asString.split($/).reject({|s| s.isEmpty});
    if((parts.size >= 3) && (parts[2] == 'sync'), {
        var syncId = msg[1];
        OSCdef(\waitAndReply, {|msg2|
            // scsynth の返信: ['/done', '/sync', syncId]
            if((msg2[1] == '/sync') && (msg2[2] == syncId), {
                ~bridge.sendMsg('/synced', syncId);  // ハブ経由でブロードキャスト
                OSCdef(\waitAndReply).free;
            });
        }, '/done');
        s.sendMsg('/sync', syncId);  // ローカルの scsynth へ転送
    });
}, nil);
```

**送信者のワークフロー（sclang）:**

```supercollider
~bridge = NetAddr("127.0.0.1", 57121);
~def = SynthDef(\sine, {|freq=440, amp=0.2|
    Out.ar(0, SinOsc.ar(freq, 0, amp).dup)
});

// Step 1: 参加者数を取得する
OSCdef(\whoReply, {|msg|
    var count = msg.size - 1;  // msg[0] は '/who/reply'、残りが参加者名
    var received = 0;

    // Step 3: 全参加者からの /synced を数える
    OSCdef(\collectSynced, {|msg2|
        received = received + 1;
        if(received >= count, {
            ~bridge.sendMsg(\s_new, \sine, 11000, 0, 1, \freq, 432);
            OSCdef(\collectSynced).free;
        });
    }, '/synced');

    // Step 2: 非同期コマンドと /sync を送信する
    ~bridge.sendMsg(\d_recv, ~def.asBytes);
    ~bridge.sendMsg(\sync, 1234);

    OSCdef(\whoReply).free;
}, '/who/reply');

~bridge.sendMsg('/who');
```

> **注意:** 参加者からの `/synced` 返信はハブ経由でブロードキャストされ、送信者の `OSCdef(\collectSynced)` がポート 57120 で受信します。送信者自身の `/synced`（`\forwardSync` 経由でローカルの scsynth から届くもの）もカウントに含まれるため、送信者も `\forwardSync` を実行している場合は `count` に送信者自身が含まれます。

### ノード管理と FAILURE IN SERVER メッセージ

リモート参加者が `/s_new` や `/n_free` などの OSC コマンドを送信すると、sclang のポストウィンドウに以下のようなメッセージが表示されることがあります:

```
FAILURE IN SERVER /n_free Node 11000 not found
FAILURE IN SERVER /s_new duplicate node ID
```

これは、sclang が独自の内部ノード管理テーブルを持っており、scsynth がコマンドを発行したクライアントへ返信するフィードバックメッセージ（`/n_end` など）によって更新される仕組みになっているためです。ハブ経由でリモート参加者からコマンドが届いた場合、scsynth のフィードバックは各参加者の sclang へはハブ経由で返されないため、sclang のテーブルが scsynth の実際の状態と乖離します。

**重要な点は、これらのメッセージだけでは scsynth がコマンドを正しく処理したかどうかを判断できない**ということです。`FAILURE IN SERVER` は、2人の参加者が同じ ID を使用したことによる重複ノード ID のような scsynth での実際のエラーを示している場合も、単に sclang のテーブルが scsynth の実際の状態と同期していないだけの場合もあります。メッセージのテキストだけでは両者を区別できません。

scsynth の実際の状態を直接確認するには:

```supercollider
s.queryAllNodes;
```

### バッファの使用とサンプル共有

ウェーブテーブルや短い生成バッファ（例：`/b_gen` による加算合成）は、`/b_alloc` と `/b_gen` をハブ経由で送信するだけで各参加者の scsynth で動作します。パラメータデータのみを含み、各 scsynth で迅速に完了します。

録音済みオーディオサンプルについては、実際のオーディオデータをハブ経由で転送することは推奨しません。オーディオファイルは一般的に大容量であり、WebTransport 経由で送信すると大きな遅延が発生し、接続に負担をかける可能性があります。代わりに、セッション前にファイル共有などで全参加者にサンプルを配布し、各自がローカルで `/b_allocRead` を使って読み込んでください:

```supercollider
// 各参加者がサンプルをローカルで読み込む — ハブは経由しない
s.sendMsg(\b_allocRead, 0, "/path/to/shared-sample.wav");
```

再生前に全参加者の読み込みが完了したことを確認するために `/sync` を使用できます。

### TLS 証明書

WebTransport には有効な TLS 証明書が必要です。公開サーバーには [Let's Encrypt](https://letsencrypt.org) を推奨します。**Cloudflare Origin CA 証明書は現在 WebTransport と互換性がなく**、接続エラーの原因となります。ローカル開発時は Chrome を以下のオプションで起動してください:

```
--origin-to-force-quic-on=yourdomain.com:8443
```

### ファイアウォール / ポート要件

ハブサーバーで以下のポートを開放する必要があります:

| ポート | プロトコル | 用途 |
|--------|-----------|------|
| 8443（またはカスタム） | **UDP** | WebTransport（QUIC/HTTP3）— ハブのメインポート。`--port` で変更可能。 |
| 80 | TCP | Let's Encrypt HTTP-01 チャレンジ（証明書の発行・更新）。DNS-01 チャレンジや発行済み証明書を使用する場合は不要。 |
| 443 | TCP | `index.html` のホスティング用 HTTPS。別サーバーでホストする場合は不要。 |

> **注意:** WebTransport は QUIC 上で動作するため、使用するプロトコルは **TCP ではなく UDP** です。ハブのポートで UDP トラフィックが許可されていることを確認してください。この点は見落とされやすいので注意が必要です。

## ライセンス

このプロジェクトは GNU GPL v3 のもとで公開されています。詳細は [LICENSE](LICENSE) ファイルを参照してください。
