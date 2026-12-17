from __future__ import annotations

import getpass
import socket
from functools import lru_cache
from pathlib import Path

from rich.console import Group
from rich.markup import escape
from rich.panel import Panel
from rich.text import Text

from ..adapters import tmux as tmux_adapter
from ..adapters.tmux import LEFT_ROUND, RIGHT_ROUND
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import DirectoryTree, Footer, Header, Input, Label, ListItem, ListView, LoadingIndicator, Static

from .. import adapters, library
from ..hooks import run_post_apply
from ..palette import BASE16_KEYS, IMAGE_EXTS, Palette, hex_to_rgb, write_overrides, write_wallpaper
from ..sources import ollama as ollama_source
from ..sources import wallpaper as wallpaper_source

def load_all_palettes() -> list[Palette]:
    out = []
    for f in library.files():
        try:
            out.append(Palette.from_toml(f))
        except Exception:
            pass
    return out


def _rgb(palette: Palette, slot: str) -> str:
    r, g, b = palette.rgb(slot)
    return f"rgb({r},{g},{b})"


def render_swatch_strip(palette: Palette, width: int = 2) -> str:
    parts = []
    for k in BASE16_KEYS:
        parts.append(f"[on {_rgb(palette, k)}]{' ' * width}[/]")
    return "".join(parts)


@lru_cache(maxsize=32)
def render_thumb(path: str, width: int = 36, rows: int = 10) -> Text | None:
    """The image cropped as the desktop would, in half-block cells; None if unreadable."""
    try:
        from PIL import ImageOps
        from ..pictures import open_picture
        with open_picture(path) as im:
            im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (width, rows * 2))
    except Exception:
        return None
    px = im.load()
    out = Text(no_wrap=True)
    for y in range(rows):
        for x in range(width):
            a, b = px[x, y * 2], px[x, y * 2 + 1]
            out.append("▀", style=f"rgb({a[0]},{a[1]},{a[2]}) on rgb({b[0]},{b[1]},{b[2]})")
        if y < rows - 1:
            out.append("\n")
    return out


def wallpaper_status(palette: Palette) -> str:
    """One plain line, no markup: what applying this theme does to the desktop."""
    path = palette.wallpaper_path()
    if path is not None:
        return f"Wallpaper: {path.name}"
    if palette.wallpaper:
        return f"Wallpaper: MISSING, desktop stays as it is ({Path(palette.wallpaper).expanduser()})"
    return "Wallpaper: none, your desktop stays as it is"


def render_detail(palette: Palette):
    """Return a Rich renderable: header + swatch grid + mock-terminal Panel + mock-tmux bar."""
    bg = _rgb(palette, "base00")
    bar_bg = _rgb(palette, "base01")
    fg = _rgb(palette, "base05")
    dim = _rgb(palette, "base03")
    delim = _rgb(palette, "base02")
    red = _rgb(palette, "base08")
    orange = _rgb(palette, "base09")
    yellow = _rgb(palette, "base0A")
    green = _rgb(palette, "base0B")
    cyan = _rgb(palette, "base0C")
    blue = _rgb(palette, "base0D")
    purple = _rgb(palette, "base0E")

    header_lines = [f"[bold {fg}]{palette.name}[/]"]
    if palette.description:
        header_lines.append(f"[{dim}]{palette.description}[/]")
    title = Text.from_markup("\n".join(header_lines))
    status = wallpaper_status(palette)
    wall = [Text(status, style=red if "MISSING" in status else fg)]
    if (pic := palette.wallpaper_path()) and (thumb := render_thumb(str(pic))):
        wall.append(thumb)
    header_lines = [""]

    # Two-column swatch grid: base00..base07 left, base08..base0F right
    labels = ["bg", "bg+", "bg++", "dim", "fg-", "fg", "fg+", "alt",
              "red", "orange", "yellow", "green", "cyan", "blue", "purple", "brown"]
    for i in range(8):
        l_key = BASE16_KEYS[i]
        r_key = BASE16_KEYS[i + 8]
        header_lines.append(
            f"  [on {_rgb(palette, l_key)}]    [/] "
            f"[{fg}]{l_key}[/] [{dim}]{palette.hex(l_key)}[/] "
            f"[{dim}]{labels[i]:<8}[/]"
            f"  [on {_rgb(palette, r_key)}]    [/] "
            f"[{fg}]{r_key}[/] [{dim}]{palette.hex(r_key)}[/] "
            f"[{dim}]{labels[i + 8]}[/]"
        )
    header_lines.append("")
    header_lines.append(f"[{delim}]{'─' * 60}[/]")
    header_lines.append("")
    header_lines.append(f"[bold {fg}]Mock terminal[/] [{dim}](on theme's actual bg)[/]")

    # Mock terminal — built as a Rich Text with the theme bg + a Panel so the
    # background fills cleanly to the edge (no jagged padding hack).
    term_body = Text.from_markup("\n".join([
        f"[{blue}]~/work[/] [{green}]❯[/] [{fg}]ls -la[/]",
        f"[{cyan}]drwxr-xr-x[/]  [{cyan}]src/[/]",
        f"[{fg}]-rwxr-xr-x[/]  [{green}]build.sh[/]",
        f"[{fg}]-rw-r--r--[/]  [{fg}]README.md[/]",
        f"[{dim}].git/[/]",
        "",
        f"[{blue}]~/work[/] [{green}]❯[/] [{fg}]git status[/]",
        f"[{fg}]On branch[/] [{green}]main[/]",
        f"[{yellow}]M[/]  src/main.rs",
        f"[{green}]A[/]  src/lib.rs",
        f"[{red}]D[/]  old.rs",
        "",
        f"[{blue}]~/work[/] [{green}]❯[/] [{fg}]echo[/] [{purple}]\"hello, $USER\"[/]",
        f"[{fg}]hello, {escape(getpass.getuser())}[/]",
        "",
        f"[{purple}]error[/][{fg}]: cannot find type[/] [{yellow}]Foo[/] [{fg}]in scope[/]",
        f"[{red}]  --> src/main.rs:42:13[/]",
        f"[{dim}]   |[/]",
        f"[{dim}]42 |[/]     [{orange}]let x: Foo = bar();[/]",
        f"[{dim}]   |[/]            [{red}]^^^[/] [{red}]not found[/]",
    ]))

    mock_panel = Panel(
        term_body,
        style=f"on {bg}",
        border_style=delim,
        padding=(1, 2),
        expand=True,
    )

    # Tmux bar mock — uses the tmux adapter's role resolution so what you see
    # here is exactly what `apply` will write.
    def _trgb(role: str, default_slot: str) -> str:
        slot = palette.role_slot(tmux_adapter.NAME, role, default_slot)
        return _rgb(palette, slot)

    session = _trgb("session_pill",       tmux_adapter.ROLES["session_pill"])
    active  = _trgb("active_window_pill", tmux_adapter.ROLES["active_window_pill"])
    hostpl  = _trgb("hostname_pill",      tmux_adapter.ROLES["hostname_pill"])
    inact   = _trgb("inactive_window_fg", tmux_adapter.ROLES["inactive_window_fg"])

    lr = LEFT_ROUND
    rr = RIGHT_ROUND
    tmux_body = Text.from_markup(
        # left: session pill
        f"[{session} on {bar_bg}]{lr}[/]"
        f"[{bg} on {session} bold] main [/]"
        f"[{session} on {bar_bg}]{rr}[/]"
        # spacer + inactive window
        f"[on {bar_bg}]  [/]"
        f"[{inact} on {bar_bg}]  0:zsh  [/]"
        # active window pill
        f"[{active} on {bar_bg}]{lr}[/]"
        f"[{bg} on {active} bold] 1:vim [/]"
        f"[{active} on {bar_bg}]{rr}[/]"
        # another inactive
        f"[{inact} on {bar_bg}]  2:irc  [/]"
        # filler pushes right pill to the edge
        f"[on {bar_bg}]{' ' * 28}[/]"
        # right: hostname pill
        f"[{hostpl} on {bar_bg}]{lr}[/]"
        f"[{bg} on {hostpl} bold] {escape(socket.gethostname().split('.')[0])} [/]"
        f"[{hostpl} on {bar_bg}]{rr}[/]"
    )
    tmux_panel = Panel(
        tmux_body,
        style=f"on {bar_bg}",
        border_style=delim,
        padding=(0, 0),
        expand=True,
        title=f"[bold {fg}]Mock tmux bar[/]",
        title_align="left",
    )

    return Group(
        title,
        *wall,
        Text.from_markup("\n".join(header_lines)),
        mock_panel,
        Text(""),  # one blank line between panels
        tmux_panel,
    )


class ApplyConfirm(ModalScreen[bool]):
    """Confirm-and-run modal for applying a palette."""

    BINDINGS = [
        Binding("escape", "dismiss(False)", "Cancel"),
        Binding("enter", "dismiss(True)", "Apply"),
        Binding("y", "dismiss(True)", "Apply"),
        Binding("n", "dismiss(False)", "Cancel"),
    ]

    def __init__(self, palette: Palette) -> None:
        super().__init__()
        self.palette = palette

    def compose(self) -> ComposeResult:
        files = []
        for name in adapters.available():
            mod = adapters.get(name)
            files.extend(mod.targets(self.palette.slug))
        files_str = "\n".join(f"  • {f}" for f in files)

        with Vertical(id="confirm-box"):
            yield Label(f"Apply [bold]{self.palette.name}[/] to all targets?", id="confirm-title")
            yield Label("Files to be touched:", id="confirm-sub")
            yield Static(files_str, id="confirm-files")
            yield Label(wallpaper_status(self.palette), id="confirm-wallpaper", markup=False)
            yield Label("[bold]Enter[/]/[bold]Y[/] = apply    [bold]Esc[/]/[bold]N[/] = cancel", id="confirm-help")


class Toast(ModalScreen[None]):
    """Brief modal showing a message."""

    BINDINGS = [
        Binding("escape", "dismiss", "Close"),
        Binding("enter", "dismiss", "Close"),
        Binding("space", "dismiss", "Close"),
    ]

    def __init__(self, message: str, title: str = "") -> None:
        super().__init__()
        self.message = message
        self.title_str = title

    def compose(self) -> ComposeResult:
        with Vertical(id="toast-box"):
            if self.title_str:
                yield Label(f"[bold]{self.title_str}[/]", id="toast-title")
            yield Static(self.message, id="toast-body")
            yield Label("[dim]press Enter to close[/]", id="toast-help")


class _ImageDirTree(DirectoryTree):
    IMAGE_EXTS = IMAGE_EXTS

    def filter_paths(self, paths):
        return [
            p for p in paths
            if p.is_dir() or p.suffix.lower() in self.IMAGE_EXTS
        ]


class WallpaperPicker(ModalScreen[tuple[Palette, str] | None]):
    """Pick an image, extract a palette, preview it, save or apply.

    Dismiss return value: (palette, action) where action in {"save", "apply"},
    or None if cancelled.
    """

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("s", "save", "Save"),
        Binding("a", "save_and_apply", "Save+Apply"),
    ]

    def __init__(self, themes_dir: Path) -> None:
        super().__init__()
        self.themes_dir = themes_dir
        self.extracted: Palette | None = None
        self.image_path: Path | None = None
        home = Path.home()
        self.start_dir = home / "Pictures" if (home / "Pictures").is_dir() else home

    def compose(self) -> ComposeResult:
        with Vertical(id="picker-box"):
            yield Label("[bold]Pick a wallpaper[/]", id="picker-title")
            yield Label(
                "[dim]navigate with ↑↓, Enter to expand or extract;"
                " [bold]S[/]=save  [bold]A[/]=save+apply  [bold]Esc[/]=cancel[/]",
                id="picker-help",
            )
            with Horizontal(id="picker-body"):
                yield _ImageDirTree(str(self.start_dir), id="picker-tree")
                with VerticalScroll(id="picker-preview-pane"):
                    yield Static(
                        "[dim]Select an image to extract a palette preview…[/]",
                        id="picker-preview",
                    )

    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        path = event.path
        if path.suffix.lower() not in _ImageDirTree.IMAGE_EXTS:
            return
        self.image_path = path
        preview = self.query_one("#picker-preview", Static)
        try:
            palette = wallpaper_source.extract_palette(path)
        except Exception as exc:
            preview.update(f"[red]Failed to extract: {exc}[/]")
            self.extracted = None
            return
        self.extracted = palette
        preview.update(render_detail(palette))

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_save(self) -> None:
        if self.extracted is None:
            return
        wallpaper_source.save_palette(self.extracted, self.themes_dir)
        self.dismiss((self.extracted, "save"))

    def action_save_and_apply(self) -> None:
        if self.extracted is None:
            return
        wallpaper_source.save_palette(self.extracted, self.themes_dir)
        self.dismiss((self.extracted, "apply"))


class ThemeWallpaperPicker(ModalScreen[tuple[str, str | None] | None]):
    """Choose the wallpaper a theme applies. Dismisses ("set", path), ("clear", None) or None."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("s", "use", "Use it"),
        Binding("c", "clear", "No wallpaper"),
    ]

    def __init__(self, palette: Palette) -> None:
        super().__init__()
        self.palette = palette
        self.image_path: Path | None = None
        home = Path.home()
        self.start_dir = home / "Pictures" if (home / "Pictures").is_dir() else home

    def compose(self) -> ComposeResult:
        with Vertical(id="picker-box"):
            yield Label(f"Wallpaper for {self.palette.name}", id="picker-title", markup=False)
            yield Label(
                "[dim]Enter previews;"
                " [bold]S[/]=use it  [bold]C[/]=no wallpaper  [bold]Esc[/]=cancel[/]",
                id="picker-help",
            )
            with Horizontal(id="picker-body"):
                yield _ImageDirTree(str(self.start_dir), id="picker-tree")
                with VerticalScroll(id="picker-preview-pane"):
                    yield Static(wallpaper_status(self.palette), id="picker-preview", markup=False)

    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        preview = self.query_one("#picker-preview", Static)
        width = min(64, self.query_one("#picker-preview-pane").content_size.width - 2)
        thumb = render_thumb(str(event.path), width, width // 3)
        self.image_path = event.path if thumb else None
        preview.update(Group(Text(event.path.name), thumb) if thumb else Text(f"Can't read {event.path.name}"))

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_use(self) -> None:
        if self.image_path is not None:
            self.dismiss(("set", str(self.image_path.resolve())))

    def action_clear(self) -> None:
        self.dismiss(("clear", None))


class PromptPicker(ModalScreen[tuple[Palette, str] | None]):
    """Prompt → Ollama → palette preview → save/apply/cancel.

    Dismiss return: (palette, "save" | "apply") or None.
    """

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("ctrl+s", "save", "Save"),
        Binding("ctrl+a", "save_and_apply", "Save+Apply"),
    ]

    def __init__(self, themes_dir: Path, model: str = ollama_source.DEFAULT_MODEL) -> None:
        super().__init__()
        self.themes_dir = themes_dir
        self.model = model
        self.generated: Palette | None = None
        self._busy = False

    def compose(self) -> ComposeResult:
        with Vertical(id="prompt-box"):
            yield Label("[bold]Describe a palette[/]", id="prompt-title")
            yield Label(
                f"[dim]Model: {self.model}  •  Enter to generate  •  "
                "[bold]Ctrl+S[/] save  •  [bold]Ctrl+A[/] save+apply  •  Esc cancel[/]",
                id="prompt-help",
            )
            yield Input(
                placeholder="e.g. dark and brown-ish, like a cozy library at night",
                id="prompt-input",
            )
            # Animated spinner shown while Ollama is working (hidden by default).
            yield LoadingIndicator(id="prompt-spinner", classes="hidden")
            yield Label("", id="prompt-status")
            with VerticalScroll(id="prompt-preview-pane"):
                yield Static(
                    "[dim]Type a description and press Enter…[/]",
                    id="prompt-preview",
                )

    def on_mount(self) -> None:
        self.query_one("#prompt-input", Input).focus()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id != "prompt-input":
            return
        prompt_text = event.value.strip()
        if not prompt_text or self._busy:
            return
        await self._generate(prompt_text)

    async def _generate(self, prompt_text: str) -> None:
        import asyncio
        preview = self.query_one("#prompt-preview", Static)
        spinner = self.query_one("#prompt-spinner", LoadingIndicator)
        status = self.query_one("#prompt-status", Label)
        prompt_input = self.query_one("#prompt-input", Input)

        # Show busy state — spinner visible, status text, input disabled.
        self._busy = True
        spinner.remove_class("hidden")
        status.update(f"[yellow][bold]Thinking…[/]  asking {self.model} (15–60s)[/]")
        preview.update("")
        prompt_input.disabled = True
        # Force a redraw before we hand the loop over to the thread call.
        await asyncio.sleep(0)
        self.refresh()
        await asyncio.sleep(0)

        try:
            palette = await asyncio.to_thread(
                ollama_source.generate_palette,
                prompt_text,
                model=self.model,
                timeout=180,
            )
        except ollama_source.OllamaError as e:
            status.update("[red]Generation failed.[/]")
            preview.update(f"[red]Ollama error:[/] {e}\n\n[dim]Edit the prompt and press Enter to try again.[/]")
            self.generated = None
            return
        except Exception as e:
            status.update("[red]Unexpected error.[/]")
            preview.update(f"[red]{type(e).__name__}:[/] {e}")
            self.generated = None
            return
        finally:
            self._busy = False
            spinner.add_class("hidden")
            prompt_input.disabled = False

        self.generated = palette
        status.update(f"[green]✓[/] [bold]{palette.name}[/]  [dim]— Ctrl+S to save, Ctrl+A to save & apply[/]")
        preview.update(render_detail(palette))

    def action_cancel(self) -> None:
        if self._busy:
            return
        self.dismiss(None)

    def action_save(self) -> None:
        if self.generated is None or self._busy:
            return
        ollama_source.save_palette(self.generated, self.themes_dir)
        self.dismiss((self.generated, "save"))

    def action_save_and_apply(self) -> None:
        if self.generated is None or self._busy:
            return
        ollama_source.save_palette(self.generated, self.themes_dir)
        self.dismiss((self.generated, "apply"))


class BTweakzApp(App):
    CSS = """
    Screen {
        background: $surface;
    }
    #sidebar {
        width: 32;
        border: round $primary;
        padding: 0 1;
    }
    #filter {
        margin-bottom: 1;
    }
    #theme-list {
        height: 1fr;
    }
    #detail {
        border: round $primary;
        padding: 1 2;
    }
    #detail-pane {
        height: auto;
    }
    #confirm-box, #toast-box {
        width: 70;
        height: auto;
        max-height: 30;
        padding: 1 2;
        border: round $accent;
        background: $surface;
    }
    #confirm-title, #toast-title {
        margin-bottom: 1;
    }
    #confirm-sub {
        margin-bottom: 1;
    }
    #confirm-files {
        margin-bottom: 1;
        height: auto;
    }
    #confirm-wallpaper {
        margin-bottom: 1;
    }
    #toast-body {
        height: auto;
        margin-bottom: 1;
    }
    #picker-box {
        width: 90%;
        height: 90%;
        padding: 1 2;
        border: round $accent;
        background: $surface;
    }
    #picker-title {
        margin-bottom: 0;
    }
    #picker-help {
        margin-bottom: 1;
    }
    #picker-body {
        height: 1fr;
        layout: horizontal;
    }
    #picker-tree {
        width: 40;
        border-right: solid $primary-darken-2;
        padding-right: 1;
    }
    #picker-preview-pane {
        padding-left: 2;
    }
    #prompt-box {
        width: 90%;
        height: 90%;
        padding: 1 2;
        border: round $accent;
        background: $surface;
    }
    #prompt-title { margin-bottom: 0; }
    #prompt-help { margin-bottom: 1; }
    #prompt-input { margin-bottom: 1; }
    #prompt-spinner { height: 1; margin-bottom: 1; }
    #prompt-spinner.hidden { display: none; }
    #prompt-status { margin-bottom: 1; }
    #prompt-preview-pane { height: 1fr; }
    """

    BINDINGS = [
        Binding("a", "apply", "Apply"),
        Binding("w", "theme_wallpaper", "Wallpaper"),
        Binding("i", "from_wallpaper", "New from image"),
        Binding("p", "from_prompt", "From prompt"),
        Binding("x", "shuffle_tmux", "Shuffle tmux"),
        Binding("s", "save_overrides", "Save tmux"),
        Binding("z", "reset_overrides", "Reset tmux"),
        Binding("slash", "focus_filter", "Filter"),
        Binding("q", "quit", "Quit"),
        Binding("ctrl+c", "quit", "Quit", show=False),
    ]

    filter_text: reactive[str] = reactive("")

    def __init__(self) -> None:
        super().__init__()
        self.palettes: list[Palette] = load_all_palettes()
        self._displayed: list[Palette] = list(self.palettes)
        self.current: Palette | None = self.palettes[0] if self.palettes else None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            with Vertical(id="sidebar"):
                yield Input(placeholder="/ filter…", id="filter")
                yield ListView(id="theme-list")
            with VerticalScroll(id="detail"):
                yield Static(id="detail-pane")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "btweakz"
        self.sub_title = f"{len(self.palettes)} themes"
        self._refresh_list()
        self._refresh_detail()

    def _filtered_palettes(self) -> list[Palette]:
        if not self.filter_text:
            return self.palettes
        needle = self.filter_text.lower()
        return [
            p for p in self.palettes
            if needle in p.name.lower() or needle in p.description.lower()
        ]

    def _refresh_list(self) -> None:
        lv = self.query_one("#theme-list", ListView)
        self._displayed = self._filtered_palettes()
        # remove_children is synchronous and predictable; clear() is async.
        lv.remove_children()
        for p in self._displayed:
            strip = render_swatch_strip(p, width=2)
            lv.append(ListItem(Static(f"{p.name}\n{strip}")))
        if self._displayed:
            lv.index = 0
            self.current = self._displayed[0]
            self._refresh_detail()

    def _refresh_detail(self) -> None:
        pane = self.query_one("#detail-pane", Static)
        if self.current is None:
            pane.update("[dim]No themes available. Drop palette .toml files in the themes/ directory.[/]")
            return
        pane.update(render_detail(self.current))

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        lv = event.list_view
        if lv.index is None or not (0 <= lv.index < len(self._displayed)):
            return
        self.current = self._displayed[lv.index]
        self._refresh_detail()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "filter":
            self.filter_text = event.value
            self._refresh_list()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "filter":
            lv = self.query_one("#theme-list", ListView)
            lv.focus()

    def action_focus_filter(self) -> None:
        self.query_one("#filter", Input).focus()

    def action_apply(self) -> None:
        if self.current is None:
            return
        self.push_screen(ApplyConfirm(self.current), self._handle_apply_confirmed)

    def _handle_apply_confirmed(self, confirmed: bool | None) -> None:
        if not confirmed or self.current is None:
            return
        palette = self.current
        results = []
        for name in adapters.available():
            mod = adapters.get(name)
            try:
                r = mod.apply(palette, dry_run=False)
                if r.get("skipped"):
                    results.append(f"[dim]–[/] {name}: {escape(str(r['skipped']))}")
                elif r.get("errors"):
                    results.append(f"[red]✗[/] {name}: {escape(str(r['errors']))}")
                else:
                    results.append(f"[green]✓[/] {name}: {r.get('config_set', 'applied')}")
            except Exception as e:
                results.append(f"[red]✗[/] {name}: {e}")
        hook = run_post_apply(palette)
        if hook:
            results.append(f"[dim]post-apply:[/] {escape(hook)}")
        msg_lines = list(results)
        msg_lines.append("")
        msg_lines.append("[dim]Reload each app to see changes.[/]")
        self.push_screen(Toast("\n".join(msg_lines), title=f"Applied {palette.name}"))

    def action_shuffle_tmux(self) -> None:
        """Random-but-coherent reassignment of accent slots to tmux pill roles."""
        if self.current is None:
            return
        roles = tmux_adapter.shuffle_roles(self.current)
        self.current.overrides[tmux_adapter.NAME] = roles
        self._refresh_detail()
        summary = "  ".join(f"[bold]{r.replace('_', ' ')}[/]={roles[r]}" for r in
                            ("session_pill", "active_window_pill", "hostname_pill", "border_active"))
        self.notify(f"Shuffled — {summary}\n[dim]press X again to re-shuffle, S to save, Z to reset[/]",
                    title="Tmux shuffle", timeout=4)

    def action_save_overrides(self) -> None:
        if self.current is None:
            return
        roles = self.current.overrides.get(tmux_adapter.NAME, {})
        write_overrides(library.editable(self.current.slug), tmux_adapter.NAME, roles)
        self.notify(f"Saved tmux colours to {self.current.name}.\n"
                    "Run [bold]apply[/] (or press [bold]a[/]) to flush to your actual tmux.",
                    title="Tmux colours saved", timeout=4)

    def action_reset_overrides(self) -> None:
        if self.current is None:
            return
        self.current.overrides.pop(tmux_adapter.NAME, None)
        self._refresh_detail()
        self.notify("Tmux colours back to default (not yet saved — press S to persist).", timeout=3)

    def action_theme_wallpaper(self) -> None:
        if self.current is not None:
            self.push_screen(ThemeWallpaperPicker(self.current), self._handle_theme_wallpaper)

    def _handle_theme_wallpaper(self, result: tuple[str, str | None] | None) -> None:
        if result is None or self.current is None:
            return
        _, image = result
        write_wallpaper(library.editable(self.current.slug), image)
        self.current.wallpaper = image
        self._refresh_detail()
        self.notify(f"{wallpaper_status(self.current)}. Press [bold]a[/] to apply.", title=self.current.name, timeout=4)

    def action_from_wallpaper(self) -> None:
        self.push_screen(WallpaperPicker(library.USER_DIR), self._handle_wallpaper_result)

    def action_from_prompt(self) -> None:
        self.push_screen(PromptPicker(library.USER_DIR), self._handle_wallpaper_result)

    def _handle_wallpaper_result(self, result) -> None:
        if result is None:
            return
        palette, action = result
        # Refresh palette library so the new theme appears in the list.
        self.palettes = load_all_palettes()
        self._refresh_list()
        # Select the freshly-saved palette in the list, if present.
        for i, p in enumerate(self._displayed):
            if p.slug == palette.slug:
                self.current = p
                self.query_one("#theme-list", ListView).index = i
                break
        self._refresh_detail()
        self.sub_title = f"{len(self.palettes)} themes"
        if action == "apply":
            self.action_apply()
        else:
            self.push_screen(Toast(
                f"Saved [bold]{palette.name}[/] to themes/{palette.slug}.toml.\n"
                "Press [bold]a[/] to apply, or browse other themes.",
                title="Wallpaper imported",
            ))


def run() -> None:
    BTweakzApp().run()
