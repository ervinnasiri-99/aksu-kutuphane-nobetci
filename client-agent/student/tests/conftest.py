"""Tk for Windows needs one interpreter per application, including in tests."""

import gc
import tkinter as tk

import pytest


@pytest.fixture(scope="session")
def interpreter():
    try:
        owner = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display unavailable")
    owner.withdraw()
    yield owner
    owner.destroy()


@pytest.fixture
def root(interpreter):
    window = tk.Toplevel(interpreter)
    window.withdraw()
    yield window
    for task in interpreter.tk.call("after", "info"):
        window.after_cancel(task)
    interpreter.update_idletasks()
    window.destroy()
    # Finalize Tcl variables on the UI thread before the next socket test starts.
    gc.collect()
