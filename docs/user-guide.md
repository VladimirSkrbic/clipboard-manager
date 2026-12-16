# DCXI ClipboardManager – User guide

## Starting
Double-click `DCXI-ClipboardManager-<version>.exe`. Nothing is installed. The app starts in the
background and shows an icon in the system tray (notification area). If the icon is not
visible, open the hidden-icons arrow next to the clock.

Starting the EXE again while it is running opens the history window of the running app.

### First start
The first time, a welcome screen explains what the app does and how your data is
handled. Choose whether to start clipboard monitoring now and whether to start the app
with Windows, then press **Start**. Nothing is recorded before you press Start; **Exit**
closes the app.

## Opening the history
- Press **Ctrl+Alt+V** anywhere, or
- click the tray icon, or
- right-click the tray icon and choose **Open clipboard history**.

Press **Escape** to close the window. Closing the window does not stop the app.

## What is recorded
Every time you copy something (Ctrl+C, Ctrl+X, a Copy menu or button, a screenshot to the
clipboard, or a program that copies) a new item appears at the top of the history:

- text and links, with formatting (HTML / RTF) when available;
- images, at their original resolution.

Copying the same content again moves the existing item to the top instead of adding a
duplicate. Content that applications mark as private (for example password managers) is
not recorded.

## Using the history window
The window has three parts:
- **Action bar** at the top: **Paste**, **Plain text** (copy without formatting),
  **Pin / Unpin**, **Delete**, **Formatted** (formatted or plain view of text),
  **Fit** and **100%** for images, **Open** (details window), **Save as** (images),
  **Settings** and, on the right, **Copy**. Commands that do not apply to the selected
  item are greyed out. Every command is also in the menus (File, Edit, View, History,
  Help).
- **List** on the left with search and filters, and a **preview** on the right: text is
  shown as a page, images with their real proportions.
- **Status bar** at the bottom: type, size, when and from where the item was copied, and
  the **Monitoring / Paused** switch.

- **Search** while you type: matches the text, links and the source application
  (case-insensitive). It works together with the filters.
- **Filters:** All, Text, Images, Links, Pinned.
- Each row shows a preview (thumbnail for images), the time it was copied and the source
  application when known. Point at a row to see its **Pin / Unpin** and **Delete**
  buttons. Right-click a row for all commands.
- **Double-click** a row to open its details (full text, or a larger view of an image).
- **Enter** runs the default action for the selected item (Settings > General):
  - **Copy:** the item goes back to the clipboard; paste it yourself with Ctrl+V.
  - **Paste:** the item goes back to the clipboard, the window closes and the item is
    pasted into the application you were using before. If Windows does not allow it
    (for example into an application running as administrator), the item stays on the
    clipboard and a notification asks you to press Ctrl+V.
- Typing while the list has the focus goes to the search box.
- After an item is deleted, the next (older) item is selected.

### Several items at once
- **Select several items:** Ctrl+click adds or removes one item, Shift+click selects a
  range, **Ctrl+A** selects all visible items (in the list, or in the empty search box).
  **Esc** goes back to one item.
- Next to the filters you see how many items are selected. Several items can only be
  **deleted** together (**Delete** in the action bar, Del key, the delete button on a
  selected card or the right-click menu); Copy, Paste and Pin work with one item at a
  time.
- Delete asks once for all selected items and says how many of them are pinned.

### Details
**Open** (or double-click) shows the item in its own window.
- **Text:** the full content; select any part and copy it with Ctrl+C or
  **Copy selection**, copy the whole item (**Copy**), or **Copy as plain text** without
  formatting. Copying from here does not create a new history item.
- **Formatted / Plain text:** for formatted text (for example from Word, Outlook, Excel or
  a browser) switch between the formatted view and the plain text. The choice is
  remembered for the next item. Images and links inside formatted text are not loaded.
  Content that only has RTF formatting is shown as plain text.
- **Images:** a larger view with zoom (buttons, Ctrl+mouse wheel, Ctrl++ / Ctrl+-),
  dimensions, **Copy image** and **Save as** (PNG, JPEG, BMP).

### Pinned items
Pinned items are never deleted automatically (by age, count or size limits). They can be
unpinned or deleted manually; deleting a pinned item asks for confirmation.

## Tray menu
| Item | What it does |
|---|---|
| Open clipboard history | Opens the history window |
| Pause / Resume clipboard monitoring | Stops or restarts recording what you copy |
| Clear history | Deletes all items except pinned ones |
| Settings | Opens the settings |
| Exit | Stops the app completely |

The tray icon is blue while monitoring is active and grey with an orange pause badge while
it is paused. The same commands are in the window menus.

## Keyboard shortcuts
| Shortcut | Function |
|---|---|
| Ctrl+Alt+V | Open the history (global, configurable in Settings) |
| Escape | Close the window |
| Arrow Up / Down | Move through the list (also while typing in the search box) |
| Enter | Run the default action (Copy or Paste) for the selected item |
| Delete | Delete the selected item |
| Ctrl+F | Go to search |
| Ctrl+A | Select all visible items |

If the global shortcut is already used by another application, the app shows a message;
choose another shortcut in **Settings > General**.

## Settings
Open with the **Settings** button, tray > **Settings** or File > **Settings**.

| Tab | Options |
|---|---|
| General | Start automatically with Windows; Start minimized; Minimize to system tray; Close window after selecting an item; Default action (Copy or Paste); Global keyboard shortcut |
| History | Maximum number of saved items (25 to Unlimited); Maximum storage size; Maximum individual item size; Automatic deletion period (24 hours to Never); Remove duplicates; Save text / images / formatted content |
| Appearance | Light mode, Dark mode or Follow Windows theme; Compact or Comfortable view |
| Privacy & security | Pause clipboard monitoring; Excluded applications; Clear history (with or without pinned items); Local data storage location; Remove all app data |

- Stricter history limits delete older unpinned items when you press OK; you are asked
  first.
- **Start automatically with Windows** puts a shortcut into your personal Startup folder
  (no registry changes). After you start a newer version, the shortcut is updated to it.
- **Excluded applications:** pick a running program or type its file name (for example
  `KeePass.exe`). Content copied from it is not recorded when the program can be
  identified.
- **Local data storage location:** the history is moved to the chosen folder. The folder
  must not already contain a clipboard history.

## Where the data is stored
Everything stays on this computer in `%LOCALAPPDATA%\DCXI ClipboardManager`. Nothing is sent
over the network.

## Removing the app
1. Optional: Settings > Privacy & security > **Remove all app data**. This deletes the
   history, settings, logs and the autostart shortcut, and closes the app.
   Otherwise: tray > **Exit**.
2. Delete the EXE.

## Troubleshooting
| Problem | What to do |
|---|---|
| The shortcut does not open the history | Another program uses it. Choose another one in Settings > General. |
| Nothing is recorded | Check that monitoring is not paused (tray icon grey with an orange badge) and that the program is not in Excluded applications. Some programs mark their content as private; it is not recorded on purpose. |
| Paste does not work in a program | Programs running as administrator do not accept input from normal programs. The item stays on the clipboard; press Ctrl+V. |
| The app does not start (company policy) | The EXE may be blocked by AppLocker / WDAC. Ask IT for approval (see the IT approval request). |
| An error message appears | Details are in the log: `%LOCALAPPDATA%\DCXI ClipboardManager\logs`. The log never contains clipboard content. |
