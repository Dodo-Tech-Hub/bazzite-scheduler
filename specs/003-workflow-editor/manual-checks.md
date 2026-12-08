# Owner desktop checklist for 002 and 003 (Bazzite GNOME)

Everything else was run by the agents. These checks need a person at the Bazzite GNOME desktop because they involve clicking, typing, real drags, Orca, or looking at the screen. Task ids are from [tasks.md](tasks.md) and [../002-action-library/tasks.md](../002-action-library/tasks.md). Write each result (pass, or fail with what you saw) under "Results" at the end, or give them to the coding agent to record.

The current 003 build is already installed. Setup, once, in a desktop terminal (Ptyxis):

```bash
BS="flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler"
```

Test workflows for the 002 checks are already in the store (fixture ids `c3d4e5f6-0002-4000-8000-0000000000NN`, see [../002-action-library/manual-checks.md](../002-action-library/manual-checks.md)). Test folders are under `~/bs-test/` and can be deleted afterwards.

## About 20 minutes: the app

1. **T183, T200 start:** open the app grid and find "Bazzite Scheduler" with its icon (blue square with three bars). Start it. Start it again from the grid: the same window comes to the front, no second window.
2. **T200, T127 build a workflow with the mouse:** New Workflow, choose Manual. Drag "Get Specified Files" from the library onto the canvas, then "Copy Files", then "Display Notification". Pick a file and a destination folder (e.g. `~/bs-test`). Drag the third card by its header above the second, then back. Open the Variables tab, add a variable, and drag it into the notification's Message field: it inserts `${name}`. Press Run: the cards show Done, the log fills, a notification appears.
3. **T127 long list:** Import `tests/fixtures/workflows/ui/100-cards.json` (main menu, Import). Drag a card by its header down toward the bottom edge: the list scrolls by itself.
4. **T201:** Run a workflow and switch to another app before it ends (for a slow one, add a Pause or a Run Shell Script with `sleep 5`): a desktop notification shows the result.
5. **T202:** with a workflow open in the editor, in the terminal run `$BS list` to find its id, then `$BS run <id>` for a slow workflow: the editor shows "Running from Command line" and the run selector lists it. Press Stop in the editor: the run ends as stopped.
6. **T203:** start an editor run of a slow workflow and close the window: "Stop the run and close?" appears. Choose Stop and Close. Reopen the app: the last run shows result stopped.
7. **T170:** with the editor open, switch Settings > Appearance between Light and Dark: every region follows. Turn on Settings > Accessibility > Large Text: the layout switches to the narrow form earlier instead of clipping. Turn Large Text off again.
8. **T171:** resize the window to about 1280x800 and then to about 600 px wide. At 1280x800, the library, the type header, two cards, the bottom pane and the status line are visible together. At 600 px, the library becomes a sidebar (F9 or the sidebar button). Take a Print Screen of each.
9. **T169 keyboard and Orca:** using only the keyboard (Tab, arrows, Enter, Ctrl+F, Ctrl+Z, Delete, Ctrl+?), build and run a 2-action workflow. Then turn on Orca (Super+Alt+S) and repeat: controls are read by name, cards read their position, title and state, and run results and toasts are read once. Turn Orca off (Super+Alt+S).

## About 10 minutes: 002 dialogs (open tasks T067–T071, T099)

10. **T068:** `$BS run c3d4e5f6-0002-4000-8000-000000000006` (us3-game). A dialog asks "Close the browser and start the game?". Press Cancel: exit code 4 (`echo $?`). Run again and close the dialog with the window's X: exit 4. Run again and press Continue: it tries to quit the test app and starts Steam game 1245620 (Elden Ring's store id; if it isn't installed Steam just shows its page). Close Steam afterwards if it opened.
11. **T067:** in the editor, make a workflow with Launch Application set to "A Steam game" and the App ID of a game you have installed: Steam starts it and the run returns at once. Then a workflow with Open URL fed by Text `steam://store/1245620` and one with `https://example.com`: the Steam store page and the browser open.
12. **T069:** make a workflow with Ask for Text, Hide typing on. Run it, type `s3cr3t`, press OK. Then run `grep -r s3cr3t ~/.var/app/io.github.dodotechhub.bazzitescheduler/.local/state`: it prints nothing.
13. **T071:** `systemd-run --user --wait --collect $BS run c3d4e5f6-0002-4000-8000-000000000006`. The dialog appears. Note whether it got keyboard focus by itself (yes or no), then press Cancel.
14. **T099:** in the editor, make a workflow: Get Specified Files (any file), then Loop with "Ask to continue each time". Run it. Press Continue twice: the loop repeats. Press Stop: the run goes on and finishes with the input.

## Optional

- **T204** usability test: five people who have not seen the app build and run "choose files, copy them to a folder, show a notification" in under 5 minutes without help. At least four must succeed. Can be done later, before v0.1.0.

## Results

(fill in, or give the results to the coding agent)
