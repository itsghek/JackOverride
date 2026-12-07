# JackOverride

## Manual Mac speaker/headphone switching for a stuck headphone jack sensor

[Documentacion en espanol](README.md) | [Development notes](docs/DEVELOPMENT.md) |
[MIT license](LICENSE)

**JackOverride** is an open-source macOS audio research project for Macs
that remain in **headphone mode with nothing plugged into the 3.5 mm jack**,
leaving internal speakers unavailable or automatically switching away from
them. It combines the **JackOverride** macOS menu bar output selector
with experimental **AppleALC/AppleHDA routing hooks for Cirrus Logic CS4208**.

The reference hardware is an **Intel MacBook Air A1466 / MacBookAir7,2**,
running **macOS Sonoma with OpenCore Legacy Patcher (OCLP)**.
The goal is manual selection between the built-in speakers and wired
headphones without relying on the faulty jack presence indication.

**This is not a universal Mac sound fix.** The app cannot create an audio
route that the driver does not expose, and the experimental kernel code
can prevent macOS from booting. No physical sensor repair is performed.

## Features

- Menu bar choices for **Altavoces** (speakers) and **Audifonos** (headphones);
  the current UI uses Spanish labels.
- Selects speakers **once when the app launches**, then allows manual changes.
- Polls the driver state every three seconds and when opening the menu,
  without repeatedly forcing speakers or overriding later user choices.
- Disables unavailable or read-only sources and reports errors explicitly.
- Includes a CoreAudio command-line selector and fixed-read codec diagnostics.
- Preserves research code, tests and porting notes for other developers.
- Original project contributions are MIT licensed.

Both the repository and the app are called **JackOverride**.

## App versus driver patch

| Component | Purpose | Important limitation |
|---|---|---|
| JackOverride and `cs4208-route` | Select a built-in output source already exposed by CoreAudio | Cannot restore a missing headphone or speaker path by themselves |
| Experimental V3 hooks | Keep both choices available and prefer the manually selected native path on the reference codec | Hardware, OS version, private symbols and ABI specific |

The app does not change volume, set the system-wide default audio device,
write GPIO, edit EFI/NVRAM, or install a privileged service.
It chooses the source of the built-in audio device; another application
explicitly using a different device may not follow that choice.

Speaker selection at login depends on launching the app as a login item.
There is no pre-login speaker override. Quitting and reopening the app selects
speakers again. If the driver is not ready at launch, the error is displayed;
there is currently no automatic retry of the initial speaker request.

## Reference configuration and validation

| Component | Reference |
|---|---|
| Mac | MacBookAir7,2 / A1466, Intel x86_64 |
| Codec | Cirrus Logic CS4208, `0x10134208`, revision `0x00100300`, address 0 |
| OS | macOS Sonoma 14.8.9, Darwin 23.6.0 |
| Audio driver | AppleHDA 540.3 |
| Boot environment | OCLP 3.0.0, OpenCore 1.0.5 |
| Dependencies used for patch research | AppleALC 1.9.8, Lilu 1.7.1 |
| Topology | Layout 126, PathMap 68; speaker 18 -> 3, headphone 16 -> 2 |

V3 booted from USB and the internal EFI on the reference machine.
Audible testing confirmed both speaker channels, both headphone channels,
manual switching in both directions, silence from the inactive output,
and retained speaker selection when inserting the headphone plug.

Extended playback, sleep/wake, microphone regression testing and broader
hardware/OS compatibility are **not considered fully validated**.
An earlier V2 experiment caused a kernel panic; the identified selector
entry corruption was corrected in V3. Read the
[development notes](docs/DEVELOPMENT.md) before touching kernel code.

## Build the app without full Xcode

Requirements: an Intel Mac, macOS, and Apple Command Line Tools.
The current build targets **x86_64, macOS 14 or later**, not a universal
or Apple Silicon app.

```sh
git clone https://github.com/itsghek/JackOverride.git
cd JackOverride
xcode-select --install
sh SpeakerRouteLab/build.sh
```

Skip `xcode-select --install` if the tools are already installed.
The script builds the app and CLI tools locally; it does not install a kext,
modify EFI, or request administrator access.

Output:

```text
BuildSupport/output/speaker-route-lab/JackOverride.app
```

The app bundles its helper, is locally ad hoc signed, and is not notarized.
No prebuilt app, kext or boot image is tracked in this source repository.
An app-only installer ZIP is distributed separately through GitHub Releases.

Read-only backend check, which **does not select speakers**:

```sh
BuildSupport/output/speaker-route-lab/JackOverride.app/Contents/MacOS/JackOverride --check
```

Launch the menu bar interface, which **does select speakers once**:

```sh
open BuildSupport/output/speaker-route-lab/JackOverride.app
```

## Install and launch at login

### Installer with automatic login registration (0.2.0)

Download and extract the Intel Mac ZIP from
[Releases](https://github.com/itsghek/JackOverride/releases/latest).
Quit the old app and double-click `Instalar-JackOverride.command`.
It copies the app to `~/Applications` and requests native SMAppService
login registration without sudo, a LaunchAgent, or EFI changes.
It does not launch the app or change audio during installation.

If macOS requires approval or rejects registration, the installer reports
that condition rather than claiming automatic startup is enabled.
Read the [complete bilingual installation guide](docs/INSTALL.md), including
uninstall, old-name migration and ad hoc signature limitations.
The download is not notarized; macOS may require explicit Open Anyway
approval. Do not disable system security protections.

### Manual installation from source

1. Copy the complete app bundle to `~/Applications`. Quit any older copy
   before replacing it and keep only one running instance.
2. Open that installed copy.
3. Go to **System Settings > General > Login Items > Open at Login**, click
   **+**, and choose `JackOverride.app`.
4. To locate the user Applications folder, press **Cmd+Shift+G** in the
   file chooser and enter `~/Applications`.

The app appears in the menu bar, not the Dock. Normal launch does not register
it automatically: use the installer or add it manually as above. Use
`--disable-login` on the installed executable to unregister an installer-added
item, or remove a manually added entry in Settings. No LaunchAgent or
privileged background service is installed. Quitting the app leaves the
current driver selection unchanged.

If upgrading from the old IndividualSource name, quit that copy, install
JackOverride and replace the old login item. Do not run both copies:
each launch requests speakers once. The existing bundle identifier is
preserved to keep the application identity.

To build the installer ZIP locally:

```sh
sh SpeakerRouteLab/package.sh
```

The script refuses to overwrite an existing local package of the same version.
The archive contains only the app, installer, instructions and licenses,
not audio kexts, boot images or private backups.

## Tests

With Python 3 and Command Line Tools available:

```sh
python3 -m unittest discover -s SpeakerRouteLab -p 'test_*.py' -v
```

The laboratory tests use synthetic fixtures and compile C++/Objective-C
harnesses covering routing policy, menu state, startup speaker requests,
helper failures and Mach-O parsing. They do not prove audible audio,
kernel ABI correctness, concurrency safety or successful boot.

Historical `BuildSupport` resource tests need local AppleHDA resources
that are deliberately not redistributed.

## Kernel research and adapting to other Macs

The published tree retains V3 routing hooks, the AppleALC integration patch,
historical preparation scripts, codec metadata and read-only analysis tools.
**The kext build is not yet reproducible from a clean clone**: those scripts
depend on verified artifacts from earlier local stages and legally obtained
Apple resources. They are research material, not a universal installer.
The app build is independent of those artifacts.

Porting requires checking the actual controller, codec revision, node
topology, power behavior, jack events and native symbol ABI. Simply changing
a model name, bypassing a runtime gate or trying GPIO writes from another
machine is not a supported porting method.

Always keep a physically tested recovery boot path before experimenting
with EFI or kernel changes. Do not test a candidate on the only working EFI.

See [development and porting notes](docs/DEVELOPMENT.md).

## Frequently asked questions

**Can this fix "Mac stuck in headphone mode" or "internal speakers missing"?**
That failure motivated the project. However, those symptoms can have
different causes. Only the reference configuration above has been tested;
the menu app alone cannot bypass a driver that removed the speaker route.

**Can I switch back to headphones after starting with speakers?**
Yes. The startup request happens once, not on every refresh. Subsequent
manual selections remain under user control.

**Does it play through speakers and headphones simultaneously?**
No. The tested behavior is one manually selected output, with the other silent.

**Does it work with any MacBook, other codecs or newer macOS versions?**
No such compatibility is claimed. In particular, Apple Silicon and other
AppleHDA builds are not validated targets of this patch.

**Does the app need the AppleALC diagnostic interface?**
No. The app uses CoreAudio. The separate read-only codec probe requires an
explicitly enabled diagnostic interface and is not needed for normal use.

## Contributing and privacy

Useful contributions include app accessibility and error handling,
regression tests, verified hardware adaptations, documentation, and making
the historical patch build reproducible without private artifacts.

Reports should include the generic Mac model, macOS/AppleHDA versions,
codec/revision, reproduction steps and observed result. Distinguish menu app
failures from driver or boot failures.

**Do not attach personal EFI folders, OpenCore `config.plist`, serial numbers,
raw NVRAM/IORegistry dumps, or unredacted panic reports.** Backups, generated
binaries, local identifiers and proprietary Apple resources are excluded
from the repository by an explicit allowlist.
See the [publishing guide](docs/PUBLISHING.md).

## License and acknowledgments

Original code is available under the [MIT license](LICENSE).
AppleALC, Lilu, MacKernelSDK and other external projects retain their own
licenses; see [third-party notices](THIRD_PARTY_NOTICES.md).
Apple binaries and extracted AppleHDA resources are not distributed or
relicensed here. The project is not affiliated with or endorsed by Apple,
Acidanthera or OpenCore Legacy Patcher.
