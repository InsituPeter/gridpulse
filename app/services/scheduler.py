"""
APScheduler job definitions.
The NESO daily scrape runs every day at 06:00 WAT (UTC+1 → 05:00 UTC).
NERC quarterly reports are checked weekly on Mondays.
"""

import datetime
import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.database import AsyncSessionLocal
from app.scrapers.neso import NesoScraper

log = structlog.get_logger(__name__)
scheduler = AsyncIOScheduler(timezone="UTC")


async def _scrape_neso_yesterday():
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    async with AsyncSessionLocal() as db:
        scraper = NesoScraper(db)
        try:
            count = await scraper.run(yesterday)
            log.info("scheduler.neso_done", date=str(yesterday), rows=count)
        finally:
            await scraper.close()


def start_scheduler():
    scheduler.add_job(
        _scrape_neso_yesterday,
        trigger=CronTrigger(hour=5, minute=0),   # 05:00 UTC = 06:00 WAT
        id="neso_daily",
        replace_existing=True,
    )
    scheduler.start()
    log.info("scheduler.started")


def stop_scheduler():
    scheduler.shutdown(wait=False)
