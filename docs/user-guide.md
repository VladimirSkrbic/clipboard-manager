# Clipboard Manager – User guide

## Starting
Double-click `ClipboardManager-<version>.exe`. Nothing is installed. The app starts in the
background and shows an icon in the system tray (notification area). If the icon is not
visible, open the hidden-icons arrow next to the clock.

Starting the EXE again while it is running opens the history window of the running app.

## Opening the history
- Press **Ctrl+Alt+V** anywhere, or
- click the tray icon, or
- right-click the tray icon and choose **Open Clipboard History**.

Press **Escape** to close the window. Closing the window does not stop the app.

## What is recorded
Every time you copy something (Ctrl+C, Ctrl+X, a Copy menu or button, a screenshot to the
clipboard, or a program that copies) a new item appears at the top of the history:

- text and links, with formatting (HTML / RTF) when available;
- images, at their original resolution.

Copying the same content again moves the existing item to the top instead of adding a
duplicate. Content that applications mark as private (for example password managers) is
not recorded.

Double-click an item (or select it and press Enter) to put it back on the clipboard, then
paste it with Ctrl+V.

## Tray menu
| Item | What it does |
|---|---|
| Open Clipboard History | Opens the history window |
| Pause / Resume Clipboard Monitoring | Stops or restarts recording what you copy |
| Clear History | Deletes all items except pinned ones |
| Settings | Opens the settings |
| Exit | Stops the app completely |

The tray icon is blue while monitoring is active and grey with an orange pause badge while
it is paused. The same commands are in the window menus.

## Keyboard shortcuts
| Shortcut | Function |
|---|---|
| Ctrl+Alt+V | Open the history (global, configurable in Settings) |
| Escape | Close the window |
| Ctrl+F | Go to search |

If the global shortcut is already used by another application, the app shows a message;
choose another shortcut in **Settings > General**.

## Where the data is stored
Everything stays on this computer in `%LOCALAPPDATA%\Clipboard Manager`. Nothing is sent
over the network.

## Removing the app
1. Tray > **Exit**.
2. Delete the EXE.
3. Optionally delete the folder `%LOCALAPPDATA%\Clipboard Manager`.
