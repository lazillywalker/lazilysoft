# 0.1.0 試験記録　2026-12-29

Linux Mint 27 環境（7.0.0-56-generic、一般ユーザー、一時HOME、DEB展開）で tests/check.py の7件が成功しました。tests/gui_check.py でGTKの主画面生成、設定・出力・監視履歴ダイアログの開閉、期間選択と直接入力を確認しました。systemd-analyze --user verify でユニット定義を確認しました。インストール、実際のサービス登録や設定変更は行っていません。

Debian 13 の隔離環境では /proc 代替方式で同じ7件が成功しました。tests/session.py では一時DB、ループバック接続を使用し、監視プロセスの開始、記録、SIGTERM終了を確認しました。

| テスト | 確認した内容 |
|---|---|
| test_live | IPv4 TCP、接続済みIPv4/IPv6 UDPとPID。MintではTCP 4バイト送信と終了通知 |
| test_bytes | 合成データによる差分、終了、複合検索 |
| test_expire | 期限超過データの保持と削除 |
| test_cap | 10 MB上限で削除無効時のLIMITと有効時の削除 |
| test_mask | 4形式の仮名化、CSVの先頭記号対策 |
| test_exclude | ループバック・CIDR除外 |
| test_validation | 不正な日数・IP入力の拒否と設定保存 |

未検証項目は実インストールと削除、再起動・ログアウト・復帰、タイマーの実発火、長期連続稼働、CPUとメモリ目標、実際の低空き容量、DB破損、VPN、負荷時の欠落率、全翻訳の実画面、Mint 22.x、Ubuntu 24.04/26.04です。試験結果は全通信の捕捉を保証しません。

ソースのルートから一般ユーザーで実行します。

```sh
/usr/bin/python3 tests/check.py -v
/usr/bin/python3 tests/session.py
/usr/bin/python3 tests/gui_check.py
systemd-analyze --user verify packaging/*.service packaging/*.timer
```

# 0.1.1 試験記録　2026-12-29
Mint実機の一時フォルダにDEBを展開し、tests/check.py 7件と tests/error_check.py 6件が成功しました。GTKのエラー画面、分類、プレビュー、既存画面の起動とsystemdユニットの定義も確認しました。追加6件は合成データによる前後30秒とPIDの判定、同一内容集計、UIDとシステム対象の制限、伏字と標準出力の本文除外、期限削除、模擬ストリームからの収集・終了です。
Debianの隔離環境でも同13件と通信監視の開始停止が成功しました。旧コードで作成した一時DBを新コードで開き、既存設定と監視イベントを読み出し、新しいDBの初期値を確認しました。
実際のjournalの継続購読、DEBのインストールと更新操作、サービスの有効化、実再起動、実機の障害発生、全秘密情報の除去は検証していません。

追加テストは /usr/bin/python3 tests/error_check.py -v で実行できます。

# 0.1.2 試験記録　2026-12-29

Mint 27の一般ユーザー、一時HOME、DEBを一時展開して確認。check.py 7件、error_check.py 6件、secure.py 3件が成功。GTK主画面、設定、履歴、監査、エラー、プレビューの起動、systemd定義、トレイモジュールの読み込みとサービス状態取得も確認。key_test.pyで代替コマンドを使った鍵の再取得・取得失敗、latency.pyで15秒時点と接続消失時の保存を確認。既存のキーリングや実データは変更していません。

Debian隔離環境でもこれらの非GUIテストとsession.pyを実行。さらに0.1.1の実コードで生成した試験用通信・エラーDBを変換し、設定と通信先・エラー内容を読み出し、変換後のファイルに指定した平文サンプルがないことを確認。パスワード出力の往復、誤パスワードの拒否、監査レコード変更の検出もテスト。

## 保存処理の比較

Mintの同一一時環境で、合成TCP接続100本を1秒刻みで120回更新。時刻を進めて実行し最終送受信合計を検証。各版1回、暗号化には試験鍵を使用。

| 指標 | 0.1.1 | 0.1.2 |
|---|---:|---:|
| COMMIT回数 | 120 | 9 |
| CPU処理時間 | 101.8 ms | 50.9 ms |
| ピークRSS | 24480 KiB | 30376 KiB |
| 最終WALサイズ | 1054752 B | 247232 B |

WALサイズは累積書き込み量ではありません。一時領域でwrite_bytesは両方0のため実SSD書き込み量は未測定。上記は保存処理だけであり、常駐CPU使用率やトレイ、journalctl、エラー収集などを含む合計メモリを示しません。常駐30MB以下の目標は未確認です。

未検証項目はDEB実インストール、実キーリングへの登録と自動解除、実ユーザーDBの移行、再起動、トレイの実表示と通知、長時間運用、実機のSSD書き込み量、Ubuntu実機です。

再現はソースのルートで /usr/bin/python3 tests/bench.py を実行。旧版の比較には引数に0.1.1のsrcディレクトリを指定します。テストのisolated.pyは試験専用鍵を使い、DEBには含まれません。

## 0.1.4 トレイ

Debian 13 で tests/check.py、error_check.py、secure.py、tray_check.py の計26件が成功しました。tests/session.py と tests/key_test.py も実行しました。Xvfb で tests/gui_check.py の画面操作と tests/tray_gui_check.py の GTK 3 / Ayatana メニュー操作を確認しました。

個別の開始・停止、開始のキャンセル、全停止時の一部失敗と再試行、トレイだけの終了、遅延した状態取得、トレイ再起動時の通知抑制を確認しました。トレイのサービス操作と通知送信にはテスト用の代替処理を使っています。Cinnamon Wayland の実パネル、実際の systemd ユーザーサービスの切り替え、通知履歴の表示は未検証です。
