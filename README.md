# Bazzite Scheduler

Build workflows in Bazzite Desktop Mode and run them manually or on a schedule. Scheduled workflows use systemd user timers, so they can run after you close the app.

## Folder Actions

Create a **Folder Action**, choose a folder, and turn on **Watch this folder**. The workflow receives new files and folders after they stop changing. Items already in the folder when you turn on the watch are skipped. Use **More options** to change the wait time or include hidden and temporary files.

- Adding only a hidden file may leave the watch idle until another change wakes it.
- If a fixed drive under `/var/mnt` is remounted during a session, the watch may pick it up at the next login.
- Replacing an item with another item of the same name can go undetected.

## Removing schedules

Before uninstalling, choose **Remove All Schedules** from the app menu or run:

```sh
flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler schedules remove-all --yes
```

This removes the app’s systemd units, including the event watcher, and turns off schedules, folder watches, and event triggers. It keeps workflows and run history.

To stop just the event watcher before uninstalling, run `systemctl --user disable --now bazzite-scheduler-events.service`.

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

- Idle events and conditions are unavailable in Gaming Mode. Controller input is not read directly. A game or Steam that keeps the screen awake counts as activity. KDE idle detection remains unverified.
- App events detect apps launched through the desktop. Apps started from a terminal can be missed.
