"""
NESO Daily Generation Report Scraper
-------------------------------------
NESO (TCN System Operator) publishes daily operational reports at niggrid.org.
Each report contains a generation table with columns:
  Plant | Installed Capacity (MW) | Available Capacity (MW) | ...

Because the site structure may change, the parse logic is intentionally
isolated in _parse_pdf() so it can be updated without touching the DB layer.

Usage:
    scraper = NesoScraper(db_session)
    await scraper.run(date(2026, 1, 15))
"""

import datetime
import io
import re
import structlog
import pdfplumber

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.availability import PlantAvailability
from app.models.plant import Plant
from app.scrapers.base import BaseScraper

log = structlog.get_logger(__name__)
settings = get_settings()

# --- Column name patterns (case-insensitive) seen in NESO PDFs ---
_COL_PLANT = re.compile(r"plant|station|generator", re.I)
_COL_INSTALLED = re.compile(r"install|rated|nameplate", re.I)
_COL_AVAILABLE = re.compile(r"availab", re.I)


class NesoScraper(BaseScraper):
    def __init__(self, db: AsyncSession):
        super().__init__()
        self.db = db

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def run(self, report_date: datetime.date) -> int:
        """
        Scrape and ingest the NESO daily report for `report_date`.
        Returns the number of new rows inserted.
        """
        pdf_bytes = await self._download_report(report_date)
        if pdf_bytes is None:
            log.warning("neso.report_unavailable", date=str(report_date))
            return 0

        s3_key = f"neso/daily/{report_date.isoformat()}.pdf"
        self.upload_to_s3(pdf_bytes, s3_key)

        rows = self._parse_pdf(pdf_bytes)
        if not rows:
            log.warning("neso.no_rows_parsed", date=str(report_date), s3_key=s3_key)
            return 0

        inserted = await self._upsert_rows(rows, report_date, s3_key)
        log.info("neso.ingested", date=str(report_date), rows=inserted)
        return inserted

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    async def _download_report(self, date: datetime.date) -> bytes | None:
        """
        Construct the report URL and fetch it.

        NOTE: The exact URL pattern for NESO daily reports must be verified
        by inspecting niggrid.org directly — it changes periodically.
        Update _report_url() when the pattern changes.
        """
        url = self._report_url(date)
        try:
            return await self.fetch(url)
        except Exception as exc:
            log.error("neso.fetch_failed", url=url, error=str(exc))
            return None

    def _report_url(self, date: datetime.date) -> str:
        """
        Build the NESO report URL for a given date.
        Placeholder — update with the real pattern once confirmed.
        Example observed pattern: /reports/daily/{YYYY-MM-DD}/generation.pdf
        """
        return f"{settings.neso_base_url}/reports/daily/{date.isoformat()}/generation.pdf"

    # ------------------------------------------------------------------
    # Parse
    # ------------------------------------------------------------------

    def _parse_pdf(self, pdf_bytes: bytes) -> list[dict]:
        """
        Extract plant availability rows from a NESO daily report PDF.
        Returns a list of dicts with keys:
            neso_code, name, installed_mw, available_mw
        """
        rows = []
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    if not table or len(table) < 2:
                        continue
                    header = table[0]
                    idx = self._detect_columns(header)
                    if idx is None:
                        continue
                    for data_row in table[1:]:
                        parsed = self._parse_row(data_row, idx)
                        if parsed:
                            rows.append(parsed)
        return rows

    def _detect_columns(self, header: list[str | None]) -> dict | None:
        """Map logical column names to positional indices."""
        idx = {}
        for i, cell in enumerate(header):
            if cell is None:
                continue
            if _COL_PLANT.search(cell):
                idx.setdefault("plant", i)
            elif _COL_INSTALLED.search(cell):
                idx["installed"] = i
            elif _COL_AVAILABLE.search(cell):
                idx["available"] = i
        if {"plant", "installed", "available"} <= idx.keys():
            return idx
        return None

    def _parse_row(self, row: list, idx: dict) -> dict | None:
        try:
            name_raw = str(row[idx["plant"]] or "").strip()
            installed = float(str(row[idx["installed"]] or "0").replace(",", ""))
            available = float(str(row[idx["available"]] or "0").replace(",", ""))
            if not name_raw or installed == 0:
                return None
            # derive a stable code: uppercase, spaces → underscores, max 20 chars
            neso_code = re.sub(r"\s+", "_", name_raw.upper())[:20]
            return {
                "neso_code": neso_code,
                "name": name_raw,
                "installed_mw": installed,
                "available_mw": available,
            }
        except (ValueError, IndexError, TypeError):
            return None

    # ------------------------------------------------------------------
    # Persist
    # ------------------------------------------------------------------

    async def _upsert_rows(
        self, rows: list[dict], report_date: datetime.date, s3_key: str
    ) -> int:
        inserted = 0
        for row in rows:
            plant = await self._get_or_create_plant(row)
            existing = await self.db.execute(
                select(PlantAvailability).where(
                    PlantAvailability.plant_id == plant.id,
                    PlantAvailability.report_date == report_date,
                )
            )
            if existing.scalar_one_or_none():
                continue  # already ingested

            paf = (row["available_mw"] / row["installed_mw"] * 100) if row["installed_mw"] else 0
            record = PlantAvailability(
                plant_id=plant.id,
                report_date=report_date,
                installed_capacity_mw=row["installed_mw"],
                available_capacity_mw=row["available_mw"],
                paf_percent=round(paf, 2),
                source_report=s3_key,
            )
            self.db.add(record)
            inserted += 1

        await self.db.commit()
        return inserted

    async def _get_or_create_plant(self, row: dict) -> Plant:
        result = await self.db.execute(
            select(Plant).where(Plant.neso_code == row["neso_code"])
        )
        plant = result.scalar_one_or_none()
        if plant is None:
            plant = Plant(
                neso_code=row["neso_code"],
                name=row["name"],
                genco="Unknown",           # enriched later from NERC master list
                state="Unknown",
                fuel_type="other",
                installed_capacity_mw=row["installed_mw"],
            )
            self.db.add(plant)
            await self.db.flush()          # get plant.id without committing
        return plant
