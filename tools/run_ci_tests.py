"""Noninteractive GUI regression runner for hosted CI."""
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
sys.path.insert(0, str(Path(os.environ.get('FFORACLE_DIR', ROOT.parent / 'Python')).resolve()))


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


def main():
    runner = unittest.TextTestRunner(verbosity=2, resultclass=CallbackAwareResult)
    result = runner._makeResult()
    runner._makeResult = lambda: result

    def callback_error(self, typ, value, traceback):
        result.callback_errors.append((typ, value, traceback))
        sys.stderr.write(f"Unexpected Tk callback error: {typ.__name__}: {value}\n")

    # Individual tests may explicitly patch these functions for expected dialogs.
    faulthandler.enable()
    faulthandler.dump_traceback_later(180, exit=True)
    try:
        with ExitStack() as stack:
            temporary = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(patch.dict(os.environ, {'FFARCHITECT_WORKSPACE_FILE': str(Path(temporary) / 'workspace.json')}))
            stack.enter_context(patch.object(tk.Tk, "report_callback_exception", callback_error))
            stack.enter_context(patch.object(messagebox, "_show", unexpected))
            for name in ("askdirectory", "askopenfilename", "askopenfilenames",
                         "asksaveasfilename", "askopenfile", "asksaveasfile"):
                stack.enter_context(patch.object(filedialog, name, unexpected))
            suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
            outcome = runner.run(suite)
        return 0 if outcome.wasSuccessful() else 1
    finally:
        faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    raise SystemExit(main())
