# Homepages: your own new tab, in HTML and CSS

Btweakz's start page is Dash. A **homepage** is the other kind: a whole page someone made by hand,
that becomes your new tab in Chrome instead of Dash and wears whatever theme you apply. You can
make one, add one a friend made, or get one from the online gallery.

This page is written so you, or an AI helping you, can make one. `docs/homepage-example/` is a
complete one to start from (Porch Light: a greeting, a search box, six links).

## The rules

A homepage is **HTML and CSS, and nothing that runs.** That's the whole deal: anyone can put one
on their computer without wondering what it does.

- **A flat folder**: `index.html`, any `.css` files it links, and **PNG or JPG** pictures. No
  folders inside, no other kinds of file. At most 40 files, 6 MB, 4 MB a picture.
- **The name** is the page's `<title>`.
- **No JavaScript in any form**: no `<script>`, no `onclick=` or other `on…=`, no `javascript:`
  links. So no clock, no weather, nothing that changes by itself. (Dash does those.)
- **No frames, plugins or SVG** (`<iframe>`, `<object>`, `<embed>`, `<svg>`; an SVG file can hold a script).
- **Links** go to `https://`, `http://`, `mailto:` or `#a-place-on-the-page`.
- **Pictures and CSS come from the folder.** `<img src="cabin.jpg">`, `url(cabin.jpg)`,
  `<link rel="stylesheet" href="style.css">`. Nothing from the internet: no `@import`, no web fonts.
- **A search box** is a `<form method="get">` that sends to an `https://` address, with text,
  search, hidden and submit inputs.
- **Comments are plain**: `<!-- like this -->`, with no `<` or `>` inside.

`btweakz homepage check <folder>` says exactly what's wrong, line by line, or OK.

## Wearing the theme

Btweakz puts the theme on the page as CSS variables (the same ones websites get, see
[websites.md](websites.md)):

| Variable | What it is |
| --- | --- |
| `--btz-base00` … `--btz-base07` | background (00) through text (05) to brightest (07) |
| `--btz-base08` … `--btz-base0F` | red, orange, yellow, green, cyan, blue, purple, brown |
| `--btz-accent` | the theme's accent colour |
| `--btz-font-ui`, `--btz-font-mono` | this computer's fonts |

and `data-btz-mode="dark"` or `"light"` on `<html>`, for `[data-btz-mode="light"] …` rules.
Dash's fonts are there too, by name: `"Bricolage Grotesque"`, `"Righteous"`, `"JetBrains Mono"`.

Always give a fallback, so the page looks right opened as a plain file:
`color: var(--btz-base05, #d4be98);`

## Using one

```
btweakz homepage check ~/porch-light     # is it a homepage?
btweakz homepage add ~/porch-light       # keep it
btweakz homepage use porch-light         # make it your new tab
btweakz homepage use dash                # back to Dash
btweakz homepage                         # what you've got, * = your new tab
btweakz homepage remove porch-light
```

The new tab changes the next time you open one: there's no need to reload the extension.

## Why it's safe twice

`btweakz homepage check` refuses anything that could run or load something. Then, as the new tab,
the page is given a Content-Security-Policy that allows only Btweakz's own two scripts (the theme)
and no network at all. So even if the check missed something, it couldn't run, and couldn't fetch
anything. Pages shared to the online gallery are also read by a person before they're shown.
