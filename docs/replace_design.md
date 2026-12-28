# Simutrans動的マップ設計

## 目的とスコープ

CityViewの静的タイル生成基盤を維持しつつ、稼働中のSimutransから乗り物位置を取得してMapLibre GLの地図上に重ねる。

```text
外部Simutrans（常駐）
  ├─ 地図: Gateway経由で低頻度取得
  └─ 乗り物: Gateway経由で高頻度取得
        ↓
MCP Gateway
        ↓
Backend
        ↓
CityView Browser
  ├─ MapLibre GLラスタタイル
  └─ 動く乗り物マーカー
```

加えて、外部Simutransを用意せず既存の`service-capture`内でSimutransを一時起動する軽量モードも維持する。

```text
service-capture
  └─ Simutransを一時起動
       └─ localhost MCPから地図画像のみ取得
            ↓
       従来のタイル生成
```

軽量モードは乗り物位置を継続取得せず、従来どおり静的マップだけを生成・公開する。マップ単位で外部Gatewayモードか軽量モードかを選択できる。

本設計では、既存の静的タイル生成を壊さず、動的表示が必要なマップだけ常駐Simutransへ接続する。地図全体の毎秒再生成は行わない。

## 現在のCityViewとの対応

現在の実装は以下の構成である。

```text
Simutrans
  ↓ Xvfb / xdotool
service-capture
  ↓ scrot
service-estimate
  ↓ 画像位置推定
service-tile-cut
  ↓
service-tile-merge
  ↓
service-tile-compress
```

ブラウザはLeaflet/OpenLayersではなく、`backend/public/index.html`のMapLibre GL JSを使用する。タイル座標はMapLibreのWebメルカトル座標系へ変換して扱われている。

既存の画像処理サービスは、置き換え後も次の処理で再利用できる。

- 画像クリッピング
- Web用タイル生成
- ズームアウトタイル生成
- AVIF圧縮
- ストレージ
- タイル配信
- MapLibre GL表示

## Simutrans側の現状確認

この設計で前提とする確認済みの機能は次のとおりである。

### 現在利用できるMCPツール

`-mcp-port PORT`を指定すると、SimutransのメインスレッドでMCPサーバーが動作する。通信はTCP上の1行1JSONで、現在公開されている主要なツールは以下である。

| ツール | 現在の動作 |
|---|---|
| `run_squirrel` | Squirrelコードを実行し、戻り値を文字列として返す |
| `capture_screen` | 現在のSimutransウィンドウ全体を内部ピクセルバッファからPNG化する |
| `export_minimap` | ワールド全体のミニマップをPNGファイルへ出力する |
| `get_tile_info` | 指定タイルの地形・オブジェクト情報を返す |

`render_region`は現在未実装であり、既存ツールを呼び出すだけでは実現できない。実装時には次のどちらかを選ぶ必要がある。

1. 既存の`gui.jump`、`gui.set_zoom`、`gui.close_all_windows`、`capture_screen`を組み合わせる。画面全体のキャプチャであるため、カメラ状態を変更し、並列レンダリングはできない。
2. Simutransへ`render_region`を新規追加する。通常表示と分離したレンダリング対象へ任意サイズで描画し、PNGを返すかファイルへ保存する。

技術検証には`run_squirrel`で十分である。実運用の乗り物スナップショットは、安定したIDとタイル内位置を扱うネイティブMCPツールを使用する。画像生成の完全な置き換えには第2の方式が望ましい。

### MCPのネットワーク制約

現在のMCPサーバーはIPv4/IPv6のループバックアドレスだけにバインドされる。

- 別のDockerコンテナから直接`simutrans:13354`へ接続する設計にはできない
- GatewayはSimutransと同じネットワーク名前空間、同じコンテナ、同じPodの共有localhost、またはSimutrans側で認証付きプロキシを挟む必要がある
- 「同じDockerネットワークに接続する」だけではループバックのMCPへ接続できない
- Gatewayを別コンテナにする場合は、Gateway側でSimutransコンテナのnetwork namespaceを共有する、またはSimutransとGatewayを同一Podにまとめる
- Simutransが`0.0.0.0`へバインドする案は、MCPに認証がなく`run_squirrel`で任意コードを実行できるため採用しない

外部Simutransが別の`compose.yml`で起動されている場合も、この制約は変わらない。推奨は、Simutransプロジェクト側でGatewayを追加し、Gatewayを通常のComposeネットワーク上の認証付きHTTPエンドポイントとしてCityViewへ公開する構成である。

## 乗り物データ

### 利用できるAPI

全編成一覧は次のSquirrel APIで取得できる。

```squirrel
foreach (cnv in world.get_convoy_list()) {
    local pos = cnv.get_pos();
    local owner = cnv.get_owner();
    local line = cnv.get_line();
}
```

`convoy_x`には少なくとも次の情報が公開されている。

- `get_name()`
- `get_pos()`
- `get_speed()`
- `get_waytype()`
- `get_owner()`
- `get_line()`
- `get_vehicles()`（編成を構成する車両記述子の一覧。個々の実車両位置ではない）

対象はSimutransのプレイヤー編成であり、道路車両、鉄道、モノレール、マグレブ、狭軌、船、航空機を含む。市民車、歩行者などの`world.get_convoy_list()`に含まれない移動オブジェクトは対象外とする。

### 現在のAPI制約

`convoy.get_pos()`は先頭車両のタイル座標を返す。タイル内の進行量を表さないため、実際の車両表示位置とは一致しない場合がある。

また、現時点のSquirrel APIでは安定した編成IDを直接取得できない。`get_name()`に名前としてIDが含まれる場合もあるが、名前文字列からIDを推測してはならない。

そのため、初期の技術検証では位置と表示名だけを取得してよいが、実運用前にSimutransへ次のMCPツールまたは同等のSquirrel APIを追加する。

```json
{
  "name": "get_vehicle_snapshot",
  "arguments": {}
}
```

少なくとも以下をC++側から直接返す。

- `convoy_id`: `convoi_t`の内部ID
- `world_position`: 先頭車両の`koord3d`
- `next_world_position`: `front()->get_pos_next()`
- `steps`: タイル間移動量
- `direction`: 進行方向
- `xoff` / `yoff`: 車両描画オフセット
- `waytype`
- `owner_id` / `owner_name`
- `line_name`
- `speed_kmh`

SquirrelでJSON文字列を手組みすると、名称や路線名のクォート処理が重複し、毎秒の文字列生成コストも増えるため、運用経路はネイティブMCPツールを優先する。

### スナップショット形式

Gatewayがブラウザへ返すデータは次の形式とする。

```json
{
  "map_id": 12,
  "sequence": 45123,
  "timestamp_ms": 1735196400123,
  "poll_interval_ms": 1000,
  "vehicles": [
    {
      "convoy_id": 123,
      "name": "IC 801",
      "x": 812,
      "y": 421,
      "z": 12,
      "next_x": 813,
      "next_y": 421,
      "progress": 0.42,
      "screen_x": 123456.5,
      "screen_y": 34567.25,
      "speed_kmh": 86,
      "direction": 2,
      "waytype": "rail",
      "owner_id": 3,
      "owner_name": "Player 3",
      "line_name": "Main Line"
    }
  ]
}
```

`sequence`はGatewayプロセス内で単調増加させ、再接続時に古いスナップショットを検知できるようにする。`convoy_id`は保存データを再ロードした場合に変化し得るため、永続IDとしてDBに保存しない。

## 更新方式

### 更新頻度

| データ | 目標更新頻度 |
|---|---:|
| 静的地図 | ジョブ実行時、月初、手動 |
| 乗り物スナップショット | 1秒 |
| ブラウザマーカー | SSE受信ごと |

初期値は1秒とする。実測でMCPの1回の実行時間が長い場合は、0.5秒へ短縮するのではなく2秒などへ増やす。

### 配信方式

初期実装はWebSocketではなくHTTP SSEを使用する。

```text
GET /api/maps/:map_id/vehicles/stream
```

SSEを選ぶ理由:

- サーバーからクライアントへの一方向配信で十分
- HTTPプロキシやロードバランサーで扱いやすい
- 再接続時の実装が単純

SSEイベントにはデータをそのまま載せ、イベントIDには`sequence`を使う。

```text
id: 45123
event: vehicles
data: {"map_id":12,...}
```

切断後のリプレイは初期実装では行わず、再接続時に最新スナップショットを送る。双方向制御が必要になるまでWebSocketは導入しない。

### クライアント補間

前回位置から次の位置へ`poll_interval_ms`をかけて線形補間する。次の受信までに固定距離へ到達させ、到着後に推定位置へ進め続けない。

- 通信遅延でスナップショット間隔が大きくなった場合はジャンプを許容する
- タイムアウト後は最後の位置を半透明にするかマーカーを削除する
- 直前の`convoy_id`が消えた場合はマーカーを削除する
- 直線補間がカーブやタイル境界で不自然になる場合は、将来`next_position`と`progress`を使って分割補間する

## 座標変換

`screen_x` / `screen_y`はブラウザ座標ではなく、生成した最大ズーム画像のピクセル座標で統一する。

### 初期のタイル中心座標

現行CityViewでは、ズーム適用済みの等角投影タイル幅を`A`とすると、概ね次の変換を使っている。

```text
tile_screen_x = (x - y) * A / 2
tile_screen_y = (x + y) * A / 4
```

画像上の原点補正を`origin_x`、`origin_y`として保持し、最大ズーム画像座標を得る。

```text
image_x = tile_screen_x + origin_x
image_y = tile_screen_y + origin_y - z_offset
```

実装済みのCityViewでは、MapLibre用タイル座標への変換時に少なくとも次の値を使用している。

- マップのY方向サイズ
- `adjusted_paksize`
- 撮影時の糊代
- タイルサイズ
- 各ズームレベルの倍率

これらを画像生成タスク内の暗黙値にし続けず、マップメタデータとして永続化する。

```json
{
  "coordinate_system": "cityview-image-pixels",
  "tile_size": 512,
  "max_zoom": 18,
  "adjusted_paksize": 128,
  "map_size": {
    "x": 1280,
    "y": 640
  },
  "image_origin_x": 40960,
  "image_origin_y": 0,
  "zoom": "normal",
  "height_scale": 16,
  "capture_revision": "2026-12-26T07:00:00Z"
}
```

`world_revision`のようなマップ変更カウンターは現状存在しないため、初期実装では静的画像の生成日時またはジョブIDをキャッシュキーとする。差分更新を実装するときにSimutrans側のリビジョンを新設する。

### タイル内移動

`get_pos()`だけではタイル境界ごとの更新になる。正確な表示には先頭車両の次タイル、`steps`、方向、描画オフセットを使い、Simutransの`vehicle_base_t::get_screen_offset()`と同じ規則で画像座標を求める。

計算をブラウザ側に重複させず、最初の実装ではSimutransまたはGatewayで`screen_x` / `screen_y`まで計算する。高さ、橋、トンネル、航空機、道路レーン、斜面ごとの特殊オフセットもこの責務に含める。

原理上、単純なタイル座標変換だけで正確なゲーム内スプライト位置を再現できるとはみなさない。初期マーカーは誤差数十ピクセルを許容し、精密表示を第4段階で扱う。

### MapLibreへの変換

最大ズーム画像上のピクセル座標`screen_x`、`screen_y`を、`max_zoom`のタイル連続座標へ変換する。

```javascript
const tileX = screenX / tileSize;
const tileY = screenY / tileSize;
const lng = (tileX / 2 ** maxZoom) * 360 - 180;
const latRad = Math.atan(Math.sinh(
  Math.PI * (1 - 2 * (tileY / 2 ** maxZoom))
));
const lat = latRad * 180 / Math.PI;
```

MapLibreの動的マーカーはGeoJSON sourceの`Point`として追加し、車両IDをfeature IDに使用する。現在のラスタタイルURLや既存のURL共有座標は変更しない。

## 静的マップ画像の置き換え

### 方式A: MCP経由の現画面キャプチャ

実装可能な最初の置換は次である。

```text
run_squirrel: close_all_windows()
run_squirrel: set_zoom(...)
run_squirrel: jump(coord(...))
待機
capture_screen
```

利点:

- `xdotool`
- Shift+J
- PageUp / PageDown
- `scrot`
- GUIカーソル退避
- X11スクリーンショット

を削除できる。

制約:

- X11/SDLの画面と内部フレームバッファは必要
- 画面サイズ以下しか取得できない
- 通常表示のカメラとウィンドウを変更する
- 同時キャプチャできない
- ウィンドウサイズ以上の1領域を生成できない
- `capture_screen`のPNGはbase64化されるため、大画面ではレスポンスが大きい

したがって、この方式は`service-capture`内部実装の置換には使えるが、最終的な任意領域レンダラーではない。

### 方式B: `render_region`の新規実装

完全な置換を行う場合、次の契約でMCPツールを追加する。

```json
{
  "name": "render_region",
  "arguments": {
    "center_x": 1000,
    "center_y": 500,
    "center_z": 0,
    "width_px": 4096,
    "height_px": 2048,
    "zoom_factor": 3,
    "overscan_px": 512,
    "output": {
      "mode": "file",
      "path": "/tmp/cityview/rendered-region.png"
    }
  }
}
```

返却するメタデータ:

```json
{
  "status": "ok",
  "path": "/tmp/cityview/rendered-region.png",
  "width_px": 4096,
  "height_px": 2048,
  "zoom_factor": 3,
  "viewport_center": {
    "x": 1000,
    "y": 500,
    "z": 0
  },
  "image_origin_world": {
    "x": 0,
    "y": 0
  },
  "overscan_px": 512
}
```

実装要件:

1. 通常表示のカメラ、ズーム、ウィンドウ、カーソル状態を変更しない
2. 独立した描画バッファまたはストリップレンダリングを使う
3. GUIなしで描画する
4. 建物、樹木、飛行機、煙などが指定領域を越えて描画される分のoverscanを受け取る
5. 1回でメモリ上の巨大画像を保持する必要があれば、帯域単位でファイルへ書き出す
6. 出力画像と座標メタデータを原子的に返す
7. 地上/地下、季節、昼夜、プレイヤーカラーなど、固定すべき描画状態を入力で指定する

`display_snapshot_png()`は現在の表示バッファをPNG化するだけで、任意のワールド領域を描画する機能ではない。`render_region`を追加する場合は、メインビュー描画、`viewport_t`、内部フレームバッファ、PNGライターを接続する作業が必要になる。

`render_region`が完成するまでは画像位置推定を単純に削除しない。方式Aではカメラ原点が既知でも、画像内の実描画タイミングとクロップオフセットを検証する必要がある。

## 境界オブジェクトへの対応

建物、樹木、船、飛行機などはタイル境界を越えて描画される。`render_region`は要求領域だけを描画してはならない。

```text
必要領域
+ overscan_px
+ スプライトが持つ高さ方向の最大外接範囲
↓
要求領域へクリップ
```

固定値のoverscanだけではpaksetごとに不足する可能性がある。初期実装では保守的な固定値を使い、将来は描画対象オブジェクトの画像境界から必要量を算出する。

## 全体アーキテクチャ

### 外部Simutransモード

```text
┌───────────────────────────────────────────────┐
│ 外部Simutrans環境                              │
│ ┌───────────────────────┐                       │
│ │ Simutrans             │                       │
│ │ - world/network loop  │                       │
│ │ - MCP on localhost    │                       │
│ │ - future render_region│                       │
│ └──────────┬────────────┘                       │
│            │ loopback MCP                       │
│ ┌──────────┴────────────┐                       │
│ │ MCP Gateway           │                       │
│ │ - fixed image API     │                       │
│ │ - vehicle API         │                       │
│ │ - authentication      │                       │
│ │ - latest-state cache  │                       │
│ └──────────┬────────────┘                       │
└────────────┼────────────────────────────────────┘
             │ authenticated HTTP
┌────────────┴────────────────────────────────────┐
│ CityView                                        │
│ - service-capture: external Gateway client      │
│ - backend: SSE / tile proxy                     │
│ - Prefect: static image pipeline                │
│ - browser: MapLibre + vehicle GeoJSON           │
└─────────────────────────────────────────────────┘
```

Gatewayは任意のSquirrelコードやMCPを透過転送するリバースプロキシではなく、許可した固定操作だけを公開する。少なくとも次のAPIを持つ。

```text
POST /v1/render-region  # render_region実装後
GET  /v1/vehicles
GET  /v1/health
```

`/v1/vehicles`は常駐GatewayがSimutransを1秒ごとにポーリングし、最新スナップショットを保持する。ブラウザごとの接続をSimutransへのMCP接続数へ直結させない。

現行の`capture_screen`を外部Gatewayの`/v1/render-region`として公開してはならない。現行方式はウィンドウ全体の内部PNG化であり、カメラ移動・ズーム・ウィンドウ表示操作が必要なため、常駐しているゲーム表示へ影響する。

したがって、移行期間のマッピングは次のようにする。

1. `embedded`モードで従来どおり静的タイルを生成する
2. 必要な外部マップだけ、生成済み静的タイルへ外部Gatewayの車両位置を重ねる
3. `render_region`完成後、同じ外部Gatewayから静的画像も取得する
4. `render_region`が利用可能かをGatewayの能力APIで確認し、利用できない場合は静的画像生成を`embedded`へフォールバックする

### 軽量モード

```text
┌──────────────────────────────────────────┐
│ CityView service-capture                 │
│ ┌──────────────────────────────────────┐ │
│ │ 一時Simutransプロセス                │ │
│ │ - savegameをロード                   │ │
│ │ - localhost MCP                      │ │
│ │ - capture_screen / render_region     │ │
│ └──────────────────┬───────────────────┘ │
│                    │ MCP                  │
│ ┌──────────────────┴───────────────────┐ │
│ │ image-only capture client            │ │
│ └──────────────────────────────────────┘ │
└───────────────────┬──────────────────────┘
                    │ 画像
       service-estimate / tile-* / storage
```

軽量モードでは次の互換性を維持する。

- 外部SimutransやMCP Gatewayを必要としない
- 既存の保存データ、バイナリ、paksetからマップを生成できる
- 乗り物位置APIを呼ばない
- SSEを起動しない
- 従来方式の`scrot`をMCP非対応バイナリ向けフォールバックとして残す
- MCP対応バイナリでは同じ`service-capture`内から`localhost`のMCPを使用できる

「軽量」はSimutransを起動しないことではなく、常駐Simutrans、Gateway、乗り物ポーリングを必要としないことを意味する。

## CityView側の変更点

### Backend API

マップメタデータの`/api/maps`へ次を追加する。

```json
{
  "dynamic": {
    "available": true,
    "vehicles_stream": "/api/maps/12/vehicles/stream",
    "coordinate_system": "cityview-image-pixels",
    "tile_size": 512,
    "max_zoom": 18,
    "image_origin_x": 40960,
    "image_origin_y": 0,
    "capture_revision": "job-45123"
  }
}
```

マップ生成時に次のモードを選択可能とする。

```json
{
  "capture_source": "embedded",
  "dynamic_vehicles": false
}
```

```json
{
  "capture_source": "external",
  "gateway_url": "https://simutrans-gateway.internal",
  "gateway_map_id": "main-network",
  "dynamic_vehicles": true
}
```

各値の役割:

| 項目 | 意味 |
|---|---|
| `capture_source` | `embedded`: CityView内で一時起動、`external`: 外部Gatewayを利用 |
| `gateway_url` | 外部GatewayのベースURL。`embedded`では不要 |
| `gateway_map_id` | Gateway側で区別するSimutransワールドID |
| `dynamic_vehicles` | SSEと編成位置表示を有効にするか |

`embedded`では常に`dynamic_vehicles=false`とし、軽量な静的マップ生成だけを行う。`external`でも`dynamic_vehicles=false`を選べ、外部Simutransから画像だけ生成することを可能にする。

`dynamic.available=false`の場合、ブラウザはSSEを開始せず従来の静的地図だけを表示する。MCP対応がない既存バイナリでも静的閲覧を壊さない。

Backendは外部GatewayのAPIを必要に応じて呼び、SSE接続を無制限にGatewayへ中継しない。Gatewayの最新スナップショットをBackend経由で各ブラウザへ配信する。接続数が増えた場合もSimutransへのMCPポーリング数はマップごとに1つだけとする。

### Browser

現在の`index.html`へ次の機能を追加する。

1. `/api/maps`の`dynamic.available`を確認
2. GeoJSON sourceとsymbol/circle layerを追加
3. `EventSource`で最新スナップショットを購読
4. 画像ピクセルからWebメルカトル座標へ変換
5. `convoy_id`をキーに位置を更新
6. `requestAnimationFrame`で補間
7. マップ切り替え時にSSEをcloseし、marker sourceをリセット
8. タブが非表示の間は補間を停止し、再表示時に最新位置へ同期

初期段階では1編成1マーカーとし、会社色、車種アイコン、ポップアップは後段階とする。

## 障害処理

実装では次を明示的に扱う。

- MCP接続失敗: 指数バックオフで再接続し、公開APIは`available=false`または503として返す
- 認証なしのMCPを公開ポートへ出さない
- JSON失敗: 当該スナップショットを破棄し、直前の正常データを一定時間保持する
- `run_squirrel`タイムアウト: 次の呼び出しと重複させず、連続呼び出しを直列化する
- マップ再ロード: `convoy_id`命名空間が変わるためGeoJSON全体を入れ替える
- Gateway再起動: 最初の正常スナップショットを受信するまでマーカーを表示しない
- SSEタイムアウト: SSE heartbeatを送信し、ブラウザ側も`lastEventAt`で停止を検出する
- メモリ制約: PNG/base64をDBや長期キャッシュへ保存しない

## 実装段階

### `capture_screen`最小実装

最初に実装するMCP画像取得は、既存のPrefectフローや`POST /capture`の契約を変更せず、`service-capture`内部だけで方式を切り替える。`render_region`はこの段階では実装しない。

#### 処理フロー

```text
POST /capture
  ↓
GameProcessManager.ensure_running(config)
  ├─ `-mcp-port <固定ポート>`を付けて専用Simutransを起動
  └─ MCP initialize / ping
       ├─ 成功: mcpモード
       └─ 失敗: 既存のX11モード
  ↓
ScreenshotService.capture!(config)
  ├─ capture_screenロック取得
  ├─ mcpモード
  │   ├─ run_squirrel: gui.close_all_windows()
  │   ├─ run_squirrel: gui.set_zoom(zoom_factor)
  │   ├─ run_squirrel: gui.jump(coord(x, y))
  │   ├─ capture_redraw_wait_seconds待機
  │   ├─ capture_screen
  │   └─ base64 PNGをローカルファイルへ保存
  ├─ X11モード
  │   └─ 従来のxdotool / scrot処理
  ├─ 既存のcrop処理
  └─ 既存のstorageアップロード
```

移動、ズーム、再描画待ち、PNG取得の一連の処理は専用SimutransなのでGUI干渉はないが、キャプチャ間でカメラが変更されないよう既存の`CAPTURE_LOCK`内で直列実行する。

#### 最小のMCPクライアント

`service-capture`へTCPクライアントを追加する。MCP仕様全体の汎用実装は不要で、最低限次のJSON-linesリクエストとレスポンスを扱う。

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}
```

```json
{"jsonrpc":"2.0","id":2,"method":"ping","params":{}}
```

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "run_squirrel",
    "arguments": {
      "code": "gui.close_all_windows(); gui.set_zoom(3); gui.jump(coord(100, 200)); return \"ok\";"
    }
  }
}
```

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "method": "tools/call",
  "params": {
    "name": "capture_screen",
    "arguments": {}
  }
}
```

`capture_screen`のレスポンスにある`content[].type=="image"`の`data`をbase64デコードし、現在のrawスクリーンショット相当の一時ファイルへ保存する。

初期実装では永続接続を必須にせず、各MCPリクエストごとに`localhost:<port>`へ接続して1リクエスト・1レスポンスを処理してもよい。複数リクエストのための接続再利用は安定化後に行う。

#### 起動設定

`GameProcessManager`のSimutrans起動引数に次を追加する。

```text
-mcp-port 13354
```

MCPポートは`service-capture`の1プロセスにつき1Simutransなので、環境変数で上書きできる固定値でよい。

```text
SIMUTRANS_MCP_PORT=13354
```

既存のポート13353などSimutransネットワークポートと衝突しない値を選ぶ。Dockerのポート公開は不要で、`service-capture`内の`localhost`だけから接続する。

#### 方式の選択

最低限、次の3値を環境変数で持つ。

```text
CAPTURE_BACKEND=auto
```

| 値 | 動作 |
|---|---|
| `auto` | MCPが利用可能ならMCP。接続または初期化に失敗した場合はX11へフォールバック |
| `mcp` | MCP必須。利用できなければキャプチャを失敗させる |
| `x11` | 従来のxdotool/scrotだけを使う |

`auto`のフォールバックは起動時の機能判定だけに行う。画像取得途中でMCPが失敗した場合はそのリクエストを失敗させ、同じリクエスト内でX11へ切り替えない。途中切り替えはカメラ位置や部分画像の整合性を不明確にするためである。

#### ズーム値

現在の文字列ズームをSimutransの`set_zoom`引数へ変換する。

| CityView値 | `zoom_factor` |
|---|---:|
| `one_eighth` | 0 |
| `quarter` | 1 |
| `half` | 3 |
| `normal` | 6 |
| `double` | 9 |

この対応は既存のxdotoolズーム段数と一致させ、変換ロジックを`ScreenshotService`ではなく設定または共通ヘルパーへ置く。

#### 座標移動

`gui.jump(coord(x, y))`を使用する。これは`coord`の2D位置を受け取る現在のSquirrel APIである。高さはSimutrans側で対象座標の最低高度を使う。

MCPのスクリプトには固定化済みの数値だけを埋め込む。ユーザー入力の文字列をそのままコードへ連結しない。

#### cropと後段処理

MCP取得後の一時PNGは、従来の`ImageProcessor.crop_center_fixed!`へ渡す。以下は変更しない。

- `capture_width` / `capture_height`
- `image_width` / `image_height`
- `crop_offset_x` / `crop_offset_y`
- storageの`output_path`
- estimate、位置合わせ
- tile cut / merge / compress

位置推定は最小実装では削除しない。MCP化後に撮影座標の再現性を複数マップで確認してから削除を検討する。

#### 最小限のエラー処理

最低限、次を区別してログに残す。

- Simutrans起動失敗
- MCP接続タイムアウト
- `initialize`失敗またはMCP非対応
- `run_squirrel`エラー
- `capture_screen`エラー
- レスポンスにimage contentがない
- base64デコード失敗
- crop失敗
- storageアップロード失敗

MCPのタイムアウト時は同じ画像への二重実行を避け、Prefectの既存リトライへ失敗を返す。

#### 変更対象

- `service-capture/lib/game_process_manager.rb`
  - `-mcp-port`付きで起動
  - MCPの起動確認
  - 使用中の画像取得方式を保持
- `service-capture/lib/screenshot_service.rb`
  - `mcp` / `x11`の分岐
  - MCP移動・ズーム・画像取得
- 新規: `service-capture/lib/mcp_client.rb`
  - JSON-lines TCP通信
  - `initialize` / `ping` / `tools/call`
  - `capture_screen`のbase64デコード
- `service-capture/app.rb`
  - MCPクライアント生成と環境変数読み込み
- `compose.yml`
  - `CAPTURE_BACKEND`環境変数
  - `SIMUTRANS_MCP_PORT`環境変数

`CaptureConfig`、Prefect API、Backend API、画像タイルサービスは最小実装では変更しない。

#### 最低限の完了条件

次を満たせば`capture_screen`最小実装の完了とする。

- `CAPTURE_BACKEND=mcp`でSimutransを起動できる
- MCP経由で指定座標・ズームのPNGを取得できる
- 取得PNGを既存crop処理へ渡せる
- 既存のstorage、estimate、tileパイプラインまで通せる
- `CAPTURE_BACKEND=x11`で従来方式が動作する
- `CAPTURE_BACKEND=auto`でMCP非対応バイナリが従来方式へ移行する
- 位置推定は変更前と同程度以上の成功率で完了する
- MCPタイムアウトが既存Prefectリトライへ明示的に伝播する

この最小実装では、`render_region`、差分更新、外部常駐Simutransからの画像生成、MCPの外部公開、編成位置取得は対象外とする。

### 第0段階: 仕様の固定

1. SimutransへのMCP接続方法を`service-capture`内で検証
2. Squirrelで全編成と表示可能な属性を取得
3. `screen_x` / `screen_y`の既存タイルとのずれを実測
4. スナップショット頻度とメインループへの影響を計測

受け入れ条件:

- 1秒ポーリングでゲームの継続動作を妨げない
- サポート対象マップの静的タイルとマーカーの位置誤差を記録できる

### 第1段階: 1編成1マーカー

1. `convoy_id`を取得できるネイティブMCPツールまたはAPI追加
2. Gatewayがスナップショットを1秒ごとに正規化
3. 外部Gatewayの認証付きHTTPクライアントを追加
4. BackendにSSEプロキシを追加
5. MapLibreにGeoJSONマーカーを追加
6. 画像キャプチャは従来方式と外部Gateway方式の両方を維持

受け入れ条件:

- 既存の静的マップ閲覧とURL共有が動作する
- MCP停止時も静的マップが閲覧できる
- 外部Gatewayがない環境でも`embedded`モードでマップを生成できる
- 編成が増減し、マーカーIDが再利用ではなく明示的に更新される
- 1台でもプレイヤー名・路線名にクォートを含むケースで正しいJSONになる

### 第2段階: キャプチャAPIの置き換え

1. `service-capture`へMCPクライアントを追加
2. `embedded`モードで一時起動したSimutransの`localhost` MCPを使用
3. `external`モードでGatewayの画像APIを使用
4. `gui.jump` / `gui.set_zoom` / `capture_screen`で方式Aを実装
5. X11操作と`scrot`を不要にする互換設定を追加
6. MCP非対応バイナリでは従来方式へフォールバック
7. 画像取得結果が共通のタイル生成パイプライン入力形式と一致することを確認

受け入れ条件:

- MCP対応バイナリでX11入力操作を使わずタイルを生成できる
- 従来バイナリでは従来のキャプチャ方式が動作する
- 外部GatewayとCityView内一時起動のどちらでも同じタイル生成サービスを利用できる
- キャプチャ終了後に元の表示位置へ戻す、または専用プロセスとして影響を隔離する

### 第3段階: `render_region`

1. Simutransへ専用の`render_region` MCPツールを追加
2. 通常GUIから分離した領域描画を実装
3. 必要なoverscanと座標メタデータを返す
4. 座標推定を廃止し、正確なメタデータをタイル生成へ渡す

受け入れ条件:

- 同じ入力から同じ座標メタデータを返す
- 先頭・末尾・隣接領域で建物や樹木が欠けない
- 描画中の通常画面カメラやGUI状態が変化しない

### 第4段階: 差分更新

1. Simutransに変更タイルのrevision/dirty範囲を公開
2. 変更タイルと境界overscan領域だけを再描画
3. 影響する親タイルだけ再生成
4. `capture_revision`でブラウザとCDNキャッシュを更新

差分更新は現状のMCPには変更通知APIがないため、第1段階から先に実装しない。

### 第5段階: 詳細な乗り物表示

1. 先頭車両だけでなく編成内の各車両位置を公開
2. 車種別アイコン、会社色、方向を表示
3. クリック時に名称、速度、路線、会社を表示
4. 市民車や歩行者を別カテゴリとして追加する場合は専用のAPIを設計

## 変更対象

### Simutrans側

- `get_vehicle_snapshot` MCPツールまたはSquirrelの安定ID/移動量API
- 将来の`render_region`
- 将来のdirty-region/revision API
- MCP処理の実行時間計測

`run_squirrel`で任意処理できることは、公開APIの代わりにしない。名前やIDなどCityViewが依存する契約は、独立したMCPツールまたは明示的に公開されたSquirrel APIへ固定する。

### CityView側

- `service-capture`: `embedded`用MCPクライアント、MCP対応判定、静的画像フォールバック、外部Gateway画像クライアント
- MCP Gateway: 外部Simutransのlocalhost MCPへ接続し、固定API・認証・スナップショット集約を提供
- `backend`: SSEプロキシ、動的対応メタデータ
- `backend/public/index.html`: GeoJSON vehicle source、SSE、補間
- `prefect`: 画像座標メタデータのDB/タイル生成への伝播
- DB: 動的接続状態は永続化せず、必要なら最新ヘルス情報のみ

## セキュリティ

MCPは認証を持たず、`run_squirrel`でゲーム内部を操作できる。

- MCPはSimutrans側のループバックだけで待ち受ける
- Gateway以外からMCPポートへ到達させない
- 同じDockerネットワークだけでMCPへ到達できる構成にしない。GatewayはSimutransとnamespaceを共有するか、同一コンテナ/Podに配置する
- CityViewからGatewayへは認証済みHTTPSを使用し、Gateway URLやトークンをDBへ保存する場合はシークレットとして扱う
- DockerではMCPポートを公開しない
- CityViewの公開APIは読み取り専用のSSEだけにする
- 任意のSquirrelコード、MCPプロキシ、管理用パスを公開しない
- GatewayからSimutransへ渡すSquirrelは固定文字列を使用し、ユーザー入力をそのまま埋め込まない

## 結論

実装方針は次の二層構造とする。

```text
静的マップ: 既存タイル生成を維持し、後からMCP描画へ置き換える
動的オブジェクト: ネイティブMCPスナップショットを1秒ごとにSSE配信
```

`capture_screen`と将来の`render_region`は別物である。前者は現画面の内部PNG化で、後者は本設計に必要な任意領域レンダラーとして追加実装する。

利用モードは次の組み合わせとする。

| モード | 地図画像の取得元 | 乗り物表示 |
|---|---|---|
| 外部動的 | 別Composeの常駐Simutrans + Gateway | 有効 |
| 外部静的 | 別Composeの常駐Simutrans + Gateway | 無効 |
| 軽量静的 | CityView内で一時起動したSimutrans | 無効 |

最初に実装すべき範囲は、外部Gatewayの固定画像・車両API、CityView側のGatewayクライアント、SSE、MapLibreマーカー、および軽量静的モードとの分岐である。これによって外部Simutransを再利用でき、Gatewayを持たない環境でも従来どおりマップを生成できる。
