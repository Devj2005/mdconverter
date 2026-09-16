# MD Converter

Drag a file in. Get Markdown out. Drag Markdown in. Get a PDF out.

No upload, no account, no watermark, no "3 free conversions remaining". It runs
on your own laptop and your files never touch the internet.

![The app window](screenshot.png)

## Why this exists

Converting a lecture PDF or a `.docx` into Markdown usually means finding a
website, uploading coursework to a server you know nothing about, and dodging
ads on the way to a download button. Half of them cap you at five files. Some
quietly keep what you upload.

This does the same job offline, in one window, with no limit.

Useful if you:

- take notes in Markdown (Obsidian, Notion, plain files) and keep receiving
  Word documents and PDFs
- want lecture slides as text you can search, quote, or paste into an AI tool
- need to hand in a clean PDF but would rather write in Markdown
- have a folder of mixed files and want the lot converted in one go

## Install

Needs macOS or Linux, and Python 3.10 or newer.

```bash
git clone https://github.com/YOURNAME/mdconverter.git
cd mdconverter
bash install.sh
```

The installer pulls the system graphics libraries, builds an isolated Python
environment so nothing on your machine is disturbed, and creates a launcher.
Takes a few minutes, mostly downloading.

**macOS** — opens from `~/Applications/MD Converter.app` or Spotlight.
If your `python3` is Apple's built-in 3.9, run `brew install python@3.12` first,
then `PATH="/opt/homebrew/opt/python@3.12/libexec/bin:$PATH" bash install.sh`.

**Linux** — appears in your applications menu, or run `mdconverter`.

## Using it

Drag files onto the window. Drop a whole folder and it works through everything
inside. Double-click any result to open it.

| Output setting | What happens |
|---|---|
| **Auto** | `.md` files become PDF, everything else becomes `.md` |
| **Markdown** | everything becomes `.md` |
| **PDF** | everything becomes PDF, via Markdown on the way |

Nothing is ever overwritten. A repeat conversion writes `report (1).md`.

## What it handles

**Into Markdown** — PDF, Word, PowerPoint, Excel, HTML, CSV, JSON, XML, EPUB,
RTF, ODT, images (reads embedded text), audio (transcribes), ZIP archives, and
plain text or source code of any kind.

**Out of Markdown** — PDF, with page numbers, styled tables, code blocks and
blockquotes.

PDFs get a layout-aware extractor rather than a plain text dump, so headings,
bold text and tables survive the trip instead of collapsing into a wall of
text. That difference is the main reason this exists rather than a shell alias.

## How it's put together

- `mdconvert.py` — the window, drag-and-drop, and theming
- `converter.py` — the conversion engine, no GUI attached
- `install.sh` — dependencies, virtual environment, launchers

The engine works standalone if you want it in a script:

```bash
~/.local/share/mdconverter/venv/bin/python converter.py notes.docx essay.md
```

Built on [MarkItDown](https://github.com/microsoft/markitdown),
[PyMuPDF](https://pymupdf.readthedocs.io), [WeasyPrint](https://weasyprint.org)
and [Qt](https://www.qt.io) via PySide6.

## Troubleshooting

**"PDF engine unavailable"** — the graphics libraries are missing.
Fedora: `sudo dnf install pango cairo`. macOS: `brew install pango libffi`.

**macOS won't open the app** — right-click it and choose Open, then confirm.
First launch only.

**Linux: `mdconverter: command not found`** — add `~/.local/bin` to your PATH:
`echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc`

**A file fails** — the row turns red and says why. The rest of the batch
carries on.

## Contributing

Issues and pull requests welcome. If a file type fails to convert, open an
issue saying which format and what the row said. 

- Windows — not supported yet. The GUI and most conversions would work, but the installer and PDF export need porting. Contributions welcome.

## Licence

MIT — see [LICENSE](LICENSE). Note that PyMuPDF, used for reading PDFs, is
AGPL-licensed; that has no bearing on personal use, but matters if you bundle
this into something you distribute.
