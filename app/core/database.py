"""Local SQLite persistence for settings, custom photo presets, and printer calibration."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from app.core.models import CalibrationProfile


def get_default_db_path() -> Path:
    """Return local user data directory path for SQLite database."""
    appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    db_dir = Path(appdata) / "PhotoPrintPro"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "photoprint_pro.db"


class DatabaseManager:
    """Thread-safe SQLite manager for PhotoPrint Pro (never stores user photos)."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path) if db_path else get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_photo_presets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    width_mm REAL NOT NULL,
                    height_mm REAL NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS printer_calibrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    printer_name TEXT NOT NULL,
                    brand_profile TEXT NOT NULL,
                    paper_type TEXT NOT NULL,
                    color_management TEXT NOT NULL DEFAULT 'Application-Managed',
                    icc_profile_path TEXT NOT NULL DEFAULT '',
                    brightness_comp REAL NOT NULL DEFAULT 0.0,
                    contrast_comp REAL NOT NULL DEFAULT 0.0,
                    saturation_comp REAL NOT NULL DEFAULT 0.0,
                    temp_comp REAL NOT NULL DEFAULT 0.0,
                    tint_comp REAL NOT NULL DEFAULT 0.0,
                    gamma_comp REAL NOT NULL DEFAULT 1.0,
                    scale_x REAL NOT NULL DEFAULT 1.0,
                    scale_y REAL NOT NULL DEFAULT 1.0,
                    offset_x_mm REAL NOT NULL DEFAULT 0.0,
                    offset_y_mm REAL NOT NULL DEFAULT 0.0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(printer_name, paper_type)
                );
                """
            )

    # ---- App Settings ----
    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, str(value)),
            )

    # ---- Custom Photo Presets ----
    def list_custom_presets(self) -> list[tuple[str, float, float]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name, width_mm, height_mm FROM custom_photo_presets ORDER BY name"
            ).fetchall()
            return [(r["name"], float(r["width_mm"]), float(r["height_mm"])) for r in rows]

    def save_custom_preset(self, name: str, width_mm: float, height_mm: float) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_photo_presets (name, width_mm, height_mm)
                VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    width_mm = excluded.width_mm,
                    height_mm = excluded.height_mm
                """,
                (name.strip(), float(width_mm), float(height_mm)),
            )

    def delete_custom_preset(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM custom_photo_presets WHERE name = ?", (name,))

    # ---- Printer Calibration Profiles ----
    def get_calibration(
        self, printer_name: str, paper_type: str
    ) -> Optional[CalibrationProfile]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM printer_calibrations
                WHERE printer_name = ? AND paper_type = ?
                """,
                (printer_name, paper_type),
            ).fetchone()
            if not row:
                return None
            return CalibrationProfile(
                id=int(row["id"]),
                printer_name=row["printer_name"],
                brand_profile=row["brand_profile"],
                paper_type=row["paper_type"],
                color_management=row["color_management"],
                icc_profile_path=row["icc_profile_path"],
                brightness_comp=float(row["brightness_comp"]),
                contrast_comp=float(row["contrast_comp"]),
                saturation_comp=float(row["saturation_comp"]),
                temp_comp=float(row["temp_comp"]),
                tint_comp=float(row["tint_comp"]),
                gamma_comp=float(row["gamma_comp"]),
                scale_x=float(row["scale_x"]),
                scale_y=float(row["scale_y"]),
                offset_x_mm=float(row["offset_x_mm"]),
                offset_y_mm=float(row["offset_y_mm"]),
            )

    def save_calibration(self, profile: CalibrationProfile) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO printer_calibrations (
                    printer_name, brand_profile, paper_type, color_management,
                    icc_profile_path, brightness_comp, contrast_comp, saturation_comp,
                    temp_comp, tint_comp, gamma_comp, scale_x, scale_y,
                    offset_x_mm, offset_y_mm, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(printer_name, paper_type) DO UPDATE SET
                    brand_profile = excluded.brand_profile,
                    color_management = excluded.color_management,
                    icc_profile_path = excluded.icc_profile_path,
                    brightness_comp = excluded.brightness_comp,
                    contrast_comp = excluded.contrast_comp,
                    saturation_comp = excluded.saturation_comp,
                    temp_comp = excluded.temp_comp,
                    tint_comp = excluded.tint_comp,
                    gamma_comp = excluded.gamma_comp,
                    scale_x = excluded.scale_x,
                    scale_y = excluded.scale_y,
                    offset_x_mm = excluded.offset_x_mm,
                    offset_y_mm = excluded.offset_y_mm,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    profile.printer_name,
                    profile.brand_profile,
                    profile.paper_type,
                    profile.color_management,
                    profile.icc_profile_path,
                    profile.brightness_comp,
                    profile.contrast_comp,
                    profile.saturation_comp,
                    profile.temp_comp,
                    profile.tint_comp,
                    profile.gamma_comp,
                    profile.scale_x,
                    profile.scale_y,
                    profile.offset_x_mm,
                    profile.offset_y_mm,
                ),
            )

    def list_calibrations(self) -> list[CalibrationProfile]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM printer_calibrations ORDER BY printer_name, paper_type"
            ).fetchall()
            return [
                CalibrationProfile(
                    id=int(r["id"]),
                    printer_name=r["printer_name"],
                    brand_profile=r["brand_profile"],
                    paper_type=r["paper_type"],
                    color_management=r["color_management"],
                    icc_profile_path=r["icc_profile_path"],
                    brightness_comp=float(r["brightness_comp"]),
                    contrast_comp=float(r["contrast_comp"]),
                    saturation_comp=float(r["saturation_comp"]),
                    temp_comp=float(r["temp_comp"]),
                    tint_comp=float(r["tint_comp"]),
                    gamma_comp=float(r["gamma_comp"]),
                    scale_x=float(r["scale_x"]),
                    scale_y=float(r["scale_y"]),
                    offset_x_mm=float(r["offset_x_mm"]),
                    offset_y_mm=float(r["offset_y_mm"]),
                )
                for r in rows
            ]
