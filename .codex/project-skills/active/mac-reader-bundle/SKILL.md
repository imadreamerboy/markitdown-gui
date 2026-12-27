---
name: mac-reader-bundle
description: Use in this repo after changing local reader dependencies, Qt styles or the Apple silicon bundle.
---

# Check local readers in the Mac bundle

Run on an Apple silicon Mac with the macOS 26 SDK. A source run can compile its own helper and mask a missing packaged binary. Use an isolated build and a fresh home for the first check.

```sh
uv sync --locked --extra dev
scratch="$(mktemp -d)"
python="$PWD/.venv/bin/python"
"$python" -m PyInstaller MarkItDown.spec --noconfirm \
  --distpath "$scratch/dist" --workpath "$scratch/build"
bundle="$scratch/dist/MarkItDown.app"
codesign --force --deep --timestamp=none --sign - "$bundle"
codesign --verify --deep --strict "$bundle"
executable="$bundle/Contents/MacOS/MarkItDown"
mkdir "$scratch/empty"
HOME="$scratch/empty" CFFIXED_USER_HOME="$scratch/empty" \
  QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
  "$python" packaging/smoke_packaged_app.py --startup-timeout 4 \
  --executable "$executable" --check-backends --report "$scratch/fresh.json"
```

Inspect `checks` and `local_readers` in the receipt. On macOS 26, Vision should pass and Docling should be unavailable on a fresh profile. If using a test profile with Docling already installed, repeat with that home and a separate receipt. Both readers must recognise the generated image offline. The check never installs a model.

For PyInstaller size changes, compare `du -sk "$bundle"` and ZIP sizes separately. Keep the Qt Basic and macOS styles and the Fusion library linked by macOS controls. Recheck linkage after an ONNX Runtime upgrade. Compare `--print-markdown` output for the same mixed PDF, spreadsheet and screenshot before and after pruning.
