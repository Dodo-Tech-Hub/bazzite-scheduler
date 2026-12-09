# Bazzite Scheduler

Build workflows in Bazzite Desktop Mode and run them manually or on a schedule. Scheduled workflows use systemd user timers, so they can run after you close the app.

## Removing schedules

Before uninstalling, choose **Remove All Schedules** from the app menu or run:

```sh
flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler schedules remove-all --yes
```

This removes the app's systemd units and turns schedules off. It keeps workflows and run history.

If the app is already uninstalled, run these commands from your Bazzite user session. The commands check the Bazzite Scheduler ownership marker before removing each unit.

```sh
cd ~/.config/systemd/user || exit
for u in bazzite-scheduler-*.timer bazzite-scheduler-*.path bazzite-scheduler-*.service; do
    [ -f "$u" ] && [ ! -L "$u" ] || continue
    IFS= read -r marker < "$u"
    id=${u#bazzite-scheduler-}
    id=${id%.*}
    [ "$marker" = "# Managed by Bazzite Scheduler for workflow $id. Do not edit: the app rewrites this file." ] || continue
    systemctl --user disable --now "$u"
    rm -f -- "$u"
done
systemctl --user daemon-reload
```

## Known limits

- On the day the clocks go forward, a scheduled time that does not exist is skipped. When clocks go back, a repeated local time runs once.
- Gaming Mode and KDE Plasma still need desktop verification. Notification visibility can depend on the active session.
