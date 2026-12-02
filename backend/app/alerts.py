"""Vòng đời cảnh báo: open -> acknowledged -> closed. Mỗi (loại, zone, node, đại lượng) chỉ mở một."""
from .db import Database

_KEY = "type = ? AND IFNULL(zone_id,'') = ? AND IFNULL(node_id,'') = ? AND IFNULL(metric,'') = ?"


class AlertStore:
    def __init__(self, db: Database, emit, clock):
        self.db, self.emit, self.clock = db, emit, clock

    def find(self, type_, zone=None, node=None, metric=None) -> dict | None:
        return self.db.one(f"SELECT * FROM alerts WHERE status != 'closed' AND {_KEY}",
                           (type_, zone or "", node or "", metric or ""))

    def open(self, type_, message, severity="warning", zone=None, node=None, metric=None, value=None) -> int:
        current = self.find(type_, zone, node, metric)
        if current:
            if current["severity"] != severity or current["message"] != message:
                self.db.execute("UPDATE alerts SET severity=?, message=?, value=? WHERE id=?",
                                (severity, message, value, current["id"]))
                self._emit("alert.updated", current["id"])
            return current["id"]
        cursor = self.db.insert("alerts", dict(zone_id=zone, node_id=node, type=type_, metric=metric,
                                               severity=severity, message=message, value=value,
                                               status="open", opened_at=self.clock()))
        self._emit("alert.opened", cursor.lastrowid)
        return cursor.lastrowid

    def close(self, type_, zone=None, node=None, metric=None):
        current = self.find(type_, zone, node, metric)
        if current:
            self.close_id(current["id"])

    def close_id(self, alert_id: int):
        self.db.execute("UPDATE alerts SET status='closed', closed_at=? WHERE id=? AND status!='closed'",
                        (self.clock(), alert_id))
        self._emit("alert.updated", alert_id)

    def ack(self, alert_id: int, user: str) -> bool:
        done = self.db.execute("UPDATE alerts SET status='acknowledged', ack_at=?, ack_by=? "
                               "WHERE id=? AND status='open'", (self.clock(), user, alert_id)).rowcount > 0
        if done:
            self._emit("alert.updated", alert_id)
        return done

    def _emit(self, kind, alert_id):
        self.emit(kind, self.db.one("SELECT * FROM alerts WHERE id=?", (alert_id,)))
