# Make your website follow your Btweakz theme

Btweakz can colour websites in your browser to match your desktop. For most sites that's all
automatic once you've set it up (below). If you **run your own website or web app**, you can
also make it follow Btweakz properly, with a few lines of CSS. This page is the whole recipe.

Nothing here touches your server. The theme lives in each computer's browser, so your laptop
and your desktop can each show their own theme, and anyone without Btweakz (a phone, a guest)
sees your site's normal look.

## 1. Set up the browser (once per computer)

1. Install [Tampermonkey](https://www.tampermonkey.net/) in Chrome or Chromium.
2. Open `chrome://extensions`, find Tampermonkey, click **Details**, and switch on:
   - **Allow access to file URLs** (Btweakz keeps the colours in a file on your computer), and
   - **Allow User Scripts** (Chrome 138 and later).
3. List your sites in `~/.config/btweakz/websites.txt`, one per line, in Tampermonkey's
   [match pattern](https://www.tampermonkey.net/documentation.php#meta:match) format:

   ```
   # my sites
   https://*.example.com/*
   https://photos.example.org/*
   ```

4. Apply any theme. Btweakz writes `~/.config/btweakz/websites/btweakz-websites.user.js`.
5. Open that file in Chrome (`file:///home/<you>/.config/btweakz/websites/btweakz-websites.user.js`)
   and press **Install**. (The tab behind the install page shows the script's code; that's normal.)

From then on, every theme you apply shows on those sites the next time you reload the page.
If you change `websites.txt`, apply a theme again and reinstall the script (Btweakz tells you).

## 2. What your page receives

On every listed site the script adds these to the page's `<html>` element:

| What | Example | Meaning |
|---|---|---|
| `--btz-base00` … `--btz-base0F` | `#1d2021` | The theme's 16 colours ([base16](https://github.com/tinted-theming/home/blob/main/styling.md)) |
| `--btz-font-ui` | `"Ubuntu Sans", system-ui, sans-serif` | The desktop's interface font (when Btweakz can read it from GNOME) |
| `--btz-font-mono` | `"Adwaita Mono", ui-monospace, monospace` | The desktop's monospace font |
| `data-btz-scheme` | `gruvbox-dark-hard` | Which theme is on. Present only when Btweakz is. |
| `data-btz-name` | `Gruvbox dark, hard` | The theme's display name, for showing to a person |
| `data-btz-mode` | `dark` or `light` | Whether the background is dark or light |

The `--btz-…` names are **CSS custom properties** (also called CSS variables). In base16 the
colours have fixed jobs:

| Slot | Job |
|---|---|
| `base00` | Page background |
| `base01` | Raised surfaces: cards, panels, bars |
| `base02` | Selection, highlighted rows |
| `base03` | Comments, faint text, disabled |
| `base04` | Secondary text |
| `base05` | Main text |
| `base06`, `base07` | Brighter text, rarely used |
| `base08` | Red: errors, delete |
| `base09` | Orange: warnings |
| `base0A` | Yellow: highlights, often a good accent |
| `base0B` | Green: success |
| `base0C` | Cyan |
| `base0D` | Blue: links |
| `base0E` | Purple |
| `base0F` | Brown, or a spare |

## 3. Use them in your CSS

Most sites already keep their colours in variables. If yours does, point them at Btweakz only
when Btweakz is there:

```css
/* Your site's normal look, unchanged. */
:root {
  --page-bg: #ffffff;
  --text:    #222222;
  --link:    #0066cc;
}

/* When this computer has Btweakz, wear its theme. */
:root[data-btz-scheme] {
  --page-bg: var(--btz-base00);
  --text:    var(--btz-base05);
  --link:    var(--btz-base0D);
}

/* Optional: tell the browser too, so scrollbars and form controls match. */
:root[data-btz-mode="light"] { color-scheme: light; }
:root[data-btz-mode="dark"]  { color-scheme: dark; }
```

Keying the rules on `[data-btz-scheme]` means nothing changes for visitors without Btweakz,
and you don't need a fallback colour in every `var()`.

Fonts work the same way. They're the fonts installed on that computer, so nothing is downloaded:

```css
:root[data-btz-scheme] body { font-family: var(--btz-font-ui, inherit); }
:root[data-btz-scheme] code, :root[data-btz-scheme] pre { font-family: var(--btz-font-mono, monospace); }
```

If your site doesn't use variables, you can still use the colours directly:

```css
:root[data-btz-scheme] body { background: var(--btz-base00); color: var(--btz-base05); }
```

## 4. Tips

- **Draw lines from the text colour, not `base02`.** Some themes put `base02` almost on top of
  `base00`, so borders vanish. A see-through text colour always shows:
  `border-color: color-mix(in srgb, var(--btz-base05) 18%, transparent);`
- **Keep your brand colour if it matters to you.** Following the theme's neutrals (backgrounds
  and text) while keeping your own accent is a perfectly good choice.
- **Check one light theme and one dark theme.** Many themes come in both.
- **Reading the colours from JavaScript:**
  `getComputedStyle(document.documentElement).getPropertyValue("--btz-base0D").trim()`.
  The script runs before your page's own scripts, but if you need to be certain, watch
  `data-btz-scheme` with a `MutationObserver`.
- **Sites you don't control** (someone else's web app) can be themed too, but that takes a
  separate userscript written for that site, and it can break when the site changes.
