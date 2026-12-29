# 0.1.0 — Initial preview, user-session monitoring and offline reports

# 0.1.1
Separate opt-in error service, bounded context, grouped history, retention, masked JSON preview and independent deletion.

# 0.1.2
Batch active socket updates every 15 seconds, flush on observed close, disappearance and normal stop. Protect record contents with AES-GCM and desktop keyring. Add encrypted exports and restore CLI, authenticated in-app audit log, indicator and service notifications. Daily maintenance timer. Database conversion is one-way.

# 0.1.3 — Tray hotfix (preview)
- Quit the tray independently of both collectors. Restart the tray with
  `systemctl --user start lazily-network-log-monitor-tray.service`.
- Check GTK display availability before icon creation. Limit startup retries.
- Run service checks outside the GTK main loop and handle timeouts.
- Cinnamon Wayland panel behavior still needs testing on a real desktop.
