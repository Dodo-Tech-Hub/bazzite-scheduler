# macOS Automator: features, UI, and mechanism (research for a Linux/Bazzite clone)

Evidence labels used below: **[observed]** means read directly from files on this Mac (plists, nibs, loctables, strings).
**[inferred]** means deduced from class names, selector names, or sample workflows, and not confirmed by running code.
**[general]** means common knowledge about macOS that was not verified on this machine.
Subject: Automator.app 2.10 (build 523) on macOS 14.5 (Darwin 23.5, arm64).

## 1. Summary

1. Automator is a visual builder for linear pipelines: a workflow is an ordered stack of action cards, and each card's output feeds the next card's input.
2. An action is a plug-in bundle (`.action`) described by an Info.plist (name, category, accepted and provided types, default parameters, required resources) plus a nib for its option UI and a code class that implements one "run with input" method.
3. A workflow is a property list (`document.wflow`) holding an `actions` array, a `connectors` dictionary (UUID to from/to action UUIDs), a `variables` array, a `workflowMetaData` dictionary, and window `state`.
4. Data passing is typed: each action declares accepted and provided types (UTI-style identifiers, `*` for any, a container of List or Single, and an optional flag), and mismatches are bridged by small "conversion actions" (`.caction`).
5. The workflow type (`workflowTypeIdentifier`) decides how the workflow is triggered: plain workflow, Application (stub app copy), Quick Action/Service (NSServices entry), Folder Action (a launchd agent dispatcher), Calendar alarm, Print plugin, Image Capture plugin, Dictation Command.
6. Execution is done by a runner object that queues actions on an operation queue, converts data between actions, supports pause, step, stop, and loop, and logs each action with a duration; runs can be local or sent to an XPC runner service.
7. The Run Shell Script action passes input either to stdin (one item per line) or as positional arguments, using a per-shell table in `Shells.plist`.
8. The window is a two-level split view: library (Actions and Variables tabs, categories, search, description pane) on the left, workflow canvas on top right, log and variables tabs on the bottom right, with a Record, Step, Stop, Run toolbar.
9. On Linux, the natural mapping is a JSON workflow file, a GTK4/libadwaita editor, a headless runner CLI, and systemd user timers and path units for the Calendar and Folder triggers; Quick Actions map to Nautilus scripts and KDE service menus.
10. There is no Linux equivalent of Apple Events app scripting, Watch Me Do UI recording, Dictation commands, Print plugins, or a system-wide Services menu, so the MVP should drop them.

## 2. Method

Everything below is static analysis. No Automator GUI was started and no workflow was executed.

### Inspected

- `/System/Applications/Automator.app`: Info.plist (document types, UTI declarations, NSServices), 11 compiled nibs in `Base.lproj`, loctables (English strings were read from the `en_GB`/`en_AU` entries since this OS stores loctables keyed by locale), Mach-O ObjC metadata.
- `/System/Library/Frameworks/Automator.framework`: Info.plist, 15 nibs, loctables, `Resources/AMQualifiers.dict`, the five XPC services and their Info.plists and entitlements. The framework's own Mach-O is not on disk (it lives in the dyld shared cache), so ObjC metadata for it was recovered by running `strings` over the arm64e shared cache and filtering for `AM*`, `com.apple.Automator.*`, and `FolderAction*` symbols (class and selector names only).
- `/System/Library/Automator/*.action` (227 action bundles plus 22 `.caction` conversion actions plus 7 `.definition` bundles): all Info.plists were parsed in bulk; about 20 were examined in detail, including `Run Shell Script` (its `Shells.plist`) and `Automator.definition/Contents/Resources/definition.plist`.
- `/System/Library/CoreServices`: `Automator Application Stub.app`, `FolderActionsDispatcher.app` (plus `/System/Library/LaunchAgents/com.apple.FolderActionsDispatcher.plist`), `Automator Installer.app`.
- `/usr/bin/automator` (CLI): `strings`, `otool -L`, the man page.
- Workflow samples: 30 `document.wflow` files, including system Quick Actions in `/System/Library/Services`, library examples in `/Library/Application Support/Apple/Automator/Workflows`, and dictation workflows inside `DictationServices.framework`. A few user-authored workflows on this Mac were read for schema shape only (key names and types); their content is not reproduced here.
- Note on a missing item: there is no `Automator Launcher.app` on macOS 14.5. The launcher role is played by `Automator Application Stub.app` plus the `automator` CLI.

### Commands that worked

- `rea decode-interface-builder /System/Applications/Automator.app --json`: decoded all 11 app nibs (objects, outlets, target-action selectors, custom class names, split view autosave names). Worked in under a minute.
- `rea decode-interface-builder <fake .app>`: the command only accepts an `.app` layout, so a copy of the framework `Resources` folder plus `Info.plist` was assembled into a throwaway `AMFw.app` in the scratchpad; this decoded all 16 framework nibs (library view, action view, results view, service header, variables editor, and others).
- `rea inspect-artifact /usr/bin/automator --json`: worked (identifies a universal Mach-O, arm64 slice); little extra value beyond `otool`.
- Stock tools that worked: `plutil -p`, `plutil -convert json`, `otool -L`, `otool -ov` (on Automator.app's own binary only), `strings`, `codesign -d --entitlements`, `man automator`, `find`.

### What failed or was unavailable

- `rea analyze /System/Applications/Automator.app` failed with a timeout after 120 s (`cleanup_incomplete`, waiting for a Hopper bridge). It needs Hopper, and REA's launcher tried to start `/Applications/Hopper Disassembler v4.app`. If a Hopper window or document is lingering on this Mac, it should be closed by hand. The command was not retried.
- `rea doctor` reports no Ghidra, IDA, or JADX; native decompilation is unavailable, so method bodies were not read. Everything about runtime behavior is therefore [inferred] from names, strings, and sample data.
- `otool -ov` on the framework is impossible (dyld shared cache). The `strings` approach gives selector names, not behavior.
- Exact semantics of "Ignore this action's input" and the on-disk storage of a text variable's value were not observable in the samples.
- Raw scratch outputs (nib JSON, action table, cache string extracts) are in `/private/tmp/claude-501/s/469314198724/scratchpad/automator/`.

## 3. Concepts and data model

### 3.1 Vocabulary

- **Workflow**: an ordered list of actions plus metadata. Stored as a bundle directory `Name.workflow` (or inside an `.app` for Application type).
- **Action**: one step. Two levels exist: the *definition* (the `.action` bundle, i.e. the palette entry) and the *instance* (an entry in the workflow's `actions` array, which embeds a full copy of the definition's metadata plus the user's parameter values).
- **Parameters**: the user-editable options of an action (shell script text, folder path, checkbox states). Stored as a flat dictionary `ActionParameters` keyed by parameter name.
- **Input and output**: each action receives one input value (a list of items) and produces one output value. The very first action receives the workflow's own input (from the trigger).
- **Connector**: an explicit link from one action to the next. Connectors are stored separately from the action list, but in every sample they form a simple chain that matches the visual order.
- **Variable**: a named value stored in the workflow and referenced by UUID. Variables can be read and written by actions and embedded in text parameters.
- **Conversion action**: a tiny hidden action used to turn one type into another between two connected actions.
- **Workflow type** (a.k.a. "personality"): chooses the file layout, header bar, save location, trigger, and which metadata keys apply.

### 3.2 Action definition (Info.plist keys) [observed]

| Key | Meaning |
|---|---|
| `AMName`, `AMDescription` | Display name; description is a dictionary of summary, input, result, options, requires, note, alert, and related-actions texts. The description pane in the library renders these. |
| `AMCategory` | One category identifier, or a list (e.g. a trash action sits in both Utilities and Files and Folders). Conversion actions use a separate marker value (a converter/filter category) so they are not listed in the library. |
| `AMApplication` | The primary app or system component the action drives (Finder, Safari, Automator, System, Spotlight...). Used for "Arrange actions by application". |
| `AMAccepts` | Input contract: `Container` (List or Single), `Optional` (boolean), `Types` (array of type identifiers). Absent for pure generators. |
| `AMProvides` | Output contract: `Container`, `Types`. Absent for pure sinks (e.g. eject, move to trash). |
| `AMDefaultParameters` | Initial `ActionParameters` values. |
| `AMIconName`, `AMKeywords` | Icon name and search keywords (keywords are localised and searched by the library search field). |
| `AMCanShowWhenRun`, `AMCanShowSelectedItemsWhenRun` | Whether the "show this action when the workflow runs" option, and its "only selected items" refinement, are offered. |
| `AMRequiredResources` | Preconditions such as an application bundle id and minimum version, a file, or a license. Checked when the action is loaded. |
| `AMWarning` | A suggested safer action to insert before this one, with button labels (used for destructive actions). |
| `AMDeprecated`, `AMDReplacementActions` | 19 shipped actions are flagged deprecated; the UI refuses to insert them and points at replacements. |
| `AMGenericAction` | Marks actions that stand in for an app-specific variant. |
| `NSPrincipalClass` | The code class that implements the action. Most are Objective-C bundles subclassing a shared base; script-based actions use an AppleScript base class. |

Action bundles contain `Contents/Info.plist`, a `Contents/MacOS` binary, `Contents/Resources/Base.lproj/main.nib` for the options UI, and `main.loctable` for UI strings.
The built-in library holds 227 plain actions and 22 conversion actions in `/System/Library/Automator`; user and third-party actions are searched in the standard action locations (cached in plists named `actionCache-*`). Only the system folder exists on this Mac.

### 3.3 Action instance in a workflow [observed]

Each element of `actions` is a dictionary with a single `action` key whose value contains:

- Identity: `UUID` (the card), `InputUUID` and `OutputUUID` (the two connection points), `BundleIdentifier`, `ActionBundlePath`, `Class Name`, `ActionName`, `CFBundleVersion`, `AMActionVersion`.
- Contract snapshot: `AMAccepts`, `AMProvides`, `Category`, `Application`, `Keywords`, `CanShowWhenRun`, `CanShowSelectedItemsWhenRun`, `AMRequiredResources`.
- Values: `ActionParameters` (name to value), `ActionRuntimeParameters`, `AMParameterProperties` (per-parameter UI metadata such as "is path popup", bound variable UUID, selected variable UUID), `arguments` (legacy declaration of parameters: name, default, required, type, uuid), `AMBindings` (the UI row/group structure of the options view).
- Presentation: `isViewVisible`, `location` (x and y on the canvas; only present for some), `nibPath`.
- Run-time options: `ShowWhenRun`, `ShowOnlySelectedItemsWhenRun`, `SelectedShowWhenRunItemNames`, `conversionLabel`.

Not observed in any sample: a stored flag for "Disable" or "Ignore input" (the framework has `isDisabled`/`ignoresInput` properties, so the flags exist but were never set in the samples, or are stored under keys that did not appear).

### 3.4 Workflow document (`document.wflow`) [observed]

Top-level keys: `actions` (array), `connectors` (dictionary), `variables` (array), `workflowMetaData` (dictionary), `state` (UI state), `AMDocumentVersion` ("2" for workflows; the app's own Info lists "1" for the document class), `AMApplicationVersion` and `AMApplicationBuild` (the editor that saved it), `AMWorkflowOptions`, `WorkflowIsShared`.

- `connectors`: map of connector UUID to `{from, to}`. In all samples both strings have the form "UUID - UUID" where both halves are the action `UUID` of the source or target card. A chain of N cards has N-1 connectors; fan-out was never seen.
- `variables`: array of `{UUID, identifier, name}` where `identifier` is the variable kind (e.g. a Storage variable named "Result").
- `workflowMetaData` always has `workflowTypeIdentifier`. For Quick Actions it also has: `serviceInputTypeIdentifier` and `serviceOutputTypeIdentifier` (text, file system object, image, movie, "nothing", address, URL...), `serviceProcessesInput` (whether the selected content is replaced by the output), `serviceApplicationBundleID` / `serviceApplicationPath` (limit to one app, empty for any), `useAutomaticInputType`, `presentationMode`, `systemImageName`, `backgroundColor`/`backgroundColorName`. Older keys without the `service` prefix also appear.
- `state`: saved window geometry and the four library split-view layouts (actions major/minor, variables major/minor), the editor split views (major and minor), scroll position, and the selected log tab. This is editor chrome only and is not needed by a runner.

### 3.5 Type system [observed + inferred]

- Type identifiers are UTI-style strings. The app exports about 56 of them, including `com.apple.cocoa.string` (text), `com.apple.cocoa.path` (file and folder paths, conforms to string), `com.apple.cocoa.url`, `com.apple.cocoa.data`, `com.apple.cocoa.attributed-string` (rich text), `com.apple.applescript.object` ("Anything"), the alias-object family (image, movie, PDF), and per-app object types (mail message, calendar event, contacts person, music track, and so on). Standard public UTIs (`public.image`, `public.movie`, `public.text`, `public.directory`, `public.audio`, `com.adobe.pdf`) are also used.
- `Automator.definition/Contents/Resources/definition.plist` maps type identifiers to the plural human names shown in the UI ("Files/Folders", "Image files", "Text", "URLs").
- Conformance is hierarchical (`cocoa.path` conforms to `cocoa.string`, per-app object types conform to `applescript.object`), and `*` is a wildcard accepted by generic actions such as Filter Items and View Results.
- The connector object has fields for a list of candidate conversions, a selected conversion, a conversion error, and an `isValid` check. The registry loads conversion actions separately from regular actions, and the runner logs a distinct "conversion from X to Y" success/failure. From this, the matching rule is [inferred]: if the provided type conforms to an accepted type, data passes unchanged; otherwise a chain of `.caction`s is searched; if none exists, the connection is flagged invalid in the UI and the run reports a conversion failure.
- Conversion examples shipped: string to data and back, finder object to alias and back, URL to feed, feed to articles, mailbox to messages, playlist to songs.
- The first action's accepted type is also used to infer the workflow's input type ("automatically guessed input type" exists in the workflow class), which fills the Quick Action header.

### 3.6 Variables [observed + inferred]

- Variable kinds ("templates" in the variable library): Text, Path, Storage, AppleScript, Shell Script, Current Date, Current Time, each created through a small editor window (name, value, path popup, date format builder, shell or script text).
- About 45 built-in read-only variables: user folders (home, documents, downloads, desktop-style folders, applications, library, movies, music, pictures, public, sites, utilities, users, shared, scripts), identity (user name, short name, full/first/last name, home email, home phone, home page), system (computer name, host name, IP address, OS version, uptime), time (current date parts: year, month, day, weekday, time), and random identifier and random number.
- Use: drag a variable into a text or path parameter (rendered as a token inside a token field), or use the Set Value of Variable and Get Value of Variable actions. Both reference the variable by UUID. Set Value stores its input into the variable and passes the input through unchanged; Get Value returns the stored value (generic types).
- Command-line `-D NAME=VALUE` sets a variable by name before the run; the workflow class has a "set value for variable with name" method.
- Variables are scoped to one workflow; there is no global scope.

### 3.7 Workflow types [observed]

| Type | Identifier / label | Evidence |
|---|---|---|
| Workflow | `com.apple.Automator.workflow` | document type `.workflow` |
| Application | `com.apple.Automator.application` | `.app` with a stub executable |
| Quick Action (formerly Service) | `com.apple.Automator.servicesMenu` | `NSServices` in the bundle Info.plist |
| Folder Action | label "folder action" | folder action personality and metadata classes |
| Calendar alarm | `com.apple.Automator.iCalAlarm` | identifier string in the framework |
| Print plugin | `com.apple.Automator.printPlugin` | identifier string in the framework |
| Image Capture plugin | label "Image Capture plugin" | image capture personality class |
| Dictation Command | label "Dictation Command" | dictation personality and metadata classes (title, identifier, enabled flag, timestamp, workflow URL) |

### 3.8 Entity-relationship diagram

```mermaid
erDiagram
    WORKFLOW ||--|| WORKFLOW_METADATA : has
    WORKFLOW ||--o{ ACTION_INSTANCE : "ordered list"
    WORKFLOW ||--o{ CONNECTOR : has
    WORKFLOW ||--o{ VARIABLE : declares
    WORKFLOW }o--|| WORKFLOW_TYPE : "is of"
    ACTION_INSTANCE }o--|| ACTION_DEFINITION : "instantiates"
    ACTION_DEFINITION }o--|| CATEGORY : "listed in"
    ACTION_DEFINITION ||--o| IO_CONTRACT : "accepts"
    ACTION_DEFINITION ||--o| IO_CONTRACT : "provides"
    IO_CONTRACT }o--o{ TYPE : "list of"
    ACTION_INSTANCE ||--o{ PARAMETER : "has values"
    PARAMETER }o--o| VARIABLE : "may bind to"
    CONNECTOR }o--|| ACTION_INSTANCE : "from"
    CONNECTOR }o--|| ACTION_INSTANCE : "to"
    CONNECTOR }o--o{ CONVERSION_ACTION : "bridged by"
    CONVERSION_ACTION }o--|| TYPE : "in"
    CONVERSION_ACTION }o--|| TYPE : "out"
    WORKFLOW_TYPE ||--o| TRIGGER_BINDING : "installs"

    WORKFLOW { string UUID }
    WORKFLOW_METADATA { string workflowTypeIdentifier string serviceInputTypeIdentifier string serviceOutputTypeIdentifier bool serviceProcessesInput string serviceApplicationBundleID }
    ACTION_INSTANCE { string UUID string InputUUID string OutputUUID string BundleIdentifier bool ShowWhenRun bool isDisabled bool ignoresInput string location }
    ACTION_DEFINITION { string BundleIdentifier string AMName string AMApplication string NSPrincipalClass }
    IO_CONTRACT { string Container bool Optional }
    CONNECTOR { string UUID string from string to }
    VARIABLE { string UUID string identifier string name }
    PARAMETER { string key string value }
    TYPE { string uti }
    CONVERSION_ACTION { string name }
    WORKFLOW_TYPE { string identifier string saveLocation }
    TRIGGER_BINDING { string kind string target }
```

## 4. UI anatomy

### 4.1 Layout sketch

Built from the decoded `AMDocument` nib: an outer split view (autosave name for the major split) holds the library on the left and everything else on the right; an inner split (minor) stacks the workflow canvas above a tabbed log/variables area; a status strip sits at the bottom. Default size seen in saved state: window about 1000 x 878, library about 381 wide, bottom pane about 160 high.

```
+---------------------------------------------------------------------------------+
| Toolbar: [Library toggle] [Media]            ... [Record] [Step] [Stop] [Run]   |
+----------------------+----------------------------------------------------------+
| LIBRARY (left)       | WORKFLOW CANVAS (scroll view)                            |
| [Actions|Variables]  |  +-- type header (only Quick Action/Folder Action/Dict.) +|
| [Library v] [search] |  | Workflow receives [selected text] in [any application]|
| +--------+---------+ |  +------------------------------------------------------+|
| |Library | Action  | |  | (v) [icon] Get Specified Finder Items             [x]||
| |  All   | name    | |  |     ...options UI...                                 ||
| | Cats.. | ...     | |  |  [Results] [Options]                                 ||
| | Groups | ...     | |  +---------------------v--------------------------------+|
| +--------+---------+ |  | (v) [icon] Copy Finder Items                      [x]||
| | DESCRIPTION pane   | |  |     To: [folder v]  [ ] Replacing existing files     ||
| | icon name summary  | |  |  [Results] [Options]                                 ||
| | Input/Result/...   | |  +------------------------------------------------------+|
| +--------------------+ |                                                          |
|                      +----------------------------------------------------------+
|                      | [Log] [Variables]   (tab view, collapsible)              |
|                      | Log: rows "message ... | Duration"                       |
|                      | Variables: name | value table (+ add via library)        |
+----------------------+----------------------------------------------------------+
| [Variables btn] [Log btn]   [progress spinner] status text ("Running - <action>")|
+---------------------------------------------------------------------------------+
```

### 4.2 Window regions and behavior

**Toolbar [observed + inferred].** Identifiers found: show library, media browser, Record, Step, Stop, Run (plus a run-only variant). Run starts the workflow, Step runs one action at a time and pauses, Stop cancels, Record starts the UI-event recorder (the Watch Me Do action) and is disabled for normal use. Run and Stop enablement follow `canRun`, `canStop`, `canStep`, `canRecord` properties. A floating mini HUD with a stop button appears while an application-type workflow runs.

**Library pane (`AMLibraryView`) [observed].**
- Header: two buttons that switch a tab view between Actions and Variables; a "Library menu" pull-down with New Group, New Smart Group, Edit Group, and Remove Groups; a search field whose placeholder is "Name"; a button toggling the description pane.
- Each tab is itself two nested split views: left an outline view of the "Library" tree, right a table of items (action name column), and below a description area.
- Left tree for Actions: top-level "Library" (all) followed by categories (Calendar, Chat, Contacts, Developer, Documents, Files and Folders, Fonts, Internet, Mail, Movies, Music, Other, PDFs, Photos, Presentations, System, Text, Utilities, plus Date and Time, Text and Data, Locations, User for other contexts), then user-defined groups and smart groups (rules like "any of the following are true", plus sort by most relevant, most used, most recently added, name, and a result limit). Actions can alternatively be arranged by application (menu items "Arrange actions by category / application").
- Right table: action list; double-click or drag-and-drop adds the action to the canvas (an add-to-workflow gesture also exists via the context menu). A count of uses and dates added feed relevance ordering.
- Search: filters the list by name, keywords, and description text; typing does not change the left tree selection but switches to the "Library" root.
- Description pane: icon, name, summary, then labelled sections Input, Result, Options, Requires, Note, Alert, Related Actions.
- Variables tab: same layout; the right table lists built-in variables and the template variables (Text, Path, Storage, AppleScript, Shell Script, Current Date, Current Time); the description pane explains each one; dragging into a text field inserts a token.
- Show/hide library (menu command and toolbar button) collapses the whole left split.

**Workflow canvas (`AMWorkflowView` in a scroll view) [observed + inferred].**
- Cards stack vertically in execution order; reordering is done by dragging a card header or by the Move Up and Move Down commands. Cards can be resized in height by a drag handle, and collapsed to a header.
- Each card (`AMActionView`) has: header (collapse triangle, icon, title, status icon, close button, progress indicator), body (the action's own options UI loaded from its nib), footer with two switchable views named Results and Options.
- Connectors: drawn as a notch at the card's bottom edge matching a notch at the next card's top edge; the drawing code takes flags for whether to show the input and output connection, so a card that accepts nothing has no top notch and a card that provides nothing has no bottom notch. A type mismatch between neighbors is shown by the connection indicator; there is no manual wire dragging in the stacked layout.
- Card context menu (also the card's Options pull-down): Rename, Duplicate, Ignore Input, Disable, Move Up, Move Down, Show in Library, Show in Finder (shows the action bundle). Delete is the close button.
- Card states [inferred from the card's status image, progress indicator, and draw flags]: normal, selected, disabled (greyed), running (progress spinner), finished, failed (status icon with the error), collapsed.
- Multiple selection is supported (duplicate, delete, move, disable apply to all selected).
- Drag source: the card header can also be dragged out as a pasteboard item (an exported property list of the action) to copy between workflows.
- A "type header" bar appears above the first card for Quick Action, Folder Action, and Dictation Command workflows (see 4.3).

**Card footer: Results and Options [observed].**
- Results: after a run, shows what the action produced. Switchable views named List, Icon, and Code, a search field, and an icon-size slider (for items such as images). If the output is not displayable it shows nothing.
- Options: three checkboxes. "Show this action when the workflow runs" (the action pauses at run time, shows its option UI in a modal panel with Cancel and Continue, and lets the user change values), "Show only the selected items" (restricts the modal to chosen parameters; each can be toggled with a highlight overlay on the card), and "Ignore this action's input".

**Bottom pane [observed].** A tab view named Log and Variables; both can be toggled from two buttons in the status strip (and the menu items Log and Variables).
- Log: outline view with two columns, "Log" (message text, hierarchical for loops and sub-workflows) and "Duration". Messages come from the run (action started, action finished, errors, and warnings). Export Log saves it as text.
- Variables: table of the workflow's variables with name and value; clicking opens the variable editor window, which has different fields per kind.

**Status strip [observed].** A glossy strip with a progress indicator and a status string. Strings seen: Setting up workflow, Running with the action name, Workflow completed, Workflow failed, Workflow stopped, Workflow paused, plus a warnings and errors count line.

**New-document type picker (`AMTemplateChooser`) [observed].** A sheet with the heading "Choose a template for your workflow" (older wording: "Choose a new type for your document"), a collection view of large tiles (one per workflow type, from the personalities that are shown in templates), a Choose button, a Close button, and an "Open an Existing Document" link. A second mode ("convert") appears when changing the type of an existing document. Selecting a tile creates an empty workflow of that type with its default metadata. A selection panel on the right (image, title, description) explains the highlighted type.

**Other windows.**
- Variable editor (kind-specific fields: name; text; path popup; date and time format builder with draggable date elements; shell choice and script; AppleScript).
- Smart group editor (name, predicate rows, sort by, limit).
- Loading errors sheet (table of actions that failed to load, with OK).
- Save panel accessory views: for Application type "personality" popup, export with code-sign identity popup.
- Plugin save sheet for types that install into a location (Quick Action, Folder Action, Print, Image Capture, Calendar alarm, Dictation): offers Save As, then confirms installation.

**Menu bar [observed].** File (New, Open, Open Recent, Close, Save, Save As, Export, Revert, Page Setup, Print), Edit (standard, Find in Library), View (Library, Log, Variables, Media Browser, Arrange Actions by Category/Application, Reset Warnings), Workflow (Run, Step, Stop, Record, Convert To), Action (Show Results, Ignore Input, Disable, Rename, Duplicate, Show in Library, Show in Finder, Move Up/Down, Delete), Help (Open Examples Folder, Import Actions, Third-Party Automator Actions, mailing list, feedback).

### 4.3 Type headers

- Quick Action header (service workflow): sentence-like row "Workflow receives [selected input type] in [any application / one app]", an "Input is [entire selection / only ...]" row (input processing), a checkbox "Output replaces selected text", and Colour and Image pop-ups for the menu appearance.
- Folder Action header: "Folder Action receives files and folders added to [Choose folder]" with a path pop-up button.
- Dictation Command header: a text field for the spoken phrase and a "Command Enabled" checkbox.
- Plain workflows, Applications, and others have no header; an Application has its input implicitly "files or folders dropped on it" in addition to nothing.

## 5. Execution mechanism

### 5.1 Runner architecture [observed names, inferred behavior]

- A workflow controller (`AMWorkflowController`) owns one run: it validates (preflight checks of required resources and warnings, plus "run warning" sheets for risky actions), builds a runner, and forwards runner callbacks to the UI or CLI (will/did run action, will/did run conversion, progress changes, log message, error, finished, paused, stopped).
- The runner (`AMWorkflowRunner`) keeps state (idle, running, paused, stopping), the current data, the last action run, a per-run UUID, start and end time, a temporary-items path, and progress objects for the workflow and each action. It enqueues actions on an operation queue and observes each action operation for progress and completion.
- Run location: local (in the same process) or remote. The controller has a `runLocally` flag, the CLI constructs the workflow with a "remotely" parameter, and the framework ships `com.apple.automator.runner.xpc` (a runner service that registers client connections and converts the workflow to and from an XPC-safe property list). `actionLoader` XPC services (separate arm64e and x86_64 builds plus a generic one) load third-party or architecture-mismatched action bundles out of process and proxy the action and variable controller calls back over XPC. A `securityHelper` XPC service approves installing third-party actions and checks entitlements. The runner XPC carries private entitlements for plug-in code signing and TCC prompting. Net effect [inferred]: the editor and CLI normally run workflows in an XPC runner so that a crashing action cannot kill the host, and permission prompts are attributed to the workflow.
- Quick Action workflows are run by a dedicated `workflowServiceRunner` XPC (class `AMWorkflowServiceRunner`): it reads the input from a named pasteboard, runs the controller, and writes output back to the pasteboard when the service replaces the selection.
- Application workflows run in the stub process itself via the same runner; the stub is a UI-element app (no Dock icon) with a keep-alive-after-run flag (`AMStayOpen`).

### 5.2 Per-action run contract [observed + inferred]

- The action base class exposes a "run with input" method that returns output or an error, plus an asynchronous variant for long jobs, pause, resume, stop, a progress value (0 to 1), a log call with a level, and "finish with error". Subclasses: bundle action (nib and parameters), AppleScript action (script text run through OSA), shell script action (see 5.4), and JavaScript action.
- Input handling flags: `acceptsInput`, `providesOutput`, container List or Single (so a Single-input action given a list of N is run N times or errors; exact policy [unknown]), optional input (the action may run with empty input), and pass-through actions that return their input unchanged.
- Disabled actions are skipped; the runner uses "last enabled action before index" so data flows past a disabled card from the last enabled provider [inferred].
- "Ignore input": the card is run with empty input regardless of the previous output [inferred].

### 5.3 Data flow and conversion

1. The trigger supplies the workflow input (Quick Action: pasteboard; Folder Action: added file paths; Application: dropped files; CLI: `-i`).
2. For each action in order, the runner takes the previous action's output, converts it if the connector has a conversion path ("will run conversion", "did run conversion" callbacks, and a "conversion failed" message), and calls the action.
3. The returned output becomes `currentData`; it is also stored on the action so that its Results view can display it.
4. After the last action, the final output goes back to the trigger (Quick Action may write it back to the selection; others discard it).
5. The Loop action rewinds the runner to the first card (it can loop N times, or ask to continue, and either feed back the current results or reuse the original input); the runner keeps a loop index, loop output accumulation, and a loop parent so nested log entries can be shown.
6. Run Workflow runs another workflow file as a step, optionally in batches and in parallel, and returns its results or the original input.

### 5.4 Run Shell Script [observed]

- Parameters: `shell` (path, default `/bin/sh`), `COMMAND_STRING` (script text), `inputMethod` (0 = pass input to stdin, 1 = pass input as arguments), `source` (alternate script source), `CheckedForUserDefaultShell` (one-time flag). The UI shows "Shell:" popup, "Pass input:" popup with "to stdin" and "as arguments", and the script editor.
- Input accepts and provides text lists (`com.apple.cocoa.string`, List). Input is optional.
- `Shells.plist` holds, per supported shell (bash, sh, ksh, zsh, csh, tcsh, perl, ruby, python), the argv template and two sample scripts that echo the input, one for each input method. For POSIX-style shells the invocation is "shell -c <script> -", so arguments arrive as positional parameters; the stdin sample reads lines, the arguments sample loops over the positional parameters. Perl, Ruby, and Python use their `-e`/`-c` equivalents.
- Stdin mode: each input item is written as one line (separated by a newline by default; the class has separate input and output field separators and a line-ending remap option). Output: the captured stdout is split into items on line boundaries and becomes the action's text-list output. [inferred from class members and the CLI statement that input lines are treated as items]
- Failure: a non-zero exit is reported as an action error that stops the workflow [inferred]; stderr is not part of the output [inferred].
- The shell runs as the current user with the host environment; there is no sandbox beyond the app's own.

### 5.5 Variables at run time

- Before the run the variable table is loaded from the `variables` array; the CLI `-D` values override named variables.
- Text parameters may contain tokens that reference a variable UUID; they are substituted when the action's parameters are evaluated just before running ("evaluate parameter value" and "variable property lists from action parameters" exist on the action base class).
- Set Value of Variable updates the table and passes its input through; Get Value of Variable outputs the value (optionally appending to its input); built-in variables are computed on read.

### 5.6 Errors, stop, pause, step, logging

- Errors: an action error carries an error number, string, and a range (the span in script text where it failed). The runner records `currentError`, calls the controller's error callback, and stops the workflow ("stop with error"); the UI shows "Workflow failed", marks the card, and adds an error row to the log. There is no try or catch step in the model, and no per-card "continue on error" option was found.
- Stop: user presses Stop, the runner stops its queue, the current action is sent a stop message, and the UI shows "Workflow stopped". The CLI prints that a workflow was stopped.
- Pause and Step: the runner has a "pause before next action" flag; Step runs exactly one action and pauses; Run after a pause resumes ("Workflow paused" status).
- Logging: each log entry has a message, a level (output, result, error, warning), an originating action, and timing. The log tab shows the message and duration; actions can add log lines. Verbose mode in the CLI prints these. The log can be exported as a `.log` text file.
- Warnings: before running, "reset warnings" re-enables the suppressed warning dialogs. Examples: destructive actions suggest inserting a safer action first (the `AMWarning` key).
- Command line: `automator [-v] [-i input] [-D name=value ...] workflow`. Input `-` means stdin, one item per line, treated as text items. Exit and messages: completed, stopped, error loading, error running.

## 6. Triggers per workflow type and how macOS wires them

| Type | Install location | How it is hooked | Input |
|---|---|---|---|
| Workflow (plain) | anywhere (`.workflow` bundle) | Opened and run in Automator, by the `automator` CLI, by the Run Workflow action, or from scripts. No registration. | CLI `-i`, or the first action's own output |
| Application | anywhere (`.app`) | The bundle is a copy of the Automator Application Stub (a UI-element app) with the workflow at `Contents/document.wflow`. Info.plist has an applet flag and a stay-open flag. The stub claims all document types, so files dropped on the icon, or opened with it, become input. Launching the app runs the workflow. [observed] | Dropped or opened files; none when double-clicked |
| Quick Action / Service | `~/Library/Services` (user) or `/Library/Services` | The bundle's `Contents/Info.plist` has an `NSServices` entry: menu title, `NSMessage` = run-workflow-as-service, accepted send types (`NSSendTypes` for text, `NSSendFileTypes` for files such as `public.item`, `public.image`, `public.folder`), an optional `NSRequiredContext` (a specific app bundle id, or a text content kind such as address), icon name and background colour. The system services machinery reads these and shows the entry in the Services menu, the Finder Quick Actions menu and preview pane, and Touch Bar. On invocation, the service runner XPC reads the pasteboard. The `document.wflow` sits in `Contents/` (user) or `Contents/Resources/` (system) [observed] | Selected text or files |
| Folder Action | `~/Library/Workflows/Applications/Folder Actions` (workflows) and `~/Library/Scripts/Folder Action Scripts` (AppleScripts) | A per-user launchd agent runs `FolderActionsDispatcher` (keep-alive, run at load, with a Mach service for configuration). It owns a list of folder-action records (folder bookmark, name, enabled flag, attached scripts or workflows) maintained through the private FolderActionsKit framework. For each enabled folder it creates a dispatch source on the folder; when items are added it calls the runner with the new file paths (workflow) or sends the folder-action Apple event with file names (AppleScript). The editor's Folder Action header just records the chosen folder and, on save, attaches the workflow to it. [observed + inferred] | Paths of items added |
| Calendar alarm | `~/Library/Workflows/Applications/Calendar` | Created with the `iCalAlarm` type; Calendar's event alert option "Run workflow/Open file" can point at it. The folder exists on this Mac (empty). [general] | Event details (none in most cases) |
| Print plugin | PDF Services folder in Library [general] | `printPlugin` type; shows in the Print dialog PDF menu; the print system hands the generated PDF path to the workflow. | PDF file path |
| Image Capture plugin | `~/Library/Workflows/Applications/Image Capture` | Offered as an "after download" action in the Image Capture app. Folder exists here, empty. [general] | Imported image files |
| Dictation Command | registered with the dictation system | On save, the personality writes a command record (spoken title, identifier, enabled flag, timestamp, workflow URL) into the dictation command registry through the speech framework. Sample command workflows ship inside the dictation framework. [observed + inferred] | None |

Cross-cutting points:
- Only Folder Action has a long-lived daemon of its own. Quick Actions rely on the system's service registry. Application and plain workflows have no trigger at all.
- There is no built-in time-based scheduler in Automator; scheduling on macOS is done by using the Calendar alarm type, iCal alarm, or a launchd job calling `automator`.
- Permission prompts (camera, contacts, calendars, microphone, music, automation of other apps) are declared in the stub's Info.plist usage strings, so a workflow app asks on first use.

## 7. Action catalog

### 7.1 Categories

Built-in category identifiers (count of actions in this install): Utilities 31 (+ a few shared), Files and Folders 28, Photos 27, Music 27, Internet 18, PDFs 16, Movies 14, Mail 11, Developer 11, Text 10, Calendar 10, Contacts 7, Presentations 7, plus Chat, Fonts, Documents, System, Locations, User used by library groupings. The Variables library is a separate tab. About 40% of actions are tied to Apple apps (Mail, Calendar, Contacts, Music, iPhoto, iDVD, Keynote, Safari) and 19 are deprecated.

### 7.2 Representative actions (35)

Type shorthand: **path** = `com.apple.cocoa.path` (files and folders), **text** = `com.apple.cocoa.string`, **url** = `com.apple.cocoa.url`, **image** = `public.image`, **any** = `*`, **object** = `com.apple.applescript.object`; "(opt)" = optional input; "none" = no declared input or output. All containers are List unless stated.

| # | Action | Category | Accepts | Provides | What it does |
|---|---|---|---|---|---|
| 1 | Run Shell Script | Utilities | text (opt) | text | Runs a script in a chosen shell; input via stdin or arguments. |
| 2 | Run AppleScript | Utilities | object (opt) | object | Runs AppleScript text with the input as a parameter. |
| 3 | Run JavaScript | Utilities | object (opt) | object | Runs JavaScript (JXA) with the input. |
| 4 | Display Notification | Utilities | none declared (opt) | none declared | Shows a Notification Center banner (title, subtitle, message). |
| 5 | Ask for Confirmation | Utilities | none (opt) | none | Dialog with message and two buttons; cancel stops the workflow. |
| 6 | Ask for Text | Text | text (opt) | text | Dialog with a question and an answer field. |
| 7 | Choose from List | Utilities | text, text-object | text | Dialog listing items to pick from. |
| 8 | Pause | Utilities | none (opt) | none | Waits for a duration given in seconds, minutes, or hours. |
| 9 | Loop | Utilities | any (opt) | any | Restarts from the first action N times or asks to continue. |
| 10 | Get Value of Variable | Utilities | any (opt) | any | Outputs the value of a chosen variable. |
| 11 | Set Value of Variable | Utilities | any | any | Stores input into a variable and passes it through. |
| 12 | Run Workflow | Utilities | any (opt) | any | Runs another workflow, optionally in batches. |
| 13 | View Results | Utilities | any (opt) | any | Shows the previous output in the card for debugging. |
| 14 | Launch Application | Utilities | none (opt) | none | Starts or activates an application. |
| 15 | Quit Application | Utilities | none (opt) | none | Quits the chosen application. |
| 16 | Copy to Clipboard | Utilities | rich text | rich text | Copies the given content to the clipboard. |
| 17 | Get Contents of Clipboard | Utilities | rich text (opt) | rich text | Appends clipboard text to the output. |
| 18 | Take Screenshot | Utilities | image (opt) | image | Captures the screen to a file. |
| 19 | Get Specified Finder Items | Files and Folders | path (opt) | path | Emits a fixed list of paths chosen in the card. |
| 20 | Get Selected Finder Items | Files and Folders | path (opt) | path | Emits the items currently selected in the file manager. |
| 21 | Get Folder Contents | Files and Folders | directory | path | Lists the items inside the input folders. |
| 22 | Find Finder Items | Files and Folders | path (opt) | path | Searches by criteria (name, kind, dates). |
| 23 | Filter Finder Items | Files and Folders | path | path | Keeps items matching a rule group (all or any of). |
| 24 | Copy Finder Items | Files and Folders | path | path | Copies items to a folder, optionally replacing existing files. |
| 25 | Move Finder Items | Files and Folders | path | path | Moves items to a folder. |
| 26 | Rename Finder Items | Files and Folders | path | path | Renames by add text, replace text, change case, or sequential numbering. |
| 27 | Move Finder Items to Trash | Utilities, Files and Folders | path | none | Moves items to the trash. |
| 28 | Create Archive | Files and Folders | path | path | Makes a zip of the input files. |
| 29 | New Text File | Text | text, rich text (opt) | text file | Writes input text into a new file in a folder. |
| 30 | Download URLs | Internet | url | path | Downloads each URL into a folder. |
| 31 | Display Webpages | Internet | url | url | Opens each URL in the default browser. |
| 32 | Speak Text | Utilities, Text | text | text | Speaks the text with text-to-speech. |
| 33 | Set Computer Volume | Utilities | none (opt) | none | Sets output, input, and alert volumes. |
| 34 | Scale Images | Photos | image | image | Resizes images by size or percentage. |
| 35 | Extract Data from Text | Text | text | text | Pulls out matches such as URLs or addresses. |


### 7.3 Per-action option UI patterns (from loctables)

- Shell Script: shell popup, pass-input popup, script editor.
- Display Notification: title, subtitle, message fields.
- Loop: automatically-loop radio with "stop after N times", use current results versus original input, ask-to-continue.
- Pause: number plus seconds/minutes/hours popup.
- Get Specified Items: add and remove buttons, a table with Name and Path columns.
- Copy Items: destination folder popup and a replace-existing checkbox.
- Filter / Find: a list of rows (property popup, qualifier popup, value field) with "all/any of the following are true" selector and add/remove row buttons.
- Rename: mode popup (add, replace, change case, make sequential) that changes the lower section.
- Run Workflow: workflow picker, process-items mode (as a group, one at a time, batches), wait-for-finish checkbox.
- Set/Get Variable: variable popup.

## 8. Linux / Bazzite mapping

### 8.1 Core concepts

| macOS concept | Linux equivalent | Notes |
|---|---|---|
| Workflow bundle with `document.wflow` | A single JSON or TOML file (`~/.local/share/<app-id>/workflows/<id>.json`) with `schema_version` | Drop the bundle, plist, and nibs. Keep actions list, parameters, variables, metadata, UUIDs. |
| Action definition (`.action` bundle) | Python class registered by decorator, with a declarative schema (name, category, accepts, provides, parameters with widget types) | UI rendered from the schema with libadwaita rows, so no per-action UI files. |
| `AMAccepts`/`AMProvides` and UTI | Small internal type set mapped to MIME types and Python types | See 8.3. Use `Gio.content_type_is_a` for file-like conformance. |
| Conversion actions | Built-in converters in a registry keyed by (from, to) | Few needed (text to path, path to text, url to text). |
| Connectors | Implicit chain by list order; keep a `connectors` list only if branching is added later | Samples show chains only. |
| Variables | `${name}` substitution in string parameters, plus Set/Get actions and a few built-ins | Built-ins: `HOME`, `USER`, `HOSTNAME`, dates, `XDG_*_DIR` (via `GLib.get_user_special_dir`). |
| Runner (in-process or XPC) | `app-runner` process started by systemd, or `flatpak run <app-id> --run <workflow>`; editor can also run in-process in a worker thread | One runner module used everywhere, so scheduled and manual runs behave the same. |
| Log and Duration | `Gtk.ColumnView` with message and duration; write the run log to a file under `~/.local/state` | |
| `automator` CLI | `<app> run <workflow> [-i input] [-D name=value] [-v]` | Same flags give scripting parity and make systemd units simple. |

### 8.2 Triggers

| macOS trigger | Linux mapping | Notes |
|---|---|---|
| Calendar alarm / time schedule | systemd user timer (`OnCalendar=`, `Persistent=true`, `RandomizedDelaySec=`) plus a service unit that runs the runner | The app writes `~/.config/systemd/user/<app>-<id>.timer` and `.service`, then `systemctl --user daemon-reload` and `enable --now`. From a Flatpak sandbox this needs `--filesystem=xdg-config/systemd:create` and either `flatpak-spawn --host systemctl --user ...` (needs `--talk-name=org.freedesktop.Flatpak`, which is a sandbox hole) or direct D-Bus calls to `org.freedesktop.systemd1` on the session bus (permission `--talk-name=org.freedesktop.systemd1`, [general, verify on Bazzite]). Waking the machine from suspend is not possible with user timers. |
| Folder Action | systemd path unit (`PathChanged=`, `PathModified=`, `DirectoryNotEmpty=`) triggering a service; or an in-app `Gio.FileMonitor` (inotify) when a background process exists | Path units do not tell you which file arrived, so the runner must diff the directory (or keep a manifest of seen names) to build the input. `DirectoryNotEmpty` retriggers while files remain. inotify does not follow recursive subdirectories without extra watches. |
| Quick Action / Service | Nautilus scripts in `~/.local/share/nautilus/scripts` (receives files as arguments and `NAUTILUS_SCRIPT_SELECTED_FILE_PATHS`); KDE Dolphin service menus (`.desktop` in `~/.local/share/kio/servicemenus` with `Actions=` and `Exec=... %F`, filtered by `MimeType=`) | Bazzite ships KDE and GNOME variants, so generate both. Text selection input has no system-wide equivalent; accept files only. In Flatpak, writing these needs filesystem permissions for those directories and the generated script calls `flatpak run <app-id> --run <workflow> -- "$@"`. |
| Application (droppable app) | A generated `.desktop` file in `~/.local/share/applications` with `Exec=flatpak run <app-id> --run <id> %F` and `MimeType=` of what it accepts | Gives launcher entry and "Open with" dropping for free. |
| Plain workflow | Run button in the editor, or the CLI | |
| Print plugin | None needed (CUPS filters are a different world) | Drop. |
| Image Capture plugin | None; closest is a udev or portal-based device hook | Drop. |
| Dictation Command | None (no standard Linux voice command stack) | Drop. |
| System Services menu | None (GNOME and KDE have no global text-service menu) | Drop for text; keep files via file manager integration. |

### 8.3 Types

| macOS type | Linux type |
|---|---|
| `com.apple.cocoa.string` | `text/plain` (Python `str`) |
| `com.apple.cocoa.path`, `public.item` | local file or directory path (`Gio.File`), MIME from `Gio.content_type_guess` |
| `com.apple.cocoa.url` | URI string (`GLib.Uri`) |
| `public.image`, `public.movie`, `public.audio` | `image/*`, `video/*`, `audio/*` |
| `com.adobe.pdf` | `application/pdf` |
| `public.directory` | `inode/directory` |
| attributed string | markup or HTML text (drop at MVP) |
| `*` and `applescript.object` | any |
| per-app object types (mail message, event, track...) | none; drop |

### 8.4 Action categories

| macOS category | Linux equivalent | Gap / limits |
|---|---|---|
| Files and Folders | `Gio.File` operations (copy, move, trash via `Gio.File.trash`, rename, list), `shutil`, `zipfile`, `xdg-open` | Straightforward. Flatpak sandbox sees only granted paths: use the FileChooser portal (`Gtk.FileDialog`) and persist grants, or request `--filesystem=home`. |
| Utilities: run shell | `Gio.Subprocess` or `asyncio.create_subprocess_exec` | Inside Flatpak this runs in the sandbox with no host tools. For host commands use `flatpak-spawn --host` (hole, see 8.2). Offer a per-action "run on host" checkbox, off by default. |
| Utilities: notifications | `Gio.Notification` (goes through the Notification portal in Flatpak); `notify-send` from host scripts | In Game Mode (gamescope session) desktop notification popups may not appear [general, verify]. |
| Utilities: ask/choose dialogs | `Adw.AlertDialog`, `Adw.MessageDialog`, entry rows | Cannot show when the workflow is triggered from a headless timer in Game Mode or while logged out. Provide a "no UI available, use default or fail" policy. |
| Utilities: launch/quit apps | `Gio.AppInfo.launch`, D-Bus `org.freedesktop.Application`, `flatpak run`, `kill` of processes the app started | Quitting arbitrary apps needs host access. Steam launch: `steam://rungameid/<id>` via `xdg-open`. |
| Utilities: volume, appearance, wallpaper | `wpctl`/`pactl` (host), portal Settings (read-only colour scheme), `gsettings`, `plasma-apply-colorscheme` and `plasma-apply-wallpaperimage` | Different per desktop; all need host access. |
| Utilities: clipboard | `Gdk.Clipboard` | Works only with a focused window or portal support on Wayland. |
| Utilities: screenshot | Screenshot portal (`org.freedesktop.portal.Screenshot`) | Prompts the user. |
| Utilities: pause, loop, variables, run workflow | Native, in the runner | |
| Text | Python string operations, regex, file read and write | |
| Internet | `urllib`/`Gio` download, `xdg-open` for URLs, OpenURI portal | |
| Photos / PDFs / Movies | Pillow, `pdftotext`, ImageMagick, `ffmpeg` on host | Out of scope for an MVP. |
| Mail / Calendar / Contacts / Music / Keynote | No common local API (Evolution Data Server for calendar and contacts on GNOME, Akonadi on KDE, MPRIS over D-Bus for players) | Drop; offer a generic "D-Bus call" action later instead of per-app actions. |
| Spotlight / Find Items | `tracker3` on GNOME, Baloo on KDE, or `find` | Use `Gio`/`os.walk` with filters. |
| Watch Me Do (UI recording) | None. Wayland deliberately blocks synthetic input, `libei` and the RemoteDesktop portal need a user prompt. | Drop. |
| AppleScript / Apple Events scripting of apps | D-Bus with introspection is the nearest | Different model; no equivalent. |

### 8.5 Bazzite specifics

- Bazzite is an immutable (ostree-based) distro: install the app as a Flatpak, do not write to `/usr`. All persistent files go under `$XDG_DATA_HOME`, `$XDG_CONFIG_HOME`, and `$XDG_STATE_HOME`. Inside a Flatpak those resolve under `~/.var/app/<app-id>/` unless a permission points elsewhere, which matters for systemd units (they must be on the host path `~/.config/systemd/user`).
- Handhelds and HTPCs boot into a gamescope session (Game Mode, Steam UI). In that session there is no regular desktop shell, windowed GTK apps are awkward, and desktop notifications may not show. Treat Game Mode as headless: timers still fire (user systemd units run in the user session), but actions that need a dialog must fail or use defaults [general, verify]. The editor is expected to run in Desktop Mode.
- `flatpak-spawn --host` is the escape hatch for running host commands and `systemctl --user`. It requires the `org.freedesktop.Flatpak` talk permission, which defeats sandboxing and is not accepted on Flathub without justification. Prefer: (a) writing unit files into a granted directory and letting `systemd` pick them up through a path unit watching that directory, or (b) the `org.freedesktop.systemd1` D-Bus permission. Both need confirming in a spike on a real Bazzite install.
- Steam limits: workflows can launch Steam games with `steam://` URLs but cannot manage Steam's library or query running game state without Steam's own CLI or the `steamcmd`; avoid deep Steam actions at MVP.

### 8.6 What has no equivalent

- Apple Events and per-app scripting dictionaries (all Mail, Calendar, Music, Keynote, Photos actions).
- Watch Me Do and the Record button.
- Dictation Commands, Print plugins, Image Capture plugins.
- System-wide Services menu on arbitrary selected text, and Touch Bar integration.
- Drag-an-action-into-a-text-field tokens with live variable chips (possible in GTK4 but costly; a variable picker button plus `${name}` text is enough).
- Per-action out-of-process loading with architecture split (not needed).
- Code signing and "Convert to Shortcuts" migration.

## 9. Recommendations for MVP scope (ranked)

1. **Keep: workflow file and runner as the core.** One JSON schema, one headless runner CLI (`run`, `-i`, `-D`, `-v`), a stacked list of actions with typed input/output. Everything else hangs off this.
2. **Keep: Schedule trigger via systemd user timer** (the Calendar alarm analogue and the project's main purpose). Generate `.timer` and `.service`, enable them, show next run time, log last result. Spike Flatpak access to systemd first (8.2 and 8.5).
3. **Keep: the three-region editor layout**: library pane (Actions list with categories and search, plus a description pane), stacked action cards with Results/Options footers, bottom Log pane, and a Record-less toolbar (Run, Step, Stop). Use `Adw.OverlaySplitView` for the library and `Gtk.ListBox` rows styled as cards.
4. **Keep: a small action set (about 15)**: Run Shell Script (stdin or arguments, shell choice), Display Notification, Ask for Confirmation, Ask for Text, Pause, Loop, Set/Get Value of Variable, Get Specified Files, Get Folder Contents, Filter Files, Copy/Move/Rename/Trash Files, Launch Application, Open URL, Run Workflow. These match the highest-value rows in 7.2.
5. **Keep: variables** as `${name}` in text parameters, a Variables tab in the bottom pane, a few built-ins, and `-D` on the CLI. Skip token chips.
6. **Keep: simple type matching**: text, path list, url, image, any. Show an invalid-connection warning on the card; implement two or three converters (text to paths, paths to text, urls to text).
7. **Keep: per-card Ignore Input and Disable, plus Show When Run** (a modal that lets the user edit parameters before a run). They are cheap and define the "Automator feel".
8. **Defer: Folder Action trigger** via systemd path units (needs input diffing; good second milestone) and **file-manager Quick Actions** via Nautilus scripts and KDE service menus (good third milestone).
9. **Defer: workflow-type picker.** At MVP offer two types only, "Scheduled" and "Manual", and show the picker as a simple new-document sheet; add types as triggers arrive.
10. **Defer: Library groups and smart groups, relevance sorting, results Icon/Code views, per-card collapse and resize.** Plain categories and search are enough.
11. **Drop: Record/Watch Me Do, Dictation, Print and Image Capture plugins, per-app actions (Mail, Calendar, Contacts, Music, Photos, Keynote, iDVD), AppleScript and JavaScript actions, XPC out-of-process runner and action loader, third-party `.action` loading, code-sign export, Media Browser, Touch Bar.**
12. **Open questions for the specs**: whether the app may use `flatpak-spawn --host`; whether Game Mode must be supported at all; whether the runner executes inside the Flatpak sandbox by default or on the host; and how input is shaped for Single versus List accepts (macOS behavior was not confirmed here).
