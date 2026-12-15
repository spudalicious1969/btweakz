import sys


def main():
    if len(sys.argv) == 1:
        from .tui.app import run as run_tui
        run_tui()
    else:
        from .cli import main as cli_main
        cli_main()


if __name__ == "__main__":
    main()
