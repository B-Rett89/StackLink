# StackLink

Open StackLink on each computer and go to **Main**. Choose **Host** on the PC with the physical keyboard and mouse, and **Client** on each receiving PC. The highlighted side of the **Host / Client** toggle is this PC’s role. Switching applies immediately on this PC and restarts sharing if active. Change the other PC separately. **Start** resumes all sharing. **Re-sync** on the Host restarts local sharing and requests a fresh connection from every paired desktop over its authenticated channel. The request stays available for two minutes. An updated Client restarts its desktop sharing once and acknowledges on reconnect. On Windows the Host also checks each input connection. A Client's own Re-sync remains local. Avoid resetting during file transfers. Stopped, locked or powered-off desktops cannot process the request until they resume. The sign-in service stays running. A stalled desktop helper retries independently after missing heartbeats. StackLink automatically refreshes sharing after waking or unlocking. If you configured login startup, a restart launches a new session after sign-in. Each running Client detects a new Host session or a gap of ten seconds in desktop updates and reconnects locally. Stop and Exit remain intentional. Keep Re-sync as a fallback. A Windows sign-in service remains independent of desktop sharing.

## Display sizing

Each running desktop reports its primary resolution every few seconds. In Monitors, open the layout editor and choose **Re-sync displays** to replace manual settings with current readings. Offline and Remote Desktop sessions retain their saved dimensions. Choose **Save layout** to persist the readings. To override a size, select a screen, choose **Edit display**, enter its pixel dimensions and optional diagonal, then save the layout. Manual dimensions persist when pairing again and Remote Desktop sessions. The grid uses diagonal inches and pixel aspect ratio to scale each screen. Automatic measurements come from the monitor when available and round to the nearest whole inch for labels and grid sizing. Manual values retain fractional inches. Enter inches to override the measurement or clear the field to resume detection. Missing measurements use estimated pixel density. Changing the diagonal alone keeps automatic resolution detection enabled. Use the half-row buttons or drag a screen to a row boundary. If one side faces two screens, its upper half connects to the upper screen and its lower half to the lower one. These settings do not change Windows or Linux display modes.

## Diagnostics and recovery

Open **Hardware Info → Diagnostics** for connection state, recent errors and troubleshooting suggestions. Logs stay on this PC, under the local StackLink settings folder. They include local paths, connection addresses and errors. Review them before sharing. The app samples performance counters about every 12 seconds in the background and every 2 seconds when a paired dashboard requests live data. Connection heartbeats remain separate. Updated peers suppress silent PCM frames and send occasional keepalives. Older peers still use uncompressed PCM.

Concurrent receives reserve names without overwriting files. The app tracks unfinished receives and cleans up its own abandoned staging folders on the next launch. If either endpoint disconnects mid-transfer, send the item again. A Host protects the clipboard when a Windows desktop is offline. A protection change can briefly restart the input engine for all PCs. Input retries on individual Clients preserve the desktop connection.

## Everyday use

- Move the pointer across a configured edge. The keyboard goes with it. Some system shortcuts and secure screens stay local. Text clipboard sharing follows the active session. Clipboard sharing is configured for 4 MiB. Avoid copying secrets while other people have access to a paired desktop.
- On **File Transfers**, drop ordinary files or folders on the StackLink drop area. **Open inbox** opens ~/Downloads/StackLink. Duplicates get numbered. Files are copied, never opened automatically. Symbolic links, Windows-incompatible names and unsupported virtual items are excluded. Transfers require the app on both PCs. Retry interrupted items. The dashboard is the transfer target, so a drag cannot go straight into a folder on a remote desktop.
- The Host counts unique paired Clients with an established input connection, even with audio off. On a Host, the audio checkbox enables playback from all sending Clients. On a Client it controls sending that PC's desktop output. Local sound may also continue on the Client. Microphone input is excluded. Use Re-sync after changing output devices. Audio uses stereo PCM over an encrypted connection. Expect some latency.
- **Hardware Info** shows this computer first, then all paired PCs reported by the Host. Disk is usage of the volume containing the home directory. Network rates are total receive and send throughput in MB/s. Windows GPU is the busiest engine. Linux reports GPU load when available or Intel clock speed, and CPU temperature when provided by the sensor.
- Minimize and Close hide the window to the tray. Select **Open StackLink** to restore, or **Exit** to stop the app. Without a connected Linux tray, minimize keeps the app in the taskbar and closing exits.

## Pair a new PC

Windows x64 requires a current Windows desktop with .NET Framework 4.8. Extract the complete Windows archive to a writable folder and run StackLink.exe. Leave the engine and runtime folders together. The included binaries are unsigned local builds of the launcher and third-party components.

### Linux

StackLink uses the same Python and GTK application across distributions. Use a native Linux desktop session with Python 3.10+, GTK 3, PyGObject, Tk, psutil, OpenSSL and a compatible **deskflow-core** executable. KDE Plasma on Arch Linux is the hardware-tested configuration. Other desktop environments and package versions can differ, especially for Wayland input permissions.

**1. Install the desktop dependencies.** Choose one of these examples. Package names and versions depend on your distribution release.

**Ubuntu, Debian and Linux Mint**

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-tk python3-psutil openssl xdg-utils x11-xserver-utils pulseaudio-utils
```

**Fedora**

```sh
sudo dnf install python3 python3-gobject gtk3 python3-tkinter python3-psutil openssl xdg-utils xrandr pulseaudio-utils
```

**Arch Linux and derivatives**

```sh
sudo pacman -S --needed python python-gobject gtk3 tk python-psutil openssl xdg-utils xorg-xrandr libpulse
```

**2. Install Deskflow.** Use the native package for your distribution, such as [Fedora’s deskflow package](https://packages.fedoraproject.org/pkgs/deskflow/deskflow/) or `sudo pacman -S deskflow` on Arch. If the version in your distribution is missing or incompatible, check the [upstream releases](https://github.com/deskflow/deskflow/releases). StackLink was tested with Deskflow 1.27.0 and requires its **deskflow-core** command with server, client and --settings support. A sandboxed GUI installation alone may not expose that command.

**3. Extract and check the Linux download.** Use your distribution’s Python interpreter with system packages available. Run StackLink as your normal desktop user.

```sh
sha256sum StackLink-Linux.tar.gz
# Compare with downloads/SHA256SUMS before extracting.
tar -xzf StackLink-Linux.tar.gz
cd StackLink
python3 stacklink.py --check
python3 stacklink.py --start
```

If the engine lives outside your PATH, set `STACKLINK_DESKFLOW_CORE` to the absolute path of your trusted deskflow-core executable. The dependency check verifies that required components can be found. It does not test input permissions or the version of the engine.

- **Wayland** — Use a compositor and desktop portal that support Deskflow input sharing. Approve the desktop prompt. If the compositor lacks support, try an X11 session if available.
- **Displays** — StackLink reads KDE’s kscreen-doctor, GNOME’s display service or XRandR on X11, with GTK as a fallback. For fractional scaling, check the reported pixels in Monitors and override them if needed.
- **Tray** — Ayatana AppIndicator and AppIndicator are optional. Without a connected tray, minimize keeps the app in the taskbar and closing the window exits.
- **Audio** — Use PulseAudio or PipeWire with its PulseAudio interface. The desktop audio feature uses pactl, parec and pacat.
- **Autostart** — Add the full path to stacklink.py with `--start --tray` to your desktop environment’s startup applications. Linux requires a signed-in graphical session.
- **Upgrading** — Existing Arch pairing files remain valid. Update the Windows build before adding new Linux PCs so its pairing editor recognizes the Linux label.

### Connect your computers

1. Open **Main → Pair PCs**. Check the automatically detected computer name and Ethernet IPv4 address. Use a unique name on each PC. The setup window opens automatically on a fresh profile.
2. Choose **Find PCs** on both computers. For two minutes, each announces its name, OS, primary resolution and public certificate to the selected IPv4 subnet. Use a trusted LAN. Select the other computer on each screen and compare all six groups of the verification code. Only if they match, click **Codes match — add PC** on both. Closing the search stops announcements. No password is needed.
3. Add every Client on the Host. On each Client add the Host and set it as primary PC. If discovery is blocked, check that both computers share a broadcast subnet and allow UDP 24844 from that subnet on trusted networks only. On Linux with firewalld and pkexec, choose **Allow discovery for 2 minutes** in Find PCs and approve the system prompt. This adds a temporary UDP rule for the displayed LAN in the default firewall zone. It expires after 120 seconds even if you exit. Existing rules are unchanged. If this is unavailable, choose **Save this PC’s pairing file** on each computer. Swap the .stacklink files via USB, choose **Open the other PC’s pairing file** and compare both lines of the file pairing code before accepting. Never share private keys or the settings directory.
4. Choose **Save pairing** on both PCs. Open **Monitors → Edit monitor layout** on the Host and drag rectangles into adjacent cells. The Host grid controls input routing. Each layout must be connected along edges. Dropping on another rectangle swaps positions. Rectangles show one primary display per PC, scaled by the screen diagonal and aspect ratio.
5. Save on each PC, choose complementary roles and click **Re-sync**. If addresses change, correct the local address, repeat discovery on both PCs and save again. A known certificate keeps its grid position. Use stable LAN addresses. Restrict incoming TCP 24842 for input and TCP 24843 for other features to the paired PCs on the Host.
6. For new installations, login startup is optional. On Windows put a shortcut to StackLink.exe with arguments `--start --tray` in shell:startup. On Linux add the full path to stacklink.py with the same arguments in Autostart.

## Optional Windows sign-in input

Only enable this on trusted PCs. Paired computers can interact with the Windows sign-in screen and administrator prompts. You still sign in normally. No Windows password is stored by StackLink. Use an updated Windows Host for this feature. Linux remains a desktop-session app.

1. Set up normal sharing and verify the role, display links and trusted devices. Use **Enable lock screen access** on the Windows PC that needs pre-login control. The same administrator account must approve installation. The portable app checks the bundled official x64 Deskflow 1.27.0 MSI against its release SHA-256. The upstream installer creates an automatic Deskflow service and firewall rules. Use the default installation folder and clear **Run Deskflow** at completion. Approve StackLink separately to apply the protected input profile. Existing Deskflow settings under Program Files are not overwritten.
2. The service runs the input engine. The unlocked user app handles sound, files and dashboard data. Its desktop helper shuts down on Windows session lock or disconnect and resumes on unlock. The updated desktop-mode Windows Host starts with clipboard sharing disabled and restarts the input engine to restore it after all paired Windows desktops connect. A Windows peer going offline can briefly interrupt mouse sharing and pause clipboard across the group. A Host using the service keeps clipboard sharing off.
3. On a service-enabled machine, **Stop desktop sharing** and exiting the dashboard leave the input service running. **Disable lock screen access** stops it, removes StackLink's protected service profile and switches back to regular desktop mode. Disable it before changing roles, pairing or layout. Uninstall Deskflow through Windows Installed Apps if no longer needed.
4. Test on the physical sign-in screen with a local keyboard available. Remote Desktop can keep the local screen locked or on a different session. A running service does not guarantee the PC is reachable at boot. Network access to the Host must already be available.

## Storage and troubleshooting

The portable files contain no account passwords or paired private keys. Settings stay in %LOCALAPPDATA%/StackLink on Windows or ~/.local/share/StackLink on Linux. If moving the app update existing shortcuts. Remove a peer in the editor on both machines and Re-sync to unpair. New certificates last 730 days. On expiry, stop the app and back up the profile privately before generating a new pairing and exchanging fresh pairing files.

The input engine is [Deskflow 1.27.0](https://github.com/deskflow/deskflow/releases/tag/v1.27.0). See engine/LICENSE, engine/LICENSE_EXCEPTION and [upstream source](https://github.com/deskflow/deskflow/tree/v1.27.0). The Windows runtime includes Python and dependencies with licenses in the runtime directory. Build StackLink.cs and SignIn.cs together with the .NET Framework C# compiler using /target:winexe /codepage:65001 /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll /win32icon:StackLink.ico.

## Automatic updates

Use the full download once to upgrade from an older version. Beginning with 1.0.0, StackLink checks the signed release information on GitHub at startup and every six hours. Select **Check for updates** on Main for an immediate check. A new release downloads to your local StackLink profile. No computer names, pairing files or telemetry are included in the request.

**Update now** asks you to confirm a restart. Finish transfers and save any layout edits first. Otherwise the update runs on the next launch. To restart an app hidden in the tray, right-click its icon, choose Exit and open it again. Keep the app folder writable and the full archive contents together. The separate Windows sign-in service, operating system dependencies and your pairing profiles are not upgraded by the desktop updater.

StackLink checks the signature and archive hash again at installation. If the download is unavailable, keep using the current version and try later. If installation fails, StackLink attempts to restore the previous files. After a failed install, check manually to retry or extract the latest complete download to a fresh folder. The source checkout on Linux does not update itself.

## Themes

Select **Themes** on the dashboard and click a preset to preview it. Use **Apply theme** to save the new look on this computer. The other computers keep their own settings.

- **Custom colors** — Click the square beside a color to open the color picker. You can also enter a six-digit hex color such as `#63E1C0`.
- **Buttons** changes ordinary buttons and inactive tabs. **Accent** highlights the selected tab, role and primary actions. Button text adjusts for readability.
- If the preview warns about contrast, choose different text and background colors or make Buttons and Accent more distinct.
- **Load custom** restores the last custom colors you applied. **Reset to Classic** previews the original palette. **Cancel** discards unsaved edits.

The theme lives in theme.json inside your local profile. System dialogs, title bars, the tray icon and the theme editor use their own colors.
