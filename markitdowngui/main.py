"""Main entry point for the MarkItDown GUI application."""

import sys

def main() -> None:
    """Start the GUI or run the internal package checks."""
    if sys.argv[1:2] in (["--copy-markdown"], ["--print-markdown"]):
        import os
        import subprocess
        from markitdowngui.core.finder import local_markdown

        try:
            text = local_markdown(sys.argv[2:])
            if sys.argv[1] == "--copy-markdown":
                subprocess.run(
                    ["/usr/bin/pbcopy"], input=text.encode("utf-8"), check=True,
                    env={**os.environ, "LC_ALL": "en_US.UTF-8"},
                )
            else:
                sys.stdout.buffer.write(text.encode("utf-8"))
        except Exception as exc:
            print(f"MarkItDown: {exc}", file=sys.stderr)
            sys.exit(1)
        return
    if "--check-package" in sys.argv[1:]:
        import argparse
        from pathlib import Path

        from markitdowngui.package_check import run_package_checks

        parser = argparse.ArgumentParser(description="Check packaged native backends.")
        parser.add_argument("--check-package", action="store_true", required=True)
        parser.add_argument("--report", type=Path, required=True)
        args = parser.parse_args()
        sys.exit(run_package_checks(args.report))

    from markitdowngui.ui_qml.app import main as run_qml_app

    sys.exit(run_qml_app())

if __name__ == '__main__':
    main()
