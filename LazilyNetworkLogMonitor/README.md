# Lazily Network Log Monitor 0.1.4

**Free preview for Linux Mint and Ubuntu (amd64) · 無料試験版**

Review which apps connected to which IP addresses, group recurring journal errors and prepare a report for local or manual AI analysis. Collection is opt-in. The app does not upload your logs. Short connections and unconnected UDP may be missed.

通信先をアプリ別に確認し、繰り返すエラーをまとめて、AI解析用の資料を作成できます。監視は自分で開始します。ログの自動送信はありません。短い接続や未接続UDPは記録できないことがあります。

### Downloads / ダウンロード

- **[DEB · Install / インストール](https://raw.githubusercontent.com/lazillywalker/lazilysoft/LazilyNetworkLogMonitor-v0.1.4/LazilyNetworkLogMonitor/dist/lazily-network-log-monitor_0.1.4-1_amd64.deb)** — lazily-network-log-monitor_0.1.4-1_amd64.deb
- **[ZIP · Source, tests and build script / ソース・テスト一式](https://raw.githubusercontent.com/lazillywalker/lazilysoft/LazilyNetworkLogMonitor-v0.1.4/LazilyNetworkLogMonitor/dist/LazilyNetworkLogMonitor-0.1.4.zip)**
- [SHA-256 checksums / 照合用ファイル](https://raw.githubusercontent.com/lazillywalker/lazilysoft/LazilyNetworkLogMonitor-v0.1.4/LazilyNetworkLogMonitor/dist/SHA256SUMS-0.1.4.txt)

### Tray controls / トレイ操作

Start or stop each collector separately. Starting asks for consent and enables scheduled cleanup. **Stop all monitoring and quit** waits for both stops to succeed before closing the tray. **Quit tray** leaves collectors running. Individual stops keep the tray available for restarting. Tray commands preserve collector login preferences. Use the main window to change them. Repeated identical notifications are suppressed across tray restarts within the same user runtime.

通信監視とエラー監視を個別に操作できます。「全監視を停止して終了」は停止確認後にトレイを閉じます。「トレイを終了（監視は継続）」はアイコンだけを閉じます。トレイ操作では監視の自動起動設定を変更しません。

**From 0.1.2 or 0.1.3 / 0.1.2・0.1.3 からの更新**

Close the old GUI and run in the download directory. / 旧画面を閉じて、ダウンロード先で実行してください。

```sh
sudo apt install ./lazily-network-log-monitor_0.1.4-1_amd64.deb
systemctl --user daemon-reload
systemctl --user restart lazily-network-log-monitor-tray.service
```

### Before installing / 導入前の注意

Requires a desktop Secret Service keyring and systemd user session. Upgrading from 0.1.1 converts existing databases **one way**. Close the old GUI, stop the old services and back up your data securely first. Keep the keyring and `key.id`. Record contents are encrypted, but timestamps and counts remain visible. Mint tests used a test key. Live keyring unlock after reboot and Ubuntu compatibility still need confirmation.

デスクトップのキーリングとsystemdユーザーセッションが必要です。**0.1.1 の旧DBの変換は元に戻せません。** 更新前に旧画面と監視を停止し、安全な場所にバックアップしてください。キーリングと `key.id` は保管してください。記録内容を暗号化しますが、時刻や件数は見えます。Mintでは試験鍵で検証しました。再起動後の実際の鍵解除とUbuntuでの動作は未確認です。

[English guide](https://github.com/lazillywalker/lazilysoft/tree/main/LazilyNetworkLogMonitor) · [日本語の導入・更新手順](https://github.com/lazillywalker/lazilysoft/blob/main/LazilyNetworkLogMonitor/README_ja.md)

### [Share a test report / 動作報告を送る](https://github.com/lazillywalker/lazilysoft/issues/new?template=lazily-network-log-monitor.yml)

Working setups and bug reports are both welcome. Please include your OS, desktop, CPU and memory usage, storage after seven days, and what happened after reboot. **Issues are public. Never attach logs, databases, keys, exports, IP addresses or screenshots with personal details.**

正常に動いた場合もぜひお知らせください。OS、デスクトップ、CPU・メモリ使用量、1週間の保存容量、再起動後の状態が参考になります。**Issuesは公開されます。生ログ、DB、鍵、出力ファイル、IPアドレス、個人情報のある画像は投稿しないでください。**


[Security / 保護範囲](SECURITY.md) · [Test report / 試験結果](TEST_REPORT.md) · [Limitations / 制約](KNOWN_ISSUES.md)

## Installation and usage

Personal Linux connection history with GTK3, SQLite and offline reports. For amd64 Mint and Ubuntu desktops with systemd user sessions. See README_ja.md for the Japanese guide.

Run bash build.sh (requires dpkg-deb and zip), then sudo apt install ./dist/lazily-network-log-monitor_0.1.4-1_amd64.deb. Launch lazily-network-log-monitor as your normal desktop user. Review settings, press Start, then Search. The window can close without stopping the service. Login startup is optional. The daily cleanup timer remains active after Stop. Default retention is 7 days and 500 MB with oldest-first rotation. Turn off automatic deletion to pause at the limit. Exported files are separate.

Only observed sockets for the current UID are stored in ~/.local/share/lazily-network-log-monitor. Short flows and unconnected UDP may be absent. TCP counters are estimates. No payload inspection, automatic upload or integrated AI. Preview pseudonymized reports before sharing. Run lazily-network-log-cli --help for offline queries. Run lazily-network-log-remove as the desktop user to stop, optionally back up and remove. See SECURITY.md, KNOWN_ISSUES.md and TEST_REPORT.md before using.

## Errors in 0.1.2
Open Errors. The separate collector is off by default. Start enables it now and at login. Stop disables it. It only follows new journal entries from your UID, optionally readable kernel and selected network services. Default retention is 30 days in errors.sqlite3. Optional same-process context spans 30 seconds before and after. Search refreshes grouped results. Select a row for details. JSON omits messages by default. Review before sharing, sensitive data can remain. See KNOWN_ISSUES.md for limits.

## Upgrades from 0.1.1 and encryption
Close the old GUI and stop the network, errors and cleanup user units before upgrading. Back up the old folder on encrypted storage. Install the DEB, run systemctl --user daemon-reload and open the GUI to migrate. Restart only previously running services. Record contents use AES-GCM, while timestamps and counts remain visible. Keep the desktop keyring and key.id. The audit page covers in-app actions. Tray status requires indicator support. Decrypt password-protected GUI exports with lazily-network-log-decrypt input.json.lnl output.json. CLI output is plaintext.
