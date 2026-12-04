"""Native application entry point used by source checkouts and packaged executables."""

import os
from pathlib import Path
import sys


def main():
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication
    from desktop.ui import STYLE, Window
    from desktop.workspace import Workspace

    app = QApplication(sys.argv)
    app.setApplicationName("SAKI Studio")
    app.setOrganizationName("SAKI")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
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
                window.add_template()
                assert len(window.ws.draft["nodes"]) >= 8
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
