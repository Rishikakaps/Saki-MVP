"""Native application entry point used by source checkouts and packaged executables."""

import os
from pathlib import Path
import sys


def main():
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication
    from desktop.ui import Window
    from desktop.theme import apply_theme
    from desktop.workspace import Workspace

    app = QApplication(sys.argv)
    app.setApplicationName("SAKI Studio")
    app.setOrganizationName("SAKI")
    apply_theme(app)
    folder = Path(
        os.environ.get("SAKI_DATA_DIR")
        or QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    )
    folder.mkdir(parents=True, exist_ok=True)
    window = Window(Workspace(folder / "workspace.sqlite3"))
    window.show()
    if "--smoke-test" in sys.argv:
        # The release job starts the packaged executable and exercises real Qt controls headlessly.
        from PySide6.QtCore import QTimer
        from desktop.bench import solve

        def verify():
            try:
                from PySide6.QtWidgets import QPushButton

                # Click the same controls a tester uses, including opening a card's inspector.
                next(
                    b
                    for b in window.findChildren(QPushButton)
                    if b.text() == "Use format template"
                ).click()
                assert len(window.ws.draft["nodes"]) >= 8
                first = window.ws.draft["nodes"][0]
                window.inspect_node(first["id"])
                window.entries["Reference antigen"].setText("Reference A")
                next(
                    b
                    for b in window.inspect.findChildren(QPushButton)
                    if b.text() == "Save fields"
                ).click()
                assert (
                    window.ws.draft["nodes"][0]["fields"]["Reference antigen"]
                    == "Reference A"
                )
                if os.environ.get("SAKI_PREVIEW_PNG"):
                    app.processEvents()
                    assert window.grab().save(os.environ["SAKI_PREVIEW_PNG"])
                window.ws.fork("pilot")
                window.refresh()
                assert (
                    window.branches.currentText() == "pilot"
                    and window.plate.rowCount() == 8
                )
                assert solve({"c1": "10", "v1": "2", "v2": "20"})[0] == "OK"
            except Exception as exc:
                print(str(exc), file=sys.stderr)
                app.exit(1)
            else:
                app.exit(0)

        QTimer.singleShot(0, verify)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
