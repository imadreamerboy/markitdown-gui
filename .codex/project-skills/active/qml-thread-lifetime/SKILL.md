---
name: qml-thread-lifetime
description: Use in this repo when Qt crashes intermittently in the GUI suite around a real conversion or shutdown.
---

# Qt object lifetime across conversion tests

Run the controller and QML tests in the same process. Running the failing test alone can mask native objects retained by earlier fixtures.

```sh
QT_QPA_PLATFORM=offscreen uv run --frozen --extra test python -m pytest -q \
  tests/ui_qml/test_controller.py tests/ui_qml/test_qml_load.py
```

On macOS, repeat the same command in fresh processes with `MallocScribble=1 PYTHONMALLOC=debug`. Keep the first failure and its crash report. A successful rerun alone does not establish a fix.

1. Check that the result model, proxy and queue have the controller as their Qt parent. If adding another model, include it in `test_workspace_models_are_released_on_the_gui_thread`.
2. Check the fixture teardown in `_close_main_qml`. Release the QML engine before its context object and deliver deferred deletes on the GUI thread. A Python callback can keep wrappers in a reference cycle until another thread triggers garbage collection.
3. If a Python conversion worker stalls only in tests, use `_wait_for_gui` to wait for an observable result. Verify the event loop runs and Python releases the GIL between checks.

Recheck the combined suite, including `test_convert_review_edit_and_export_subset_then_append`, and record failures and passes separately.
