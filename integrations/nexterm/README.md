# btweakz → Nexterm terminal themes

Give the [Nexterm](https://github.com/gnmyt/nexterm) web terminal your whole btweakz
colorscheme library, and make switching between them a **browser refresh** rather than a
Docker rebuild.

Nexterm normally bakes its terminal palettes into a hardcoded `DEFAULT_TERMINAL_THEMES`
object in the client bundle, so adding one means a source edit plus a rebuild. This is a
**one-time** patch that makes the client also `fetch("/terminal-themes.json")` at boot and
merge it over the baked-in defaults. After that, `btweakz export-nexterm` regenerates that
JSON on the host and a refresh picks it up.

Nothing here is Nexterm-fork-specific — it layers onto the released upstream image.

---

## ⚠️ Read this before you build anything

**Never rebuild Nexterm's `engine` from source.** Nexterm ships a separate engine binary
(`Dockerfile.engine`, compiles guacamole-server from C) that handles the actual connection
protocols. Building it from current master produced a real, reproduced regression: **SSH
sessions close mid-typing** while the UI stays up. Direct SSH to the same host was rock
solid, which is what isolated the engine as the culprit.

Keep every modification scoped to `client/`. The `Dockerfile.themes` here does exactly
that — builds the client bundle, copies it over the released upstream image, engine
untouched.

Triage rule if something breaks later: **terminal disconnects → suspect the engine**
(revert to the pure upstream image to isolate). **UI or theme weirdness → suspect the
client layer.**

Also: `docker-start.sh` silently falls back to server-only mode — UI loads, no connection
can be opened — if the engine image is missing. If you can browse but not connect, that's
what happened.

---

## What's in here

| File | What it is |
|---|---|
| `preferences-context-fetch-merge.patch` | The one-time client patch. Adds the fetch, merges into `getTerminalTheme` / `getAvailableThemes`. ~40 lines. |
| `Dockerfile.themes` | Client-only rebuild layered onto the upstream image. |
| `docker-compose.example.yaml` | The bind mount that makes it live-reloadable. |
| `nexterm-themes.example.txt` | Starter curation manifest. |

---

## Setup

**1. Get a Nexterm source checkout** next to your compose file:

```bash
mkdir -p ~/docker/nexterm && cd ~/docker/nexterm
git clone https://github.com/gnmyt/nexterm.git src
```

**2. Apply the client patch:**

```bash
cd src
git apply /path/to/btweakz/integrations/nexterm/preferences-context-fetch-merge.patch
```

If upstream has moved and it doesn't apply, the patch is small enough to port by hand —
read it, it's one `useState`, one `useEffect`, and a spread-merge in two callbacks.

> Keep this checkout as a working tree with the patch applied. Don't `git stash` or
> `git checkout` in it casually — that's how you lose the patch and wonder why themes
> stopped appearing.

**3. Copy the compose + Dockerfile into place:**

```bash
cd ~/docker/nexterm
cp /path/to/btweakz/integrations/nexterm/Dockerfile.themes .
cp /path/to/btweakz/integrations/nexterm/docker-compose.example.yaml docker-compose.yaml
cp /path/to/btweakz/integrations/nexterm/nexterm-themes.example.txt nexterm-themes.txt
```

**Generate your own encryption key** and put it in `docker-compose.yaml`:

```bash
openssl rand -hex 32
```

It encrypts stored SSH credentials. Set it once before you add any servers — changing it
later orphans every saved connection.

**4. Generate the theme library.** The bind mount needs the file to exist before the
container starts, or Docker creates a *directory* there and the mount is useless:

```bash
export BTWEAKZ_NEXTERM_DIR=~/docker/nexterm   # where your compose + manifest live
btweakz export-nexterm
```

`BTWEAKZ_NEXTERM_DIR` tells btweakz where to find `nexterm-themes.txt` and where to write
`terminal-themes.json`. Put it in your shell rc. Or skip it and pass
`--manifest` / `--out` explicitly each time.

**5. Build and start:**

```bash
docker compose build && docker compose up -d
```

**6. Verify**, in this order — each step isolates a different failure:

```bash
curl -s localhost:6989/terminal-themes.json | head       # file is served
docker compose exec nexterm ls -l /app/dist/terminal-themes.json   # mount landed as a FILE
```

Then open the web UI → Settings → Terminal. Your schemes appear as preview cards alongside
the upstream ones. Selection is per-user and saved server-side.

---

## Day-to-day

```bash
btweakz export-nexterm --add rose-pine-dawn    # add to manifest + regenerate
btweakz export-nexterm --remove dracula
btweakz export-nexterm                          # regenerate from the manifest as-is
```

Then hard-refresh the browser. **No rebuild, no restart.**

Don't use `--all`. Nexterm's picker renders a live-preview card per theme; several hundred
of them makes the picker unusable. Curate the manifest — a dozen is plenty.

Re-apply the patch and re-run step 5 after any upstream Nexterm bump.

---

## How it maps

Same mapping as the ghostty adapter, so a scheme looks identical in both: `base00` →
background, `base05` → foreground and cursor, `Palette.ansi()` → the 16 ANSI slots.

The exporter writes a `_generated_by` key for provenance; the client skips any key starting
with `_`, and any non-object value, so metadata can never be mistaken for a theme.

The file is regeneratable output — don't hand-edit it. Edit the manifest and re-export.
