---
label: HealthKidz · standalone research application
title: "HealthKidz: start here"
subtitle: "One application, complete and on its own: how to open it, install it and test it, what it contains and what it does not show · 26 November 2026"
docstatus: "Adult-only research demonstration. Synthetic data. Local use only: never expose it to the internet."
running: "HealthKidz standalone application · start here"
---

This archive holds HealthKidz and nothing of any other application. It is an **adult-only research demonstration** with
synthetic data: it is not to be used by or with children. Passing its tests is not evidence of real-world child safety.
Every test named here was run by AI sessions of one model family; none is an independent validation.
`00_START_HERE.md` and `00_START_HERE.pdf` are the same text.

# 1. What it is

HealthKidz is a prototype of a family health companion (food, movement, sleep and feelings, as family missions with a
guide character, the Captain). It is one web page compiled from one JSX source, with a trust server behind it. It was
designed to answer open questions and to analyse meal photographs with an AI model. **In this edition no AI model is
connected, and the application says so on its screens:** safety answers come from fixed rules, and open questions get
the page's no-answer line. The trust server stores no message text; the tests check every table after every run.

# 2. Three ways to run it

| Level | What you get | What it needs |
|---|---|---|
| 1. Double-click | The application in its built-in local demonstration mode | A current browser. Nothing is installed |
| 2. One command | The application behind its access gateway, with its server-side services, on 127.0.0.1 | Linux, root through `sudo` |
| 3. Manual | The same, installed step by step, and the acceptance test | Linux, root, Python 3.11 or later; Chrome and Python Playwright for the test |

**What it depends on.** Level 1: nothing but the browser. Levels 2 and 3: Python 3.11 or later with the gateway's
pinned packages (starlette 1.7.0, uvicorn 0.54.0, jinja2 3.1.6 and their dependencies, listed with their versions in
`07_DEMONSTRATIONS/HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral/install/requirements.txt`; the scripts install them into a private environment if your Python lacks
them); OpenSSL, `setpriv` and `useradd`. The acceptance test also needs Chrome or Chromium and Python
Playwright (tested with 1.65). No AI service, API key, domain name or public address is needed or allowed.

**Level 1.** Extract the zip file, then open `01_OPEN_HEALTHKIDZ.html` in a browser. No server, no account, no internet connection is
needed; what you type stays in your browser. Close the tab to finish.

**Level 2.** On Linux, as your normal user (the script asks for your password for the steps that need root):

```
cd tools/full_local_preview
bash start-full-preview.sh healthkidz
```

The script installs the preview into `/opt/ocx-full-preview/healthkidz` on first use, starts it on 127.0.0.1 only (port
9611), issues a personal link and opens it in a separate browser window. **Press Ctrl+C** to stop;
`bash stop-full-preview.sh healthkidz` does the same from another terminal. `--no-browser` prints the link and the browser
flags instead of opening a window; `--fresh` reinstalls; `--port P` chooses another port. If your Python does not have
the gateway's packages, the script makes a private Python environment for the preview (this needs the `python3-venv`
package and internet access once) and installs nothing into the system Python. Use a machine that holds no personal
data. The script accepts only `healthkidz` here: the other application is not in this archive.

**Level 3.** As root, with an unused install root, a work folder and two free local ports:

```
cd 07_DEMONSTRATIONS
sh ../tools/student_setup_local.sh healthkidz \
   HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral /srv/hk-demo /root/hk-work 9645 9282
```

The script prints the command that starts the preview and the one that stops it.

After starting it, create the invented demonstration family of each test recipient (r1 to r4):

```
PY=$(cat /root/hk-work/python.txt)
"$PY" -I /srv/hk-demo/opt/healthkidz-preview/gateway/preview_admin.py \
   --config /srv/hk-demo/etc/healthkidz-preview/preview.json provision-hk --recipient r1
```

Run the acceptance test (it needs Chrome or Chromium and Python Playwright in the same Python):

```
cd HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral
PY=$(cat /root/hk-work/python.txt)
"$PY" -I tests/accept_healthkidz.py --env /root/hk-work/testenv.json \
   --evidence /root/hk-work/evidence --phase main
```

The builder's result, and the result of the run made on this archive for this edition: **66 pass, 0 fail, 1 recorded**. To clean up,
stop the preview, then delete the install root, the work folder and the two service accounts (hkpgw, hkpapp).
Document 03 gives every step in full, with a table of what to do if something fails.

# 3. What the archive contains

165 files. Every file except this page, its PDF, `APPLICATION_MANIFEST.json` and `SHA256SUMS.txt` is a
byte-for-byte copy of a file of the student research and engineering package of release R4; the manifest names, for
each file, the file it equals.

- `01_OPEN_HEALTHKIDZ.html`: the application as one page, for level 1.
- `07_DEMONSTRATIONS/HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral/`: the complete preview package. `app/` the application and its source; `gateway/` the access gateway;
  `install/`, `config/`, `systemd/` the installer and its configuration; `tests/` the acceptance test, the independence
  check and their data; `evidence/` the recorded results of the builder's runs; `tools/` the scripts that made each
  build from the one before, with their records; `docs/` the release report, the neutral-edition note and the status
  record.
- `tools/full_local_preview/`: the one-command launcher and its stop script, with their own README.
- `tools/student_setup_local.sh`: the setup script of level 3.
- `07_DEMONSTRATIONS/HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral/tools/heldout/`: the scripts that run a sealed set of messages through the trust server (document 10, D4).
- `records/`: the change records of the student package, release by release, unchanged: how this copy came to differ
  from the sealed preview. They list the files of both applications.
- Documents `00`, `01`, `02`, `03`, `05`, `09` and `10` of the student package, unchanged: what was tested and on which
  systems; the rules for use; the architecture; installation; the capability register; the source trees; reproducible
  demonstrations with the builder's results.

**The documents describe both applications of the student package.** Where they name the other application, the folder
`07_DEMONSTRATIONS/00_DOUBLE_CLICK_PREVIEW/`, documents 04, 06 or `08_READING/`, that material is not in this archive; the records they name are in `records/`.
The page that the documents call `00_DOUBLE_CLICK_PREVIEW/…` is `01_OPEN_HEALTHKIDZ.html` here. `check_independence.py`, which stops
one preview and checks that the other keeps working, needs both applications installed and cannot be run from this
archive alone.

# 4. Development status and known limits

Status: preview 1.0.0-rc3-neutral, a release candidate that the programme has not released for external hosting. The
release report in `07_DEMONSTRATIONS/HEALTHKIDZ_STANDALONE_PREVIEW_1.0.0-rc3-neutral/docs/rc3/` was written by the builder for the programme's own review of a hosted
preview; its status line, "not ready for external access", is about that hosted use, not about running the preview on
your own computer.

- **No AI model is connected.** Open questions and meal-photo analysis are switched off and say so. The path with a
  model (a semantic classifier, then a governed or generated reply) is in the source and is **unverified**.
- **The safety floor recognises listed wordings, not meaning.** The release report (section 6) gives the held-out
  evaluation, including what was missed.
- **The parent rule is an open design question.** A safety event from a message that names someone at home, or describes
  harm, touching or secrecy without naming someone outside the home, is withheld from the family account. A real
  service would pass it to a trained safeguarding contact; this preview has none, so such events stay on the server.
- It gives no medical advice. The parent view is marked as not connected to real authentication.
- Opened by double-click on a computer that is online, the page asks Google for its web font; that is its only
  request. Offline, and behind the gateway, it uses a system font.
- The original character artwork, clips and theme music are not included: plain placeholders stand in their place.
- The service unit in `systemd/` is included as written; it has not been tested under systemd.

# 5. What was tested for this edition, and what was not

On this archive as delivered, on one machine (Ubuntu 24.04 in a cloud container, as root; Python 3.12 in a private
environment made by the scripts; Node.js 22; Chrome for Testing and Playwright's Chromium, headless): the checksum list
after a fresh extraction; level 1 at a computer and a phone window size; level 2 (start, 127.0.0.1 only, personal link,
Ctrl+C, restart, `--fresh`, the stop script); level 3 (install, the acceptance test with the result above, clean-up).

**Not tested:** Windows 11 with any browser, and the Windows starter (read through only); WSL2; macOS; Linux systems
other than Ubuntu 24.04; Firefox, Safari and Edge; real phones and tablets; screen readers; a computer with a display
(every browser test ran headless); level 2 as an ordinary user with `sudo` (the builder tested that on the student
package; this edition's runs were made as root). If you use an untested system, record what happens: that is useful
evidence.

# 6. Checking the files

`sha256sum -c SHA256SUMS.txt` in this folder checks every file of the archive. `RELEASE_MANIFEST.json` inside the
preview folder describes the sealed preview; the `STUDENT_COPY_…` records beside it list every file that differs from
it, with both checksums.
