# Contributing to Btweakz

Thanks for wanting to add something. There are two doors, and which one you use depends on what
you made.

## Colours and pages: share them from the app

**Themes, recipes and homepages** are things anyone can make without touching Btweakz's code, and
they go to the [gallery](https://btweakz.spudalicio.us), not here.

| You made | Share it with |
|---|---|
| a **theme** | **Share this theme…** in the window, or `btweakz share <theme> --maker "Your name"` ([README](README.md#share-a-theme)) |
| a **recipe** (a new app's colours, as text with blanks) | `btweakz recipe share <id> --maker "Your name"` ([docs/recipes.md](docs/recipes.md)) |
| a **homepage** (a new-tab page in HTML and CSS) | the **Share** button beside it ([docs/homepages.md](docs/homepages.md)) |

No account needed. A person reads each one before it goes up. Recipes and homepages can only
**paint**: nothing in them may run, and Btweakz refuses one that tries. That's what makes a quick
read enough.

## Code: a pull request

Anything that **runs** goes through GitHub, where every line can be read: a new adapter, a site
userscript like Reddit's or Spotify's, a fix, a change to the window.

1. **Fork** this repository and make a branch.
2. Read [docs/DEVELOPING.md](docs/DEVELOPING.md) first: how to run it from a checkout, and how the
   pieces fit.
3. Make your change. Test it the way the developing guide says (a clean `ubuntu:26.04` or
   `fedora:45` container, an ordinary user, the built package) and **look at the pixels**: a
   screenshot of the change working is the best thing a pull request can carry.
4. Open a **pull request** saying what it does and why.

It's merged when it's been read and it fits. Not every good idea will, and a "no" is about the
project, not about you.

### What a change needs to keep

- **No AI-picked colours.** Colours come from the palette or from a picture, measured. A model
  may suggest, never decide.
- **The palette is the currency.** A new app is a new adapter (`NAME`, `targets(slug)`,
  `apply(palette, dry_run)`) or a new recipe; something missing on a computer is a skip, never
  an error.
- **Never overwrite a file a person made.** Btweakz only rewrites files carrying its generated
  marker.
- **Every dependency must exist as a distro package** on Ubuntu and Fedora (see the packaging
  files), and nothing may resolve to a local path.
- **Contrast is reported, never forced.** A theme's colours are the theme.

## Found a bug?

Click the **?** button in the window's top bar, then **Report on GitHub…**. It fills an issue in
with what Btweakz sees on your computer. Add a line about what you were doing. That's the most
useful bug report there is.
