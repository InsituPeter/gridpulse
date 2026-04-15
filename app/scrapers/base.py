import httpx
import boto3
from tenacity import retry, stop_after_attempt, wait_exponential
from app.config import get_settings

settings = get_settings()


class BaseScraper:
    def __init__(self):
        self.client = httpx.AsyncClient(
            headers={"User-Agent": settings.scraper_user_agent},
            timeout=30.0,
            follow_redirects=True,
        )
        self.s3 = boto3.client(
            "s3",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def fetch(self, url: str) -> bytes:
        response = await self.client.get(url)
        response.raise_for_status()
        return response.content

    def upload_to_s3(self, content: bytes, s3_key: str) -> str:
        """Upload raw report bytes to S3. Returns the S3 key."""
        self.s3.put_object(
            Bucket=settings.s3_raw_reports_bucket,
            Key=s3_key,
            Body=content,
            ContentType="application/pdf",
        )
        return s3_key

    async def close(self):
        await self.client.aclose()
