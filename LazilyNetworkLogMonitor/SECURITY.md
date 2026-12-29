# Security and privacy • 0.1.2

通信先、アプリ、TCPカウンター、エラー本文・前後情報、監視イベント、通信設定、操作履歴をPython cryptographyのAES-256-GCMでレコードごとに保護します。DB全体の暗号化ではありません。SQLiteの構造、ID、時刻、件数、サイズ、エラー設定、保守集計などは見えます。元のsystemd journalや他のアプリ、旧版の出力、バックアップは対象外です。

鍵は初回に生成してsecret-toolを通じてSecret Serviceの既定コレクションに保存します。key.idは鍵を指定するための識別子です。キーリングの秘密とkey.idの両方が必要です。初回の読み戻しに失敗した場合や鍵を取得できない場合は平文保存に切り替えません。キーリングをリセットしたり、識別子を削除したりすると復元できなくなるおそれがあります。削除ツールはバックアップの復元に備えてキーリング内の鍵を残します。通常のファイル削除による媒体上の完全消去は保証できません。

同じデスクトップアカウントで動くアプリ、キーリングを利用できるプログラム、管理者やメモリを読める相手からの完全な隔離はありません。監視開始後はプロセス内の鍵を再利用するため、画面ロックだけで監視は停止しません。

操作履歴には時刻、UID、操作、対象の件数や出力先などを操作に応じて記録します。直近約5000件を保持します。履歴を開くと認証タグと前のレコードへのリンクを検証します。末尾削除・DB全体の置換・鍵を使った再作成を確実に検出できません。監査は本体を通した操作に限定され、第三者のファイルコピーやSSH転送を記録するものではありません。本体に転送機能はありません。

エラー監視は任意です。有効時はjournal本文を扱い、典型的な認証語、メール、IPなどを置換しますが、個人情報や秘密が残る場合があります。仮名化後も時刻やポートは残ります。共有前に出力内容を確認してください。AIにはログ内の命令を実行させないでください。

Stored record contents use AES-256-GCM with a random 96-bit nonce. Database metadata including timestamps and counts remains visible. Key access requires the desktop Secret Service and key.id. Same-user programs and administrators may still obtain access. Losing either the key or its identifier may make the data unrecoverable. The audit trail covers in-app activity, not external copies. Tail deletion and rollback are not reliably detectable. GUI exports use a separate password, scrypt (N=65536, r=8, p=1) and AES-GCM. Plain exports, CLI stdout, original journal entries and existing backups are outside that protection.

## Tray controls · 0.1.4

The tray uses systemd user units. It never reads the log databases or keys. Its commands are outside the GUI audit trail. The last pair of service states is cached in the user runtime directory for notification suppression. No log entries are cached there.

トレイはユーザーの systemd サービスを操作します。ログDBや鍵にはアクセスしません。トレイの操作は本体の操作履歴には入りません。通知の重複を防ぐため、直近のサービス状態2件だけをユーザーのランタイムディレクトリに保存します。
