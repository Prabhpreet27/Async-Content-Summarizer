import redis
import requests
import logging
import os
from rq import Queue
from transformers import pipeline
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app import models
from bs4 import BeautifulSoup
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

redis_conn = redis.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=int(os.getenv("REDIS_DB", 0))
)
queue = Queue(os.getenv("QUEUE_NAME", "summary_queue"), connection=redis_conn)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
MODEL_NAME = os.getenv("MODEL_NAME", "facebook/bart-large-cnn")
use_cpu = os.getenv("USE_CPU_ONLY", "true").lower() == "true"
device = -1 if use_cpu else 0

#had to change bec of mac fork safety issue
summarizer = None

def process_job(job_id: str):
    global summarizer
     # Load model only inside worker process(bec of mac fork issue)
     # also have to force to CPU(device=-1)
    if summarizer is None:
        summarizer = pipeline("summarization", model=MODEL_NAME, device=device)
    
    db: Session = SessionLocal()

    job = db.query(models.Job).filter(models.Job.id == job_id).first()
    if not job:
        return
    logging.info(f"Started processing job: {job_id}")

    try:
        job.status = "processing"
        job.started_at = datetime.utcnow()
        db.commit()

        #invalid case where no text & url is given
        if not job.text and not job.url:
            job.status = "failed"
            job.summary = "No input text or URL provided"
            db.commit()
            return
        
        #fetching text to summarize
        if job.text:
            text_to_summarize = job.text
        elif job.url:
            text_to_summarize = fetch_text_from_url(job.url)
            if not text_to_summarize:
                logging.error(f"URL extraction failed for job: {job_id}")
                job.status = "failed"
                job.summary = "Failed to extract content from URL"
                db.commit()
                return
        
        # keeping first ~4000 characters as max limit for larger webpages
        text_to_summarize = text_to_summarize[:4000]
        logging.info(f"Summarizing content for job: {job_id}")
        result = summarizer(text_to_summarize, max_length=200, min_length=60, do_sample=False)
        summary = result[0]["summary_text"]
        logging.info(f"Job completed successfully: {job_id}")

        #incase of irrelavent content kind of cases where summary fails 
        if len(summary) < 20:
            job.status = "failed"
            job.summary = "Generated summary too short / invalid"
            db.commit()
            return
        job.summary = summary
        job.completed_at = datetime.utcnow()
        job.status = "completed"
        db.commit()

    except Exception as e:
        logging.exception(f"Job failed: {job_id}")
        job.status = "failed"
        job.summary = f"Internal processing error: {str(e)}"
        job.completed_at = datetime.utcnow()
        db.commit()

    finally:
        db.close()


def fetch_text_from_url(url: str) -> str:
    try:
        response = requests.get(url, timeout=10)
        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, "html.parser")

        # Remove script and style junk
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()

        text = soup.get_text(separator=" ", strip=True)
        #cleaing whitespaces
        text = " ".join(text.split())

        # check for useless pages
        if not text or len(text) < 50:
            return None
        
        return text

    except Exception as e:
        print("URL fetch failed:", e)
        return None