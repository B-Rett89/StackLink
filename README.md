# StackLink

Use one keyboard and mouse across Windows and Linux PCs. Move the pointer to another screen and the keyboard follows.

**[Download for Windows (64-bit)](https://github.com/B-Rett89/StackLink/raw/refs/heads/main/downloads/StackLink-Windows-x64.zip)** · **[Download for Linux](https://github.com/B-Rett89/StackLink/raw/refs/heads/main/downloads/StackLink-Linux.tar.gz)**

## 1. Install StackLink on each PC

Connect both computers to the same trusted network. You’ll need to use each PC separately during setup.

### Windows

1. Download the Windows ZIP above and open your **Downloads** folder.
2. Right-click **StackLink-Windows-x64.zip**, choose **Extract All**, then click **Extract**.
3. Open the extracted **StackLink** folder and double-click **StackLink.exe**. Keep the other files in that folder.
4. Leave **Pair PCs** open while you set up the other computer.

Windows needs .NET Framework 4.8. The app is unsigned, so Windows may show a warning.

### Linux

Download the Linux file above. Open **Downloads**, right-click an empty space and choose **Open in Terminal**. If that option is missing, open Terminal and run `cd ~/Downloads`.

**Click your Linux distribution below and follow its instructions.** Press Enter and type your password if prompted. It’s normal for the password to stay hidden.

<details>
<summary>Ubuntu, Debian or Linux Mint</summary>

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 python3-tk python3-psutil openssl xdg-utils x11-xserver-utils pulseaudio-utils
```

Also install **Deskflow** from your software manager. If it’s missing, look for a compatible `.deb` file on the [Deskflow releases page](https://github.com/deskflow/deskflow/releases). Open the file and select **Install**.

</details>

<details>
<summary>Fedora</summary>

```sh
sudo dnf install deskflow python3 python3-gobject gtk3 python3-tkinter python3-psutil openssl xdg-utils xrandr pulseaudio-utils
```

</details>

<details>
<summary>Arch Linux</summary>

```sh
sudo pacman -S --needed deskflow python python-gobject gtk3 tk python-psutil openssl xdg-utils xorg-xrandr libpulse
```

</details>

**On any of these distributions**, run these lines in the same terminal, one at a time.

```sh
tar -xzf StackLink-Linux.tar.gz
cd StackLink
python3 stacklink.py --check
```

When you see **Required components found**, start the app.

```sh
python3 stacklink.py --start
```

If the check reports a missing component, see the [Linux setup guide](docs/guide.md#linux). Leave the terminal open while StackLink runs.

## 2. Pair the PCs

1. On both PCs, open **Main → Pair PCs** if the pairing window isn’t already open.
2. Click **Find PCs** on both computers. On each screen, select the other computer’s name.
3. Compare the codes on both screens. Only click **Codes match — add PC** if every group matches. Do this on both computers.
4. Click **Save pairing** on both PCs.
5. On **Main**, choose **Host** on the PC with the keyboard and mouse you want to share. Choose **Client** on the other PC.

For more computers, repeat these steps between the Host and each new Client. Use only one Host.

![Main tab with Host selected and two clients connected](docs/images/main.png)

## 3. Arrange the screens and test

1. On the Host, open **Monitors → Edit monitor layout**.
2. Drag each screen to match your desk. If the second screen is above yours, put it directly above the Host. Make sure the edges touch.
3. Click **Save layout**, then **Main → Re-sync**.
4. Move the pointer across the shared edge. Open a text editor on the other PC and type a few words to check that the keyboard followed.

StackLink shows one primary screen per PC. If a resolution looks wrong, click **Re-sync displays** in the layout editor.

<details>
<summary>Example — two stacked screens and a larger screen on the right</summary>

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

Use the half-row buttons to center **Media-PC** beside the stack. Moving left from its top half takes you to **Linux-Dev**. Moving left from its bottom half takes you to **Main-PC**.

![Monitor positions for three PCs](docs/images/monitors.png)

</details>

## Themes

Click **Themes** at the top of StackLink. Choose **Classic**, **Daylight**, **Midnight**, **Orchid**, **Ember** or **Sage**. For a custom look, click a color square or enter a hex code for the background, text, buttons and accent. Check the preview and click **Apply theme**. Each PC remembers its own choice.

<details>
<summary>See the Daylight theme</summary>

![StackLink in Daylight with a light background and blue controls](docs/images/daylight.png)

</details>

## Everyday use

- **Clipboard** — Copy text, move to the other PC and paste.
- **Files** — Drop files or folders onto **File Transfers**, choose a PC, then click **Open inbox** on that PC.
- **Audio** — On **Main**, select **Send this PC’s audio to the Host** on the Client and **Receive audio from all Clients** on the Host.
- **Connection lost** — Click **Re-sync** on the Host. If a PC is still missing, open **Hardware Info → Diagnostics**.

<details>
<summary>Show File Transfers and Hardware Info</summary>

![File Transfers drop area and Open inbox button](docs/images/files.png)

![Hardware Info showing this PC first and two connected PCs below it](docs/images/hardware.png)

</details>

## Updates

StackLink 1.0.0 and later check GitHub after launch and every six hours. A newer signed version downloads in the background and installs the next time you start StackLink. To install it sooner, finish file transfers and click **Main → Update now**. Sharing pauses while the app restarts.


## Need help?

- [PCs can’t find each other? Try pairing with a USB drive](docs/guide.md#connect-your-computers)
- [Set up Windows sign-in access](docs/guide.md#optional-windows-sign-in-input)
- [Download checksums](downloads/SHA256SUMS) · [Full user guide](docs/guide.md) · [Build and test instructions](docs/development.md)
