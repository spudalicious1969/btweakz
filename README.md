# Btweakz

**One colour theme for your whole desktop.** Pick a theme and Btweakz paints it everywhere at
once: GNOME's accent colour, the menus, the login screen, your folder icons, the wallpaper, and
your terminal apps.

![The Btweakz window wearing Winter Fox: a gallery of themes with their own wallpapers, Winter Fox selected, its preview, Edit colours and its wallpaper beside it](docs/screenshot.png)

Nearly 700 themes come with it, and 17 of them bring their own wallpaper; the rest put a quiet
gradient of their own colours on the desktop (never over a picture you chose yourself). You can also drop in
a picture you love: Btweakz shows the themes that match it, or lets you build a new one by
pointing at its colours.

It runs on **Ubuntu** and **Fedora** with the **GNOME** desktop (tested on Ubuntu 26.04 and
Fedora 45).

**See every theme online, no install needed: [btweakz.spudalicio.us](https://btweakz.spudalicio.us)**,
the Btweakz gallery: every starter, plus the themes and recipes friends have shared. Each theme
has its own page, with its wallpaper and downloads for your other computers.

---

## Install

Go to the [**Releases** page](https://github.com/spudalicious1969/btweakz/releases/latest) and
download one file:

- **Ubuntu:** `btweakz_<version>_all.deb`
- **Fedora:** `btweakz-<version>-1.noarch.rpm`

Then open your **Downloads** folder and double-click it. The Software app (App Center on Ubuntu)
opens; click **Install**. It fetches everything else Btweakz needs by itself.

If double-clicking doesn't offer to install it, use a terminal instead. In your Downloads
folder:

```bash
sudo apt install ./btweakz_*_all.deb          # Ubuntu
sudo dnf install ./btweakz-*.noarch.rpm       # Fedora
```

### Updates

Installing Btweakz also sets up its updates: new versions arrive with your system's own updates
(Software Updates on Ubuntu, Software on Fedora). There's nothing else to do. To turn them off,
delete `/etc/apt/sources.list.d/btweakz.sources` (Ubuntu) or set `enabled=0` in
`/etc/yum.repos.d/btweakz.repo` (Fedora).

### Themes for your other computers

The [Btweakz gallery](https://btweakz.spudalicio.us) has a page for each starter theme and each
theme friends have shared, with its wallpaper and downloads for a Mac or Windows: VS Code,
Chrome, Windows Terminal, Ghostty, Mattermost, website userscripts and recipes.

## First run

1. Open **Btweakz** from your apps (press the Super key and type *btweakz*).
2. Click a theme to see it on the right, with its wallpaper if it has one.
3. Click **Apply** (or double-click the theme).

**Wallpaper cut off at the edges?** GNOME fills the screen by cropping whatever doesn't fit
its shape, so on a wide or tall screen a corner can go missing. Under the wallpaper,
**Fit to screen** changes that: *Whole picture* shows all of it (with bars if the shapes
differ). It's your setting, not the theme's: applying a theme never changes it.

**Folder colours not showing?** They're painted onto the **Papirus** icons, so they only show
while Papirus is your icon theme (Ubuntu starts on Yaru, and GNOME's Settings has no switch for
it). When that's the case, applying a theme says so, with a **Use Papirus** button.

**It may ask for your password, twice.** The login screen and the folder colours live in
system folders, so GNOME asks for permission, once for each. Say no and everything else is
still themed.

Most things change straight away. A few need a nudge:

- **The login screen** shows the theme the next time you log out or restart.
- **Apps like Files and Settings** pick up the new accent when you reopen them.
- **Ghostty** reloads by itself (version 1.2 or later; older ones need Ctrl+Shift+,). A new
  window alone isn't enough: every window shares the one running Ghostty. tmux and btop change by
  themselves.

Changed your mind? Apply the theme you had before; that is the undo. For a safety net, open
the **☰** menu in the window's top bar and choose **Save known good**: you can go back to exactly
that setup later with **Restore known good**.

## Make a theme from a picture

Click **Match a picture…** and pick an image (or drag one onto the gallery).

- The gallery narrows to the themes that carry its colours, best first, with how many of the
  picture's colours each one has ("5 of 6 colours").
- **Keep it dark** keeps the list to dark themes, for a light picture you'd like a dark desktop
  from.
- Applying one from here also sets that picture as its wallpaper.

None quite right? **Build one from it…** opens the picture with dots on it, one for the
background, one for the text and some for the accents. Drag the dots onto the colours you want
and the preview repaints as you go. Click to add a dot, right-click one for its options, pinch
or Ctrl+scroll to zoom in, and click any colour in the list to type in your own. **Save** adds
your theme to the list of themes.

A quiet picture may only have two or three real colours, and the rest of the slots end up as
copies or too dim to read. **Invent the missing colours…** (under the list; it lights up when a
picture looks thin) offers a few ways to fill them in the voice of the colours that are there:
**In its own voice**, **Close kin** (each new colour leans toward its nearest real one, and
takes its brightness from the nearest light in the picture), **Softer** and **Bolder**. Click
one to try it on; the dots and the preview follow. Invented colours are marked ✦, and the saved
theme says which ones they were. Click one and choose **Back to the picture's** to keep the
picture's own colour in that slot.

Themes you make are kept in `~/.local/share/btweakz/themes/`.

## Start from a theme you like

Nearly right? Select it and click **Edit colours…**. Its sixteen colours are listed by job
(Ground, Text, the accents). Pick one, then type a colour, choose one, or use the eyedropper:
click anywhere on the theme's picture, or on one of the picture's main colours under it. The
preview follows, and the text's contrast on the ground is shown as you go. **Save as new theme**
keeps the original exactly as it was: your version gets its own name, says what it's based on,
and keeps the picture.

## Share a theme

Made one you're proud of? Select it and click **Share this theme…** (it shows on themes you made,
or changed). Say what name to show, and who made the picture if it wasn't you. It goes to the
[Btweakz gallery](https://btweakz.spudalicio.us) with its picture, and appears on the
"Shared by friends" shelf, with your name on it, once someone has looked at it. No account needed.
From the command line: `btweakz share <theme> --maker "Your name"` (add `--dry-run` to see
exactly what would be sent). Only the picture's pixels go: the hidden details a photo carries
(where it was taken, the camera) are left behind, and so is where the picture sits on your computer.

## Browse online

**Browse online…** shows the themes friends have shared on the gallery (and any starter your copy
doesn't have yet). **Get** adds one to your themes, picture and all, ready to apply. A theme you
already have is never overwritten. From the command line: `btweakz browse`, then
`btweakz get <theme>`.

On the gallery's own pages, **Get in Btweakz** does the same from your browser: it opens Btweakz,
which shows the theme and asks before adding it. (The first time, the browser asks whether to open
Btweakz.)

## Give a theme to a friend

Select a theme and click **Export…**: you get one `.btweakz` file with the theme and its
picture. Send it however you like: email, a chat, a USB stick, no internet needed. When they open it
(double-click it, click it in the browser's downloads, or choose **☰ → Import a theme file…** in
Btweakz), Btweakz shows them the theme and asks before adding it. The gallery has a `.btweakz`
for every theme too. From the command line: `btweakz pack <theme>` and `btweakz add <file>`.

## Recipes: teach it a new app

Btweakz knows the apps in the table below. A **recipe** teaches it one more: a small file with the
app's colour settings, where the colours are blanks Btweakz fills in from each theme. There are
three kinds:

- **terminal**, for an app on this computer (cmus is one, and comes with Btweakz). Every theme
  you apply reaches it, like any other app here.
- **web**, for a website, or a web app you run yourself: Btweakz turns it into a userscript, the
  same as Reddit and the web apps below. A web recipe can only change colours; Btweakz refuses
  one that could load anything or read the page.
- **copy**, for an app somewhere else: text to copy or download.

**Getting one:** the gallery's **Recipes** shelf has a page for each, showing exactly what it
writes. **Get in Btweakz** opens Btweakz, which shows you everything it will do, in your colours,
and asks before adding it. **Making one:** most people ask an AI assistant to write it from
[docs/recipes.md](docs/recipes.md), then check it with `btweakz recipe check <file>` and add it
with `btweakz recipe add <file>`. **Sharing one:** your own recipe's row in **Apps…** has a share
button (or `btweakz recipe share <id> --maker "Your name"`); someone reads it before it's on the
gallery. `btweakz recipe list` shows what you have; `btweakz recipe remove <id>` takes one away.

## What it themes

Btweakz themes whatever it finds and quietly skips the rest. Nothing needs setting up first,
but each of these adds to the effect if you use it:

| | |
|---|---|
| **GNOME** | the accent colour, the wallpaper, the login screen, and the title bar GNOME puts on older apps that have none of their own (Spotify, for one). The top bar's menus need the **User Themes** extension |
| **GNOME extensions** | **Dash to Panel** and **Open Bar**, if you have them |
| **Folder icons** | the **Papirus** icon theme with `papirus-folders` ([installing Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme#installation)) |
| **Terminals** | **Ghostty**; inside it **tmux**, **btop**, **yazi**, **weechat**, **aerc**, **fastfetch**, **cmus**, **leaf** |
| **Editors** | **VS Code** (installs and picks a theme called *Btweakz*), **MarkText** |
| **Chrome / Chromium** | a theme in `~/.config/btweakz/chrome-theme/`, and **Dash**, a new-tab page in your colours, in `~/.config/btweakz/start-page/`: load each once (see below) |
| **Firefox** | the whole window, and **Dash** as its new tab if you switch it on (see below) |
| **Discord** | only if you already use a client that takes themes: **Vesktop**, **Vencord**, **Equibop**, **Equicord** or **BetterDiscord**. Switch **Btweakz** on once in its Themes settings. Discord's own app can't be themed, and those clients are against Discord's terms, so Btweakz never installs one |
| **Tidal** | **[TIDAL Hi-Fi](https://github.com/Mastermindzh/tidal-hifi)**, the open-source desktop app. Pick **btweakz** once in its settings (**Ctrl+=**) under **Theming**; from version 9.1 an open window changes by itself, older ones when they start. White title bar on the Flatpak? Switch on **Show custom titlebar** there, and it wears the theme too |
| **Tidal**, the GNOME way | **[High Tide](https://flathub.org/apps/io.github.nokse22.high-tide)** from Flathub: nothing to set up. After a theme change, close it and open it again |
| **Google Messages** | **[Android Messages](https://flathub.org/apps/io.github.OrangeDrangon.android-messages-desktop)** from Flathub, an unofficial window for texting from an Android phone. In the app, switch on **Settings → Custom Stylesheet → Enable Custom Stylesheet** once. An open window changes by itself; its title bar and menus follow when you quit it and open it again |
| **Spotify** (the desktop app) | only if you already use **[Spicetify](https://spicetify.app)**. Press **Turn on** beside Spotify in **☰ → Apps…** once (or run `btweakz apps on spotify`), then restart Spotify. If Spotify's files are locked, as they are after a normal install, it offers to make your account their owner, with your password. After that an open Spotify changes by itself. When Spotify updates, its plain look comes back: apply a theme and restart it. Spicetify changes Spotify's own files, which Spotify doesn't support, so Btweakz never installs it |
| **Reddit**, **Google Meet**, and **Spotify** and **Tidal** (the web players) | through userscripts (see below; also on the gallery, per theme) |
| **Web apps** | **Element**, **Nexterm**, **Cypht** and **Mattermost**, at your own address (Element on app.element.io too), through userscripts (see below) |
| **Anything else** | a **recipe** (above) teaches Btweakz a new app or website |
| **Your own websites** | if you run sites of your own, they can follow your theme too: **Sites built for Btweakz** under Web apps ([docs/websites.md](docs/websites.md)) |

### Getting the apps

Already have some of these? Btweakz themes them as they are. For the rest, choose **☰ → Apps…** in the
window: it lists everything here, ticks off what you have, and has an **Install** button for each
one your system's software carries (it asks for your password, and the new app gets your current
theme straight away); the command it runs is shown underneath, with a copy button, if you'd rather type it. A few, like cmus on Fedora, live in an add-on repository such as RPM Fusion: the row says so, and Btweakz leaves turning that on to you. The others link to their own install pages. From a terminal,
`btweakz apps` shows the same list. Or get them all in one go:

```bash
# Ubuntu
sudo apt install ghostty tmux btop weechat aerc fastfetch papirus-icon-theme

# Fedora
sudo dnf install tmux btop weechat aerc fastfetch papirus-icon-theme
```

On Fedora, Ghostty comes from [its own install page](https://ghostty.org/docs/install/binary).
**yazi** isn't in either: see [yazi's install page](https://yazi-rs.github.io/docs/installation).
Folder colours also need **papirus-folders**, a small script from
[its own page](https://github.com/PapirusDevelopmentTeam/papirus-folders#installation).

**tmux's rounded tabs need a Nerd Font.** Ghostty has one built in; in another terminal, install
one from [nerdfonts.com](https://www.nerdfonts.com/) and pick it in the terminal's settings, or
the tabs show little boxes.

### tmux over SSH: the theme you're looking from

Normally tmux's bar wears the theme of the computer tmux runs on, so when you SSH from one
computer into another, the panes show your terminal's theme and the bar shows the other
computer's. To have the bar follow the computer you're **looking from**, turn on **Over SSH,
wear the theme you're looking from** under tmux in the Btweakz window, on the computer tmux
runs on (or run `btweakz tmux-follow on` there). Each screen then paints the bar in its own
theme, even when two computers are attached to the same session at once.

How it works: the bar asks for the terminal's own numbered colours ("colour 18") instead of
exact ones. A theme has 16 colours and the standard terminal 16 leave six of them out (the
bar's background, the borders, the orange), so Btweakz also teaches the terminal colours
16–21, the layout base16-shell uses. Whether the computer you're looking from knows them:

| Terminal | Colours 16–21 |
|---|---|
| **Ghostty**, themed by Btweakz | yes |
| **Nexterm**, with the userscript and the [terminal-theme patch](btweakz/userscripts/README.md#nextermuserjs) | yes |
| **Kitty**, **Alacritty**, **WezTerm**, **foot** | their configs can set them, but Btweakz doesn't theme these terminals yet |
| **Windows Terminal**, **GNOME Terminal**, **Ptyxis**, **Konsole**, **iTerm2**, **Terminal** (Mac), VS Code | not in their settings: parts of the bar show as stock blues (a navy bar, black pills) |

The last group would need a small script run on the computer you're looking from when a
terminal opens, sending each colour as an escape code (OSC 4), as base16-shell does. Btweakz
doesn't have one yet. Run it there, not on the far computer, or the far computer's theme
lands on your screen. The setting is off unless you turn it on.

### Chrome, once

Open `chrome://extensions`, switch on **Developer mode**, click **Load unpacked** and choose the
folder `~/.config/btweakz/chrome-theme`. After that each new theme replaces it; Chrome shows the
change the next time it starts.

### Firefox

Nothing to load: Btweakz colours Firefox once you've opened it at least one time. **Close Firefox and
open it again** after applying a theme; it reads its colours when it starts. Your own `userChrome.css`
rules are kept.

For **Dash in every new tab** (and as your home page), choose **☰ → Apps…** and switch on **Use it in
Firefox** under *Your new tab*, then close Firefox and open it again. It asks for your password the first
time, because Firefox only takes a new tab page from its system settings. A home page you set yourself
stays. From a terminal: `btweakz firefox-tab on` (or `off`). Dash there keeps its own links, separate
from Chrome's: **Export** and **Import** under its cog carry them across.

### Dash, your start page

Dash is a new-tab page: circles for the places you go, a clock and a search box, in your theme.
Load it like the theme: `chrome://extensions` → **Developer mode** → **Load unpacked** →
`~/.config/btweakz/start-page`. Chrome asks once whether to keep the new tab page: keep it. To have
it as your start page and home page too, in Chrome's settings set **On startup** to *Open the New
Tab page*, and under **Appearance** turn on **Show home button** with *New Tab page*. (Chrome on
Linux doesn't let an extension set those itself.)

Chrome puts a bar under any new tab page an extension provides, with the extension's name and
**Customize Chrome**. To hide it, right-click it and choose **Hide footer on New Tab page**.

It follows your theme: each apply rewrites it, and the next new tab wears the new colours. Make it
yours from the cog in the corner (or press **d**): change the circles and links, drag a circle to
move it, scroll over one to resize it. Everything you change stays in that browser. Press **t**
for the palette: it lists every theme on this computer, so you can pin one to Dash alone, or
*Follow this computer* again. **Export** and **Import** (under the cog) carry your whole setup,
links and layout, to another browser.

**Or a homepage instead of Dash.** A homepage is a whole page someone made in HTML and CSS (no
code that runs), wearing your theme just as Dash does. `btweakz homepage add <folder>`, then
`btweakz homepage use <name>`; `use dash` goes back. [docs/homepages.md](docs/homepages.md) says
how to make one, and `docs/homepage-example/` is one to start from.

### VS Code on another computer

Each apply also saves the theme as a file, `~/.config/btweakz/vscode/btweakz-theme.vsix`. Copy it
to the other computer, then in VS Code: **Extensions** → **⋯** → **Install from VSIX…**

### Reddit and web apps

Btweakz writes userscripts that paint websites in your theme: Reddit, Google Meet, the Spotify and Tidal web players, and web apps people run at
their own address: **Element** (Matrix chat; `app.element.io` works too), **Nexterm** (the web
terminal), **Cypht** (webmail) and **Mattermost** (chat: this computer gets its own theme while your
account's theme stays as it is everywhere else).

**In Chrome or Chromium:**

1. Install the **Tampermonkey** extension from the Chrome Web Store.
2. In `chrome://extensions`, open Tampermonkey's **Details** and switch on **Allow User Scripts**
   and **Allow access to file URLs**.
3. In Btweakz, choose **☰ → Apps…** and scroll to **Web apps**. For Element, Nexterm, Cypht or Mattermost, type its
   address (`mail.example.com`). Click **Add to browser**, then **Install** in the page that
   opens.

From then on those sites wear whatever theme you apply; reload the page to see a change. Change
an address and add it again.

**In Firefox:** install the [Violentmonkey](https://addons.mozilla.org/firefox/addon/violentmonkey/)
extension, then do step 3 (if you have Chrome as well, pick **Firefox** under **Browser** first).
Firefox doesn't let an extension read files, so there each script carries your theme's colours inside
it. After you change theme, press **Update** beside each one you use, and Install again.

A web recipe you've added shows up in the same list. From a terminal: `btweakz webapps`, `btweakz webapps set cypht
mail.example.com`, `btweakz webapps open cypht` (`--browser firefox` to choose).

## Something not working?

Open the **☰** menu in the window's top bar and choose **Something wrong?…**. It shows a report of what Btweakz sees on your
computer and what went wrong. Then:

- **Report on GitHub…** opens a new issue in your browser with the report already filled in.
  Add a line about what you were doing, look it over (it can show your folder and theme names),
  and send it. You need a free GitHub account.
- Or **Copy** it, and send it to whoever helps you.

Nothing is sent anywhere by itself. From a terminal it's `btweakz report`; paste it into
[a new issue](https://github.com/spudalicious1969/btweakz/issues/new).

## The command line and the terminal app

Btweakz also has a command line and a full-screen terminal app:

```bash
btweakz                      # the terminal app: browse, preview and apply
btweakz list                 # every theme
btweakz apply winter-fox     # apply one
btweakz match ~/Pictures/x.jpg
btweakz --help               # everything else
```

## Updating

Nothing to do: new versions arrive with your system's own updates (see **Updates** above). To
update by hand instead, download the newer file from the Releases page and install it the same
way. Either way, your own themes, recipes and settings are kept.

## Uninstalling

```bash
sudo apt remove btweakz      # Ubuntu
sudo dnf remove btweakz      # Fedora
```

Your apps keep the last theme until you change it. A few things to put back by hand, if you
want the stock look:

- **Login screen (Ubuntu):**
  `sudo update-alternatives --remove gdm-theme.gresource /usr/local/share/btweakz/gdm/btweakz-gdm.gresource`
- **Login screen (Fedora):**
  `sudo rm -r /etc/systemd/user/org.gnome.Shell@gdm.service.d/btweakz.conf /usr/local/share/btweakz`
- **Folders:** `papirus-folders -D`
- **Menus:** `dconf reset /org/gnome/shell/extensions/user-theme/name`

## Contributing

Themes, recipes and homepages are shared to the gallery from the app; code comes as a pull request. [CONTRIBUTING.md](CONTRIBUTING.md) says which is which.

## Credits

- The wallpapers are other people's art, gathered over the years. Where the artist is known,
  the theme's description names them.
- Most themes come from the [Tinted Theming](https://github.com/tinted-theming/schemes)
  community's base16 library.
- Folder colours are made from the [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme)
  icon theme.

Want to change Btweakz itself? See [docs/DEVELOPING.md](docs/DEVELOPING.md).

## License

MIT. See [LICENSE](LICENSE).
