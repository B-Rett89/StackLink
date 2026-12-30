# StackLink

**One keyboard and mouse for the computers on your desk.** Move the pointer across a screen edge to control another PC. The keyboard follows the pointer. Each computer keeps running its own desktop on its own monitor.

[Download Windows x64](https://github.com/B-Rett89/StackLink/raw/refs/heads/main/downloads/StackLink-Windows-x64.zip) · [Download Linux](https://github.com/B-Rett89/StackLink/raw/refs/heads/main/downloads/StackLink-Linux.tar.gz) · [SHA-256 checksums](downloads/SHA256SUMS) · [Detailed guide](docs/guide.md)

StackLink uses Deskflow for input and clipboard sharing. It adds LAN pairing, a physical monitor layout editor, file and folder transfers, desktop audio, hardware readings and reconnection controls. It works on a trusted local network without a cloud account.

![Main tab showing the Host controls, pairing, sign-in access and two connected clients](docs/images/main.png)

## A three-PC home lab

Imagine sitting in front of two stacked ultrawides with a larger display to their right. The keyboard and mouse plug into **Main-PC**, the Windows Host. **Linux-Dev** runs Linux on the upper monitor. **Media-PC** drives the display on the right.

```text
┌─────────────────────┐
│      Linux-Dev      │ ┌───────────────────┐
│      3440 × 1440    │ │                   │
└─────────────────────┘ │     Media-PC      │
┌─────────────────────┐ │    3840 × 2160    │
│       Main-PC       │ │                   │
│      3440 × 1440    │ └───────────────────┘
└─────────────────────┘
```

Move up from Main-PC to type in a Linux terminal. Move right from either ultrawide to reach Media-PC. On the way back, the top half of the left edge leads to Linux-Dev and the bottom half leads to Main-PC.

The screenshots show the Windows interface with fictional hostnames and example readings. The Linux app uses GTK.

## Install

Download the archive for each computer. GitHub’s **Code → Download ZIP** includes the repository and both archives. The direct downloads above are smaller.

### Windows x64

1. Use a supported Windows desktop with .NET Framework 4.8. Extract the entire ZIP to a writable folder.
2. Keep **StackLink.exe**, **engine**, **runtime** and the other files together. Run **StackLink.exe**. The launcher is unsigned. Check the archive hash before opening it.
3. Optional startup at login — put a shortcut to the executable in the Windows Startup folder (`shell:startup`). Append ` --start --tray` after the closing quote in its Target field.

To check a Windows download from PowerShell in the download folder, run `Get-FileHash .\StackLink-Windows-x64.zip -Algorithm SHA256` and compare it with [SHA256SUMS](downloads/SHA256SUMS).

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

## Pair computers

Use a LAN you trust. Pairing grants control of input and can expose clipboard contents, files and desktop sound. Keep a local keyboard or mouse available while setting up.

1. Open **Main → Pair PCs** on both computers. A new installation opens pairing automatically. Check the local address and use a unique name for each PC.
2. Choose **Find PCs** on both. For two minutes, each advertises its name, operating system, resolution and public certificate on the selected IPv4 subnet.
3. Select each other. Compare **every group** of the verification code on the two physical displays. Click **Codes match — add PC** on each only if the codes agree.
4. Repeat for additional Clients. The Host needs every Client. Each Client needs the Host as its primary PC. Choose **Save pairing** on each computer.
5. On **Main**, choose **Host** on the computer with the keyboard and mouse and **Client** everywhere else. Configure the layout, save it, then use **Re-sync** on the Host.

### If a PC is missing

| Connection | Where it is needed | Purpose |
| --- | --- | --- |
| UDP 24844 | Both PCs on the same broadcast subnet | Temporary discovery |
| TCP 24842 | Host, from paired Clients | Keyboard, mouse and clipboard |
| TCP 24843 | Host, from paired Clients | Dashboard, recovery, files and audio |

Avoid guest Wi-Fi isolation, check the selected network adapter and restrict inbound access to trusted PCs. Do not forward these ports to the internet. On systems with firewalld and pkexec, **Allow discovery for 2 minutes** requests a temporary rule for the displayed subnet in the default zone. It expires after 120 seconds. It does not open the two Host TCP ports.

**Pair using files** if broadcasts are blocked. Click **Save this PC’s pairing file** on both machines, swap the public .stacklink files using a USB drive, then choose **Open the other PC’s pairing file**. Compare both lines of the file pairing code before saving. Keep the private settings folder on its own PC.

## Arrange displays

![Monitor list showing the two stacked displays and the half-row position of Media-PC](docs/images/monitors.png)

Open **Monitors → Edit monitor layout** on the Host. Drag the screens so touching edges match your desk. A corner alone cannot connect two screens. Drop a display on a horizontal grid line or use the half-row buttons to center it beside a vertical stack.

The grid uses one primary display per computer. **Re-sync displays** refreshes the running resolution. **Edit display** lets you enter a diagonal measurement in inches or override the pixel dimensions. Clear the diagonal to resume detection. Remote Desktop sessions can report different dimensions. Editing the grid leaves the operating system’s display settings alone.

## Share files, sound and clipboard

![File Transfers tab showing the drop area and the inbox location](docs/images/files.png)

- **Files and folders** — Drop items on the File Transfers panel and choose the receiving PC. **Open inbox** opens the StackLink folder under Downloads. Duplicate filenames get numbered. Received files stay closed. Client-to-Client transfers pass through the Host, so all three apps must be online. Retry interrupted items. Links and some platform-specific names are unsupported.
- **Audio** — Enable sending on each desired Client and receiving on the Host. The Host switch controls all incoming desktop sound. Client speakers may keep playing. Microphones are excluded. Re-sync after changing audio devices.
- **Clipboard** — Copy text, cross the screen edge and paste on the other PC. The configured limit is 4 MiB. Avoid copying secrets while sharing. Some operating system shortcuts remain local.

## Monitor and recover

![Hardware Info tab with Main-PC first, followed by Linux-Dev and Media-PC](docs/images/hardware.png)

**Hardware Info** puts this PC first. Disk percentage measures occupied storage. Network arrows show receive and send throughput in MB/s. GPU and temperature fields depend on the available sensors. Readings refresh more slowly when the dashboard is in the background.

- **Re-sync** on the Host requests a fresh connection from each paired desktop. The request lasts two minutes. On a Client it affects that computer only. Wait for transfers to finish before resetting.
- **Sleep or reboot** — Running Clients reconnect after a Host restart or a gap in updates. Configure login startup if you want StackLink to return after reboot. A deliberately stopped app stays stopped.
- **Changed address** — Check the local IPv4 address, repeat discovery for the known PC and save on both sides. DHCP reservations can help.
- **Diagnostics** — Open Hardware Info → Diagnostics for connection state and recent errors. Redact names, addresses and local paths before sharing logs.
- **Tray** — Closing or minimizing hides the dashboard when a system tray is available. Right-click the tray icon and select **Exit** to quit.

## Optional Windows lock screen access

Enable this only on trusted machines after ordinary desktop sharing works. **Enable lock screen access** installs and configures the official Deskflow service with administrator approval. This can allow paired input at Windows sign-in and administrator prompts. Windows still requires your normal credentials. StackLink does not need your Windows password for pairing.

Only keyboard and mouse are intended to work before sign-in. Audio, file transfers and dashboard data require an unlocked desktop. Clipboard protection can briefly restart group input when a Windows Client locks or disconnects. A Host running the service keeps clipboard sharing disabled.

**Stop** and **Exit** leave the sign-in service running. Use **Disable lock screen access** before changing pairing, roles or the layout on a service-enabled PC. See the [service setup and removal instructions](docs/guide.md#optional-windows-sign-in-input).

## Settings, updates and source

- Windows stores profiles in `%LOCALAPPDATA%\StackLink`. Linux uses `~/.local/share/StackLink`. These contain private pairing material. Never upload them or copy one PC’s identity to another PC.
- To update, exit StackLink, extract the new version, keep the profile in place, update any shortcuts and restart. On Linux, preserve the existing settings directory if it also contains your application files.
- [Build and test instructions](docs/development.md) cover the Windows launcher, Linux sources and isolated checks. [Third-party components](docs/development.md#components) include Deskflow, Python and the audio dependencies.
