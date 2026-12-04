"""Native account dialog and optimistic sync. All widget and SQLite operations run on the UI thread."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)
from .network import API


class Jobs:
    """Poll futures on Qt's event loop so an unavailable index cannot freeze dragging or typing."""

    def __init__(self, parent):
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.pending = []
        self.timer = QTimer(parent)
        self.timer.timeout.connect(self.poll)
        self.timer.start(120)

    def submit(self, func, success, failure):
        self.pending.append((self.pool.submit(func), success, failure))

    def poll(self):
        for entry in self.pending.copy():
            future, ok, failed = entry
            if not future.done():
                continue
            self.pending.remove(entry)
            try:
                result = future.result()
            except Exception as exc:
                failed(str(exc))
            else:
                ok(result)

    def close(self):
        self.timer.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)


class Sharing:
    def __init__(self, window):
        self.win = window
        self.api = None
        self.space = ""
        self.busy = False
        self.blocked = False
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.sync)
        self.timer.start(6000)

    def key(self, sid):
        return self.api.base + "|" + self.api.email + "|" + sid

    def attach(self, remote):
        # A previously edited offline copy has priority. A later 409 offers explicit reconciliation.
        self.space = remote["id"]
        s = self.win.ws
        s.actor = self.api.email
        s.open(self.key(self.space), remote)
        if not s.record["dirty"]:
            s.apply_remote(remote)
        self.blocked = False
        self.win.selected = ""
        self.win.refresh()
        self.win.message("Shared workspace · " + self.api.email)

    def sync(self):
        if not self.space or self.busy or self.blocked:
            return
        s = self.win.ws
        api = self.api
        sid = self.space
        rev = s.record["revision"]
        state = deepcopy(s.state)
        dirty = s.record["dirty"]
        self.busy = True

        def task():
            if dirty:
                response = api.request(
                    "spaces/" + sid,
                    "PUT",
                    {
                        "state": state,
                        "revision": rev,
                        "reason": (
                            state.get("audit", [{}])[-1].get("reason", "Sync")
                            if state.get("audit")
                            else "Sync"
                        ),
                    },
                )
                return response
            return api.request("spaces/" + sid)

        def same():
            return self.api is api and self.space == sid

        def done(response):
            self.busy = False
            if not same():
                return
            if dirty:
                s.record["revision"] = response["revision"]
                s.record["dirty"] = s.state != state
                s.write()
            elif response["revision"] > rev and not s.record["dirty"]:
                # Defer a pull while someone is typing or using an inspector dialog.
                # The following timer tick will fetch it again after the editor is free.
                from PySide6.QtWidgets import QApplication, QLineEdit

                if QApplication.activeModalWidget() or isinstance(
                    QApplication.focusWidget(), QLineEdit
                ):
                    return
                s.apply_remote(response)
                self.win.refresh()
            self.win.message("Shared · revision " + str(s.record["revision"]))

        def failed(msg):
            self.busy = False
            if not same():
                return
            if (
                "newer revision" in msg.lower()
                or "owner review" in msg.lower()
                or "immutable" in msg.lower()
            ):
                self.blocked = True
                msg += " Open Team → Recover draft as branch."
            self.win.message(msg)

        self.win.jobs.submit(task, done, failed)

    def dialog(self):
        w = self.win
        s = w.ws
        dlg = QDialog(w)
        dlg.setWindowTitle("Team workspace")
        layout = QVBoxLayout(dlg)
        status = QLabel("Use a shared SAKI service for cross-device collaboration.")
        status.setWordWrap(True)
        layout.addWidget(status)
        form = QFormLayout()
        layout.addLayout(form)
        origin = QLineEdit(self.api.base if self.api else "http://127.0.0.1:8000")
        email = QLineEdit(self.api.email if self.api else "")
        code = QLineEdit()
        form.addRow("Service URL", origin)
        form.addRow("Email", email)
        form.addRow("Sign-in code", code)
        spaces = QListWidget()
        layout.addWidget(spaces)

        def action(text, fn):
            button = QPushButton(text)
            button.clicked.connect(fn)
            layout.addWidget(button)

        def call(task, ok):
            status.setText("Connecting…")

            def finish(result):
                if dlg.isVisible():
                    ok(result)

            def error(msg):
                if dlg.isVisible():
                    status.setText(msg)

            w.jobs.submit(task, finish, error)

        def client():
            try:
                return API(origin.text().strip())
            except ValueError as exc:
                status.setText(str(exc))
                return None

        def request_code():
            api = client()
            address = email.text().strip()
            if api:
                call(
                    lambda: api.request("login", "POST", {"email": address}),
                    lambda _: status.setText("Check your email for the code."),
                )

        def fill(data):
            spaces.clear()
            for x in data["spaces"]:
                spaces.addItem(x["id"])
            status.setText("Signed in as " + data["email"])

        def sign_in():
            if self.space and s.record["dirty"]:
                status.setText(
                    "Sync or recover the current draft before changing accounts."
                )
                return
            api = client()
            address = email.text().strip()
            otp = code.text().strip()
            if not api:
                return

            def ok(data):
                api.token = data["token"]
                api.email = data["email"]
                self.api = api
                self.space = ""
                s.open("device")
                s.actor = api.email
                w.refresh()
                call(lambda: api.request("spaces"), fill)

            call(
                lambda: api.request("verify", "POST", {"email": address, "code": otp}),
                ok,
            )

        def shared():
            if not self.api:
                status.setText("Sign in first.")
                return False
            return True

        def enter(remote):
            self.attach(remote)
            dlg.accept()

        def create():
            if shared():
                snapshot = deepcopy(s.state)
                api = self.api
                call(lambda: api.request("spaces", "POST", {"state": snapshot}), enter)

        def join():
            if shared() and spaces.currentItem():
                ident = spaces.currentItem().text()
                api = self.api
                call(lambda: api.request("spaces/" + ident), enter)

        def grant():
            if not shared() or not self.space:
                return
            email_to, ok = QInputDialog.getText(
                dlg, "Grant workspace access", "Collaborator email"
            )
            if ok and email_to.strip():
                api = self.api
                sid = self.space
                call(
                    lambda: api.request(
                        "spaces/" + sid + "/members",
                        "POST",
                        {"email": email_to.strip()},
                    ),
                    lambda _: status.setText(
                        "Access granted. They can open this workspace after sign-in."
                    ),
                )

        def recover():
            if not self.space or not self.blocked:
                status.setText("There is no blocked shared draft.")
                return
            name, ok = QInputDialog.getText(
                dlg, "Recover draft", "Name for the recovered branch"
            )
            if not ok:
                return
            import re

            if not re.fullmatch(r"[\w -]{1,45}", name) or name in {
                "__proto__",
                "constructor",
                "prototype",
            }:
                status.setText("Use a valid new branch name.")
                return
            previous = deepcopy(s.record)
            backup = deepcopy(s.draft)
            api = self.api
            sid = self.space

            def restore(remote):
                if name in remote["state"]["branches"]:
                    status.setText("That branch already exists.")
                    return
                # Preserve the entire local timeline for recovery before moving its method to a new branch.
                from .domain import uid

                archive = "recovery/" + uid()
                with s.db:
                    s.db.execute(
                        "INSERT INTO drafts VALUES (?,1,?)",
                        (archive, __import__("json").dumps(previous)),
                    )
                s.apply_remote(remote)
                s.fork(name)
                with s.edit("Recovered unsynced plan from " + previous["branch"]):
                    s.state["branches"][name]["draft"] = backup
                self.blocked = False
                w.refresh()
                self.sync()
                dlg.accept()

            call(lambda: api.request("spaces/" + sid), restore)

        action("Send code", request_code)
        action("Sign in", sign_in)
        action("Create shared copy", create)
        action("Open selected workspace", join)
        action("Grant access by email", grant)
        action("Recover draft as branch", recover)

        def local():
            if self.busy:
                status.setText("Wait for the current sync to finish.")
                return
            self.space = ""
            self.api = None
            self.blocked = False
            s.open("device")
            s.actor = "Device tester"
            w.refresh()
            dlg.accept()

        action("Sign out and open personal board", local)
        if self.api:
            call(lambda: self.api.request("spaces"), fill)
        dlg.exec()
