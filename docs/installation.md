# Installation

StatPrism is a desktop application for Windows and macOS.

## Install from a release

1. Go to the project's [**Releases** page on GitHub](https://github.com/yakovkinii/stat_prism/releases).
2. Download the latest StatPrism build for your platform:
   - **Windows** — the StatPrism installer (`.exe`). Run it and follow the prompts to install.
   - **macOS** — a `.zip` that unpacks to `StatPrism.app` (most browsers unzip it automatically on
     download). Open the app, moving it to your Applications folder first if you like.

No separate Python installation is required for the packaged build; everything it needs is
bundled in.

```{note}
**"Windows protected your PC" warning.** StatPrism is open-source software distributed
without a paid code-signing certificate, so Windows SmartScreen may show an "unknown
publisher" warning the first time you run it. To proceed, click **More info → Run anyway**.
If you want to verify your download first, compare its SHA-256 checksum with the one listed
on the release page.
```

```{tip}
You can optionally associate `.sp` project files with StatPrism so that double-clicking a
saved project opens it directly.
```

## Running from source (for developers)

If you are working from the source repository instead of a packaged release, see the
repository's `README` for how to set up the environment and launch the app.

## Updating

To update, download the newer release and replace your existing copy. Your saved `.sp`
project files are independent of the application folder and are not affected by updating.

## Code signing policy

Free code signing on Windows is provided by [SignPath.io](https://about.signpath.io),
certificate by [SignPath Foundation](https://signpath.org).

- **Authors / committers / reviewers / approvers:**
  [I. I. Yakovkin (@yakovkinii)](https://github.com/yakovkinii), the sole maintainer, who is the
  only committer, reviewer and approver of every signed release.

**Privacy policy.** This program will not transfer any information to other networked systems
unless specifically requested by the user or the person installing or operating it.

## What you will need

- A Windows PC or a Mac.
- Your data as a spreadsheet – typically a `.xlsx` or `.csv` exported from a survey tool
  such as Google Forms. See {doc}`importing-data`.
