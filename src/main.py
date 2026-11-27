"""Entrypoint and graphical interface for the shell emulator."""

from __future__ import annotations

import argparse
import getpass
import socket
import tkinter as tk
from pathlib import Path
from tkinter.scrolledtext import ScrolledText

from shell_engine import ShellEngine


def parse_options() -> argparse.Namespace:
    """Parse application configuration options."""
    parser = argparse.ArgumentParser(description="UNIX-like shell emulator")
    parser.add_argument("--vfs", type=Path, help="Path to ZIP VFS")
    parser.add_argument("--script", type=Path, help="Startup command script")
    return parser.parse_args()


class ShellWindow:
    """Display a command prompt and execute commands in a virtual filesystem."""

    def __init__(self, options: argparse.Namespace) -> None:
        self.engine = ShellEngine(options.vfs)
        self.window = tk.Tk()
        user = getpass.getuser()
        host = socket.gethostname()
        self.window.title(f"Эмулятор - [{user}@{host}]")
        self.window.geometry("760x520")
        self.output = ScrolledText(self.window, state="disabled", wrap="word")
        self.output.pack(fill="both", expand=True, padx=8, pady=8)
        self.entry = tk.Entry(self.window)
        self.entry.pack(fill="x", padx=8, pady=(0, 8))
        self.entry.bind("<Return>", self.on_enter)
        self.entry.focus_set()
        self.window.protocol("WM_DELETE_WINDOW", self.window.destroy)
        if options.script:
            self.run_script(options.script)

    def print_line(self, text: str) -> None:
        """Append one line to the transcript."""
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def run_script(self, script_path: Path) -> None:
        """Execute a startup script and display its transcript."""
        try:
            lines = script_path.read_text(encoding="utf-8").splitlines()
            for line_number, line in enumerate(lines, start=1):
                command = line.strip()
                if not command or command.startswith("#"):
                    continue
                self.print_line(f"$ {command}")
                result = self.engine.execute(command)
                if result.output:
                    self.print_line(result.output)
                if result.error:
                    message = f"Ошибка в строке {line_number}: {result.error}"
                    self.print_line(message)
                    break
                if result.should_exit:
                    break
        except OSError as error:
            self.print_line(f"Ошибка скрипта: {error}")

    def on_enter(self, _event: tk.Event) -> None:
        """Execute the command in the prompt and display its result."""
        command = self.entry.get()
        self.entry.delete(0, "end")
        if not command.strip():
            return
        self.print_line(f"$ {command}")
        result = self.engine.execute(command)
        if result.output:
            self.print_line(result.output)
        if result.error:
            self.print_line(f"Ошибка: {result.error}")
        if result.should_exit:
            self.window.destroy()
        self.entry.focus_set()

    def run(self) -> None:
        """Start the GUI event loop."""
        self.window.mainloop()


def main() -> None:
    """Print configuration and launch the emulator window."""
    options = parse_options()
    print(f"Параметр --vfs: {options.vfs if options.vfs else 'по умолчанию'}")
    script = options.script if options.script else "не задан"
    print(f"Параметр --script: {script}")
    ShellWindow(options).run()


if __name__ == "__main__":
    main()
