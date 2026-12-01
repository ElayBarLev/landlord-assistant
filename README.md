# Landlord assistant

A Claude Desktop (Cowork) plugin for a landlord with several buildings, plus a small Windows program that catalogs her existing files without changing them.

- **Her guide, in French:** [setup/GUIDE.md](setup/GUIDE.md). One PowerShell line installs everything; then a few clicks in Claude and one prompt to paste.
- **The folder** `My Properties` (in her user folder, not in OneDrive) holds all her data. It is never in this repository. Never commit tenant names, addresses, leases or ledgers here.
- **The plugin** holds only generic instructions and updates itself. Her preferences live in her folder and are never overwritten.
- **The library program** (`librarian/`) reads approved folders read-only, every hour. It updates only when she reruns the setup line, so a person decides.

## What runs where

| Part | Runs | Updates |
|---|---|---|
| Skills and agents (`plugins/landlord`) | inside Claude | automatically, after `./release.sh` |
| Memory (`My Properties`) | her PC | by Claude, as she works |
| Library program and the reader (`landlord-library`) | her PC, hourly task | when she reruns the setup line |
| Weekly backup zip | her OneDrive, Google Drive or Dropbox folder | hourly task, once a week |
| Remote help (Tailscale, SSH, RustDesk) | her PC, only if she pasted your code | Windows and winget |

Claude reaches her originals only through `landlord-library originals`, a small read-only MCP server started by the plugin's `.mcp.json`. It has four tools (find, list, read text, view a page), no write tool, and checks every path against `library/folders.txt` after resolving links.

## Before the call (you, once)

1. **GitHub App for auto-sync:** open <https://github.com/apps/claude>, install it on **only** `landlord-assistant`.
2. **Your SSH key on GitHub:** `ssh-keygen -t ed25519`, then add `~/.ssh/id_ed25519.pub` at <https://github.com/settings/keys>. The remote step reads it from `https://github.com/ElayBarLev.keys`. Without it, no remote access is set up.
3. **Tailscale:** create a free account at <https://tailscale.com>, install it on your PC. Just before the call: Settings > Keys > Generate auth key, one-time, expires in 1 hour. Send it to her by message; she pastes it when the setup asks.
4. Ask her: laptop or desktop, and where her property papers are.

## The call

She follows [setup/GUIDE.md](setup/GUIDE.md) while you listen. You can also share her screen with RustDesk once remote help is set up, or with Chrome Remote Desktop (<https://remotedesktop.google.com/support>) the first time.

The setup line:

```
irm https://raw.githubusercontent.com/ElayBarLev/landlord-assistant/main/setup/install.ps1 | iex
```

It checks Windows and virtualization, opens the Claude download if missing, installs uv, installs the library program at this release's tag, installs Tesseract with winget (one Windows prompt), downloads pinned French, German and English OCR files, asks for her property folders (folder picker) and a backup place, registers the hourly task, optionally sets up remote help, copies the first prompt to her clipboard, and writes `My Properties\library\INSTALL-REPORT.txt` for you.

Then in Claude: quit and reopen Claude, turn off **Help improve Claude**, add the plugin, create the project with **My Properties**, paste the project instructions and the first prompt (all in the guide).

## Health check (monthly, from your PC)

```
tailscale status                                   # her PC's name, landlord-<computer>
ssh <her-windows-user>@landlord-<computer> landlord-library status
```

It shows the program version, the last run and problems, the last backup, OCR, the scheduled task and the log. The user name is in `INSTALL-REPORT.txt`. For the screen, connect RustDesk to her Tailscale address and set a permanent password with two-factor login the first time.

## Publish a change

Edit on `main`, then `./release.sh "what changed"`. It validates, tests, raises the version in the plugin, the program and the setup script, tags and pushes; a failed check pushes nothing. She gets plugin changes in a new task after the sync. Program changes reach her when she reruns the setup line (or you run it over SSH: `irm ... | iex` with `$env:LANDLORD_TEST=1` keeps her choices).

To raise more than the last number (1.1.x to 1.2.0), set the version in `plugin.json` first.

Undo: `git revert --no-edit HEAD && ./release.sh "Undo last change"`.

## Remove

- Program: `uv tool uninstall landlord-library` and `schtasks /Delete /TN LandlordLibrary /F`.
- Remote help: delete her device in your Tailscale admin, uninstall Tailscale and RustDesk, remove **OpenSSH Server** in Settings > Optional features.
- Her files and `My Properties` are unaffected.

## Known limits

- **Untested on her PC:** Cowork itself, plugin auto-sync on Windows (an open bug reports personal marketplaces not updating; fix: remove and re-add the marketplace), the reader inside Cowork, Windows Home.
- Cowork's own commands run in a Linux sandbox, so Claude cannot install or repair Windows programs. That is what the setup line and SSH are for.
- Not a lawyer or accountant. It drafts; she decides and sends.
- Cards are guessed from names; only important papers are described in full, the rest on demand.
- Card, IBAN, French social security and German tax ID numbers are removed from extracted text, not from images.
- Online-only OneDrive files are downloaded when read and stay on the PC.
- Old `.ppt`, `.msg` and similar files are listed by name only.
- Page images and text of approved folders are copied into `My Properties/library`. What Claude opens is processed by Anthropic.
