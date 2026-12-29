# Lazily Network Log Monitor 0.1.4 試験版

[無料ダウンロード](https://github.com/lazillywalker/lazilysoft/releases/tag/LazilyNetworkLogMonitor-v0.1.4) · [動作報告・不具合報告](https://github.com/lazillywalker/lazilysoft/issues/new?template=lazily-network-log-monitor.yml) · [English](README.md)

## 0.1.4 トレイから監視を操作する

- **通信監視**と**エラー監視**を別々に開始・停止できます。開始には確認が必要です。保存済みの設定が使われ、期限切れの記録を整理する共通タイマーも有効になります。両方を個別に停止しても、再開できるようにアイコンは残ります。
- **全監視を停止して終了**は両方の停止を確認してからトレイを閉じます。失敗したら状態を確認し、再試行してください。
- **トレイを終了（監視は継続）**はアイコンだけを閉じます。監視サービスの起動時に再表示されます。
- トレイ操作では監視の自動起動設定を変更しません。次回ログイン時も停止したい場合は、メイン画面の設定で通信の自動起動をオフにし、「エラー履歴」で「記録停止」を押してください。共通タイマーは残ります。
- 通常はトレイを再起動しても、前回と同じ状態なら再通知しません。既に届いた通知は通知履歴に残ります。

## 0.1.2・0.1.3 からの更新

旧画面を閉じて、DEB を保存したフォルダで実行してください。監視データの形式に変更はありません。

```sh
sudo apt install ./lazily-network-log-monitor_0.1.4-1_amd64.deb
systemctl --user daemon-reload
systemctl --user restart lazily-network-log-monitor-tray.service
```

公開の報告欄にログや個人情報を添付しないでください。

自分のLinuxアカウントの接続履歴を保存し、あとから検索、集計、AI用の資料作成ができます。遮断機能や危険度の判定はありません。

## 0.1.1 からの更新

**更新前に旧GUIを閉じてください。** 現在の稼働状態を控え、ログが必要なら監視停止後に暗号化された保管先へデータフォルダ全体をバックアップしてください。旧DBのコピーは平文です。初回移行にはDBの数倍の空き容量が必要になることがあります。

以下は旧版の通信・エラー監視が両方稼働中の場合の例です。通常ユーザーの端末でDEBのあるフォルダから実行します。停止中の記録は残りません。

```sh
systemctl --user stop lazily-network-log-monitor-cleanup.timer lazily-network-log-monitor-cleanup.service lazily-network-log-monitor.service lazily-network-log-monitor-errors.service
sudo apt install ./lazily-network-log-monitor_0.1.4-1_amd64.deb
systemctl --user daemon-reload
lazily-network-log-monitor
```

キーリングの解除を求められたら確認します。初回起動時に既存の通信・エラーDBをそれぞれ変換します。旧版のまま開き直すことはできません。エラーが出たときはDBや鍵を消さず、キーリングと空き容量、旧版プロセスの停止を確認してください。旧版に戻すには旧版のバックアップを使用してください。

画面で履歴を確認したら、別の端末で先ほど稼働していたサービスだけ再開します。以下は両方とも稼働していた場合です。自動起動の設定は変更しません。

```sh
systemctl --user start lazily-network-log-monitor-cleanup.timer lazily-network-log-monitor.service lazily-network-log-monitor-errors.service
```

## 暗号化・操作履歴・通知

- キーリングに鍵を保存します。キーリングの鍵とデータフォルダのkey.idを失わないでください。自動ログインでキーリングが施錠されたままの場合は解除後に監視を再開します。鍵の取得に失敗した場合は記録を開始しません。
- 「操作履歴」でアプリ経由の閲覧、プレビュー、ファイル保存、設定変更、削除等を確認できます。OS上で行われた外部コピーは対象外です。
- GUIの保存は暗号化が初期値です。12文字以上の別パスワードを2回入力します。復元先には存在しないファイル名を指定してください。次の例で作成されるJSONは平文です。
- トレイは通信・エラーサービスの起動時に表示されます。メニューで両サービスの状態を確認できます。デスクトップ環境と通知設定によっては表示されません。外部からの変更は約20秒ごとに確認します。「稼働中」はサービスの稼働を表し、容量による記録休止は各画面で確認します。

```sh
lazily-network-log-decrypt report.json.lnl report.json
```

平文出力はGUIで暗号化を外し、確認してから保存できます。CLIの標準出力は平文です。詳細はSECURITY.mdを参照してください。

## 新規インストールと最初の確認

Linux Mint / Ubuntu amd64 のデスクトップ向けです。DEBを保存したフォルダで実行してください。

```sh
sudo apt install ./lazily-network-log-monitor_0.1.4-1_amd64.deb
lazily-network-log-monitor
```

1. 本体は一般ユーザーで起動します。インストールだけでは監視は始まりません。
2. 設定で保存日数、上限、自動削除、記録範囲を確認します。初期値は7日、500 MB、期限削除と容量による古い順の削除が有効です。
3. 「記録開始」を押します。ブラウザーなどで数秒以上の通信を行い、「検索」で一覧を更新します。既存の接続は初回観測以降の通信量を数えます。時刻と件数は最終観測基準です。
4. GUIを閉じても記録は続きます。停止するには「記録停止」を押します。ログイン時の自動起動は別の設定です。PCの起動直後やログアウト中の記録は保証しません。
5. 期間欄に 2026-12-01/2026-12-07 のように入力できます。1d は直近24時間、today は当日です。検索語は空白でAND、文字列は部分一致です。例は TCP WAN >1000 です。列見出しで並べ替え、左右ボタンで200件ずつ移動できます。
6. 「AI解析・出力プレビュー」で内容を確認してから保存します。仮名化は同じ出力内でのみ対応します。別々のファイルの仮名は比較できません。CSVは先頭2000件、他は上位集計と最大200件です。Local AI Talk等への受け渡しは手動です。

## ログの扱い

DBは ~/.local/share/lazily-network-log-monitor/network.sqlite3、設定はDB内です。出力は初期設定で同じ場所のexportsです。サービス診断は監視履歴とユーザーのjournalに残ります。ログの期限は接続行に適用されます。監視履歴250件、保守履歴100件、書き出したファイルは別管理です。通信履歴の全削除後も動作中なら次の観測から記録が再開されます。

日数0は期限なしです。容量制限は別に働きます。自動削除オフ、または容量時の削除オフで満杯になるとLIMITで停止します。上限はDBと関連ファイルの概算で、一時的に超えることがあります。空き128 MiB未満ではLOW DISKになります。空きを増やすか設定を調整してください。監視中は約1分ごと、停止中は有効なユーザータイマーで毎日確認します。ログアウト中は次のユーザーセッションまで保守が延期される場合があります。

## 調査と削除

```sh
systemctl --user status lazily-network-log-monitor.service
journalctl --user -u lazily-network-log-monitor.service -n 30
lazily-network-log-cli --period 7d --focus night --format md
lazily-network-log-remove
```

最後のコマンドは削除専用です。GUIを閉じ、一般ユーザーで起動してください。KEEPはデータ保持、DELETEは既定の出力フォルダも削除します。バックアップはホーム直下です。他の場所の出力や他ユーザーのデータは残ります。パッケージ自体はPC共通です。複数人で利用する場合は事前に各自で監視とタイマーを無効化してください。通常のapt removeはデータを保持します。DBを削除しても記録媒体からの完全消去は保証できません。

詳細な制約と検証範囲は KNOWN_ISSUES.md、TEST_REPORT.md、SECURITY.md に記載しています。
## 0.1.2 のエラー履歴

通信監視とは別に使えます。初期設定は停止です。従来のDBは引き継ぎます。

1. メイン画面上部の「エラー履歴」を開きます。標準は本人のjournal、保存30日、同じ発生元・PIDの前後30秒を記録します。本人以外の情報を含み得るカーネルとネットワークサービスの追加はオフです。
2. 必要なら日数（1〜3650）、関連ログ、システム対象を変更して「設定を保存」を押します。日数を短くすると期限超過分を削除します。
3. エラー画面の「記録開始」で、開始後に発生するエラーを収集します。次のログインからも有効です。過去のjournalは読み込みません。記録をやめるときは同じ画面の「記録停止」を押します。通信側の停止ではエラー監視は止まりません。
4. 分類を選び「検索」で一覧を更新します。発生元・分類・マスキング後の本文が同じ行をまとめ、保存中の発生回数を表示します。行を選ぶと最新の内容と関連ログが表示されます。発生直後は30秒ほど待って再検索してください。
5. 「AI解析・出力プレビュー」で現在の分類から直近200グループまでをJSON出力します。通信履歴は含みません。標準は発生元を仮名にし、本文と関連ログを除外します。本文が必要な場合だけチェックを付けてください。本文付きでは発生元も出力します。外部送信はありません。
6. 「エラー全削除」はエラーDBの記録だけが対象です。元のjournalや保存したJSONは消えません。エラーDBは ~/.local/share/lazily-network-log-monitor/errors.sqlite3 に保存されます。

取得できない場合は以下で確認します。

```sh
systemctl --user status lazily-network-log-monitor-errors.service
journalctl --user -u lazily-network-log-monitor-errors.service -n 20
```

エラー監視はsystemdのjournalに記録されたものだけが対象です。必要に応じ、監視を開始した後に次のコマンドで試験用のエラーを1件記録できます。OS側のjournalにも試験行が残ります。

```sh
printf '%s\n' 'Lazily test: DNS failed' | systemd-cat -t lazily-test -p err
```

