"""Line input for the text chat: history, slash-command completion, a live status bar, and output from background
threads that prints ABOVE the prompt instead of tearing through it. Falls back to plain input() when needed."""
import sys

from ultron import config
from ultron import console


class Prompter:
    def __init__(self, status=None, label=None, words=()):
        self.status, self.label, self.words = status, label, list(words)
        self.session = self.patch = None
        try:
            if not (sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
                raise ImportError("not a terminal")
            from prompt_toolkit import PromptSession
            from prompt_toolkit.completion import Completer, Completion
            from prompt_toolkit.history import FileHistory
            from prompt_toolkit.patch_stdout import patch_stdout
            from prompt_toolkit.styles import Style

            words = self.words

            class Slash(Completer):
                def get_completions(self, document, complete_event):
                    text = document.text_before_cursor
                    if text.startswith("/") and " " not in text:
                        for w in words:
                            if w.startswith(text.lower()):
                                yield Completion(w, start_position=-len(text))

            self.patch = patch_stdout
            self.session = PromptSession(
                history=FileHistory(str(config.DATA_DIR / "chat_history.txt")),
                completer=Slash(), complete_while_typing=True, enable_history_search=True,
                style=Style.from_dict({"bottom-toolbar": "noreverse bg:#17171c #8b8b99",
                                       "completion-menu.completion": "bg:#23232b #c8c8d0",
                                       "completion-menu.completion.current": "bg:#8b1a1a #ffffff"}))
        except Exception:
            self.session = None

    def __enter__(self):
        self._ctx = self.patch(raw=True) if self.session else None
        if self._ctx:
            self._ctx.__enter__()
        return self

    def __exit__(self, *exc):
        if self._ctx:
            self._ctx.__exit__(*exc)
        return False

    def _message(self):
        from prompt_toolkit.formatted_text import ANSI
        return ANSI(f"{console.paint(console.stamp(), 'dim')}  {console.paint(self.label().ljust(6), 'silver', 'bold')} "
                    f"{console.paint(chr(0x203a), 'bright', 'bold')} ")

    def read(self):
        if not self.session:
            return console.prompt(self.label())
        from prompt_toolkit.formatted_text import ANSI
        toolbar = (lambda: ANSI(self.status())) if self.status else None
        return self.session.prompt(self._message, bottom_toolbar=toolbar, refresh_interval=0.15).strip()
