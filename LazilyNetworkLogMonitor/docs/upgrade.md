## 0.1.1 からの更新

**更新前に旧GUIを閉じてください。** 現在の稼働状態を控え、ログが必要なら監視停止後に暗号化された保管先へデータフォルダ全体をバックアップしてください。旧DBのコピーは平文です。初回移行にはDBの数倍の空き容量が必要になることがあります。

以下は旧版の通信・エラー監視が両方稼働中の場合の例です。通常ユーザーの端末でDEBのあるフォルダから実行します。停止中の記録は残りません。

```sh
systemctl --user stop lazily-network-log-monitor-cleanup.timer lazily-network-log-monitor-cleanup.service lazily-network-log-monitor.service lazily-network-log-monitor-errors.service
sudo apt install ./lazily-network-log-monitor_0.1.2-1_amd64.deb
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
- トレイは通信・エラーサービスの起動時に表示されます。メニューで両サービスの状態を確認できます。ログイン時の自動起動を有効にした場合も通知します。デスクトップ環境と通知設定によっては表示されません。表示は最長約20秒遅れます。activeはサービスの稼働を表し、容量による記録休止は各画面で確認します。

```sh
lazily-network-log-decrypt report.json.lnl report.json
```

平文出力はGUIで暗号化を外し、確認してから保存できます。CLIの標準出力は平文です。詳細はSECURITY.mdを参照してください。
