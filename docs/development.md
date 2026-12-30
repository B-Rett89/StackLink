# Building and testing StackLink

The repository root holds the application sources. The archives in [downloads](../downloads/) include the files needed for each platform. Use the matching archive when rebuilding against the packaged engine and runtime.

## Windows desktop

Extract the Windows ZIP outside the source tree. Keep the engine, Python runtime, companion scripts, icon and Deskflow installer together. From PowerShell in the repository root, compile the launcher with the .NET Framework 4.x C# compiler. Change the output folder to your extracted copy.

```powershell
$dest = 'D:\Build\StackLink'
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /codepage:65001 /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll /win32icon:StackLink.ico "/out:$dest\StackLink.exe" StackLink.cs SignIn.cs
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
Copy-Item setup.py,bridge.py,StackLink.png,StackLink.ico -Destination $dest
```

The .ico contains ten sizes from 16 to 256 pixels. Run `python icons.py` from the root to regenerate the .ico and PNG assets. The Windows app uses the embedded executable icon for both the form and notification area.

## Linux

Install the dependencies in the [README](../README.md#linux). Keep linux_support.py, stacklink.py, setup.py, bridge.py and StackLink.png together. Launch with `python3 stacklink.py --start`. The GTK interface starts the system Deskflow engine. It uses KDE, GNOME, XRandR or GTK display detection and a PulseAudio-compatible server for desktop sound.

## Checks

On Linux, run `python3 tests/linux_smoke.py .` inside a desktop session or use `xvfb-run -a /usr/bin/python3 tests/linux_smoke.py .`. The Ubuntu job runs against the extracted Linux archive. It uses disposable profiles, generates two identities and opens the pairing editor and GTK dashboard without a tray. It does not start Deskflow or capture live input.

Run the following integration scripts **on Windows**. They create temporary Windows profiles and use loopback sockets. Running those scripts on Linux would use a different profile location. Run from the repository root, one at a time. The exit check exercises silent audio playback. Use the bundled interpreter from the extracted Windows archive.

```powershell
$python = Join-Path $dest 'runtime\python.exe'
foreach ($name in 'transfer_audio','checkdisplay','checkinch','audit_queue','audit_auto','testsync','audit_exit') {
    & $python -I -X utf8 "tests/$name.py" .
    if ($LASTEXITCODE -ne 0) { throw "$name failed" }
}
```

The transfer test checks 32 simultaneous identical filenames, cleanup after interruption, silence suppression and sample integrity. Other checks cover display refresh, manual sizing, queued transfers, restart recovery, re-sync and shutdown. For the exit check, look for three zero helper exit codes. The test sender may report a closed connection when the receiver exits.

Before redistributing a build, test pairing with fresh profiles on two real computers. Verify the code on both displays, save, then check each screen edge, keyboard focus, clipboard, audio toggles and receipt of a test file. Check wake and reboot separately. Test optional Windows sign-in at the physical console with a local keyboard handy.

## Components

- [Deskflow 1.27.0 release](https://github.com/deskflow/deskflow/releases/tag/v1.27.0) and [corresponding upstream source](https://github.com/deskflow/deskflow/tree/v1.27.0). The Windows package includes the portable engine, its Qt and OpenSSL libraries, the upstream LICENSE and LICENSE_EXCEPTION in the engine folder, plus the installer for the optional Windows service. Linux uses a native installation.
- The Windows Python 3.12 runtime includes its license and the installed Python packages. The packaged libraries include psutil, cryptography, cffi, pycparser, PyAudioWPatch and sounddevice. See their distribution metadata under runtime/Lib/site-packages. The Python runtime includes a public CA distrust entry used by its SSL module.
- The bundled Windows installer SHA-256 is `0ca5668c4731f5477d0b189bdb11196a2ca51281985d9d8c0757bf7f3b782d64`. The launcher checks this value before requesting installation.

The downloads are unsigned. Checksums help detect changed files. They do not authenticate a publisher. Avoid committing local settings, logs, private certificates or downloaded transfers.

## Publishing updates

The public update feed is **downloads/update.json** on main. GitHub tags, commits and draft releases alone do not trigger updates. Version numbers use three decimal parts, for example 1.0.1. Keep the same release-public.pem across versions. Read the feed over HTTPS, then verify the RSA signature and the SHA-256 of the relevant archive. Updating the manifest alone cannot authorize a changed download.

1. Increment VERSION. Build both archives with the same version and top-level StackLink folder. Check the required file sets in updater.py. Include VERSION, updater.py and release-public.pem in both archives. Retain the complete Windows runtime and engine. Keep your working configuration outside the archives.
2. On the trusted Windows publishing computer, run the bundled Python interpreter with **-I release.py sign** from the repository root. The signing key is protected by the Windows user account and stays outside the checkout. The command signs the exact archives and regenerates downloads/update.json and downloads/SHA256SUMS.
3. Run **python tests/updates.py** with the bundled runtime on Windows or with Python and OpenSSL on Linux. Test in a disposable installation. Publish VERSION, sources, both archives, SHA256SUMS and the signed update manifest together in one commit to main. Check the public downloads after GitHub finishes caching the files.
4. For recovery on another Windows account, use **python -I release.py restore path-to-encrypted-backup** in a trusted checkout containing the original public key. Enter the recovery code at the hidden prompt. Keep backups and recovery codes separate from each other and from the repository. Do not initialize a new key for an existing release channel.
