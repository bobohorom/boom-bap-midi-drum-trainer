"""Point d'entrée de l'application native BOOM BAP ORBIT (PySide6)."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from boombap_orbit.main_window import BoomBapWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BOOM BAP ORBIT")
    window = BoomBapWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
