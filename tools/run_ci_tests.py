"""Noninteractive GUI regression runner.

On Windows the tests run on a hidden desktop (``hidden_desktop.py``): their windows do not appear and do not take
the focus. ``--show`` runs them on the screen instead."""
import argparse
import faulthandler
import os
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
import unittest
from unittest.mock import patch
from contextlib import ExitStack

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle_checkout import oracle_root  # noqa: E402
sys.path.insert(0, str(oracle_root()))
from ffarchitect.core.themes import guard_theme_changed  # noqa: E402


def unexpected(*args, **kwargs):
    raise AssertionError(f"Unexpected modal dialog in CI: {args!r}")


class CallbackAwareResult(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        self.callback_errors = []

    def stopTest(self, test):
        for error in self.callback_errors:
            self.addError(test, error)
        super().stopTest(test)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pattern", default="test*.py",
                        help="unittest discovery filename pattern (e.g. test_battle_effect_browser.py)")
    parser.add_argument("--list", action="store_true", help="List discovered test IDs without running them")
    parser.add_argument("--show", action="store_true", help="Windows: let the test windows appear on the screen")
    options = parser.parse_args(argv)
    if sys.platform == "win32" and not options.show and not options.list:
        import hidden_desktop
        arguments = [sys.executable, "-B", str(Path(__file__).resolve()), "--show", "--pattern", options.pattern]
        try:
            return hidden_desktop.run(arguments)
        except OSError as exc:
            print(f"The hidden desktop is not available ({exc}). Nothing was run; --show runs the tests on the "
                  "screen, where they open and close many windows.", file=sys.stderr)
            return 2
    runner = unittest.TextTestRunner(verbosity=2, resultclass=CallbackAwareResult)
    result = runner._makeResult()
    runner._makeResult = lambda: result

    def callback_error(self, typ, value, traceback):
        result.callback_errors.append((typ, value, traceback))
        sys.stderr.write(f"Unexpected Tk callback error: {typ.__name__}: {value}\n")

    # Individual tests may explicitly patch these functions for expected dialogs.
    faulthandler.enable()
    # Watchdog: hosted CI default 180 s; retail suites need longer (FFARCHITECT_TEST_TIMEOUT).
    faulthandler.dump_traceback_later(int(os.environ.get("FFARCHITECT_TEST_TIMEOUT", "180")), exit=True)
    try:
        with ExitStack() as stack:
            temporary = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(patch.dict(os.environ, {'FFARCHITECT_WORKSPACE_FILE': str(Path(temporary) / 'workspace.json')}))
            stack.enter_context(patch.object(tk.Tk, "report_callback_exception", callback_error))
            # Every root a test creates (probes included) gets the <<ThemeChanged>> guard the
            # editor installs on its own window; an unguarded root destroyed with the Windows
            # theme broadcast still pending prints "application has been destroyed".
            original_init, original_skip, display = tk.Tk.__init__, unittest.TestCase.skipTest, []

            def skip(self, reason):
                """Tests skip on a TclError because there may be no display; with one, it is a real failure."""
                if display and isinstance(sys.exc_info()[1], tk.TclError):
                    raise AssertionError(f"Not a missing display: {reason}") from sys.exc_info()[1]
                original_skip(self, reason)
            stack.enter_context(patch.object(unittest.TestCase, "skipTest", skip))

            def guarded_init(self, *args, **kwargs):
                original_init(self, *args, **kwargs)
                display.append(True)
                guard_theme_changed(self)
            stack.enter_context(patch.object(tk.Tk, "__init__", guarded_init))
            stack.enter_context(patch.object(messagebox, "_show", unexpected))
            for name in ("askdirectory", "askopenfilename", "askopenfilenames",
                         "asksaveasfilename", "askopenfile", "asksaveasfile"):
                stack.enter_context(patch.object(filedialog, name, unexpected))
            loader = unittest.TestLoader()
            suite = loader.discover(str(ROOT / "tests"), pattern=options.pattern)
            if options.list:
                def ids(tests):
                    for test in tests:
                        if isinstance(test, unittest.TestSuite):
                            yield from ids(test)
                        else:
                            yield test.id()
                for ident in ids(suite):
                    print(ident)
                if loader.errors:
                    for error in loader.errors:
                        print(error, file=sys.stderr)
                    return 1
                return 0 if suite.countTestCases() else 1
            if not suite.countTestCases():
                print("No tests matched the requested pattern", file=sys.stderr)
                return 1
            outcome = runner.run(suite)
        return 0 if outcome.wasSuccessful() else 1
    finally:
        faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    raise SystemExit(main())
