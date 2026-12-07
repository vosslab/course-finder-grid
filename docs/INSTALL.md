# Install

Run this repository directly from its source tree. It has no package-install step. Use Python
3.12 through `source source_me.sh && python3` for every Python command.

## Requirements

- Python 3.12; Homebrew is the tested setup for installing it.
- For the optional email daemon: macOS, tmux, Xcode or Xcode Command Line Tools
  with Swift, a configured Mail.app account, and Automation permission for
  CourseFinderMailer to control Mail.app.

## Install steps

1. Clone the repository and enter it:

   ```bash
   git clone <repo-url>
   cd course-finder-grid
   ```

2. Install the declared Homebrew dependency (Python 3.12):

   ```bash
   brew bundle
   ```

3. Install Python runtime dependencies with the project interpreter:

   ```bash
   source source_me.sh && python3 -m pip install -r pip_requirements.txt
   ```

4. Install development dependencies when you will run tests:

   ```bash
   source source_me.sh && python3 -m pip install -r pip_requirements-dev.txt
   ```

## Verify install

```bash
source source_me.sh && python3 build_grids_from_html.py --help
```

Expected output: a usage message listing `-t / --term` and `--subject`.

## Email daemon setup

Grid generation does not require the native helper. On macOS, install tmux if needed, build the
optional email helper at the repository root, then run the permission test. Click **Allow** if
macOS asks whether CourseFinderMailer may control Mail:

```bash
brew install tmux
./build_course_finder_mailer.sh
source source_me.sh && python3 test_email_permission.py
```

The permission test sends a real message through Mail.app. Then launch the daemon; each launch
runs another test email and starts scheduling only after the same helper identity succeeds:

```bash
./run_email_tmux.sh
```

See [USAGE.md](USAGE.md#email-report-daemon-tmux) for the helper permission, rebuild, and
session workflows.

## Troubleshooting

If the helper build cannot find Swift, install Xcode or Xcode Command Line Tools. The build
script invokes `xcrun swiftc`, verifies the app signature, and validates its `Info.plist`.

If the permission test is denied, enable CourseFinderMailer under **System Settings > Privacy &
Security > Automation**, then rerun the test. Rebuilding the helper gives it a new local ad-hoc
signature, so macOS can request Automation permission again.
