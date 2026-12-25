"""Vergleich in einem Fenster: Nachrichten zwischen den beiden Seitenansichten (A/B).

Ersetzt die Kopplung zweier Programmfenster (bis 2.0.23, QLocalServer): beide Ansichten
leben im selben Prozess; Nachrichten (Ansicht, Mauszeiger, Messpunkt, Synchron an/aus)
werden über die Ereignisschleife an die andere Ansicht zugestellt.
"""
from PySide6.QtCore import QObject, Signal, QTimer


class PaneBus(QObject):
    message = Signal(dict)          # Nachricht der anderen Ansicht

    def __init__(self, parent=None):
        super().__init__(parent)
        self.me = f"{id(self)}"
        self.peer = None             # PaneBus der anderen Ansicht (nur im Vergleich)

    def start(self):
        pass

    def stop(self):
        self.peer = None

    def send(self, msg):
        peer = self.peer
        if peer is None:
            return
        m = dict(msg, src=self.me)
        QTimer.singleShot(0, lambda: peer.message.emit(m) if peer is not None else None)
