import os
import random
import sqlite3
import sys
from datetime import datetime, timedelta

from PySide6.QtCore import QFile, QIODevice
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "monitoring.db")
UI_PATH = os.path.join(BASE_DIR, "untitled.ui")

DEFAULT_UPPER = 8
DEFAULT_LOWER = 2
ALARM_AFTER_STEPS = 3
COOL_MIN, COOL_MAX = -0.8, 0.3


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS temperature_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT    NOT NULL,
            temperature REAL    NOT NULL,
            cooling_on  INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS cooling_sessions (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time   TEXT NOT NULL,
            end_time     TEXT,
            duration_sec INTEGER,
            mode         TEXT NOT NULL CHECK (mode IN ('auto', 'manual'))
        );

        CREATE TABLE IF NOT EXISTS alarms (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT NOT NULL,
            message     TEXT NOT NULL,
            temperature REAL
        );

        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)


def fill_random_data(hours=24, step_minutes=5):
    with get_connection() as conn:
        if conn.execute("SELECT COUNT(*) FROM temperature_log").fetchone()[0]:
            return False

        conn.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                         [("upper", str(DEFAULT_UPPER)), ("lower", str(DEFAULT_LOWER))])

        t = datetime.now() - timedelta(hours=hours)
        temp = random.uniform(DEFAULT_LOWER, DEFAULT_UPPER)
        cooling, start, above = False, None, 0

        for _ in range(hours * 60 // step_minutes):
            temp = round(temp + (random.uniform(COOL_MIN, COOL_MAX) if cooling
                                 else random.uniform(0.1, 0.5)), 1)
            ts = t.isoformat(" ", "seconds")

            if not cooling and temp >= DEFAULT_UPPER:
                cooling, start = True, t
            elif cooling and temp <= DEFAULT_LOWER:
                cooling = False
                conn.execute(
                    "INSERT INTO cooling_sessions (start_time, end_time, duration_sec, mode) "
                    "VALUES (?, ?, ?, 'auto')",
                    (start.isoformat(" ", "seconds"), ts, int((t - start).total_seconds())))

            above = above + 1 if temp > DEFAULT_UPPER else 0
            if above == ALARM_AFTER_STEPS:
                conn.execute(
                    "INSERT INTO alarms (timestamp, message, temperature) VALUES (?, ?, ?)",
                    (ts, f"Длительное превышение температуры: {temp} °C", temp))

            conn.execute(
                "INSERT INTO temperature_log (timestamp, temperature, cooling_on) VALUES (?, ?, ?)",
                (ts, temp, int(cooling)))
            t += timedelta(minutes=step_minutes)
        return True


def get_setting(key, default):
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return int(row["value"]) if row else default


def get_last_alarms(limit=20):
    with get_connection() as conn:
        return conn.execute(
            "SELECT timestamp, message FROM alarms ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()


def get_total_cooling_seconds():
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(duration_sec), 0) FROM cooling_sessions"
        ).fetchone()
    return row[0]


def check_db():
    with get_connection() as conn:
        n_log = conn.execute("SELECT COUNT(*) FROM temperature_log").fetchone()[0]
        n_ses = conn.execute("SELECT COUNT(*) FROM cooling_sessions").fetchone()[0]
        n_alm = conn.execute("SELECT COUNT(*) FROM alarms").fetchone()[0]
        tmin, tmax, tavg = conn.execute(
            "SELECT MIN(temperature), MAX(temperature), AVG(temperature) FROM temperature_log"
        ).fetchone()
    print("Проверка БД")
    print(f"Замеров температуры:  {n_log}")
    print(f"Количество охлаждений:    {n_ses}")
    print(f"Аварий:               {n_alm}")
    if n_log:
        print(f"Температура min/avg/max: {tmin} / {tavg:.1f} / {tmax} °C")
    print(f"Суммарная работа охлаждения: {get_total_cooling_seconds() // 60} мин")
    print(f"Пороги: верхний={get_setting('upper', '?')}, нижний={get_setting('lower', '?')}")


def main():
    init_db()
    if fill_random_data():
        print("БД заполнена случайными данными")
    check_db()

    app = QApplication(sys.argv)

    file = QFile(UI_PATH)
    file.open(QIODevice.ReadOnly)
    design = QUiLoader().load(file)
    file.close()

    design.spin_upper.setRange(-50, 100)
    design.spin_lower.setRange(-50, 100)
    design.spin_upper.setValue(get_setting("upper", DEFAULT_UPPER))
    design.spin_lower.setValue(get_setting("lower", DEFAULT_LOWER))
    design.radio_auto.setChecked(True)

    for row in get_last_alarms():
        design.list_alarms.addItem(f"{row['timestamp']}  {row['message']}")

    minutes = get_total_cooling_seconds() // 60
    design.label_runtime.setText(f"Время работы: {minutes} мин")

    design.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
