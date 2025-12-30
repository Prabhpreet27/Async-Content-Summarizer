import uuid
import hashlib
import redis
from . import models
from .models import Job
from .database import engine
from .database import SessionLocal
from fastapi import FastAPI
from fastapi import Request
from fastapi import Depends
from sqlalchemy.orm import Session
from .workers.worker import queue, process_job
from pydantic import BaseModel
from rq import Retry
from typing import Optional
import os
from dotenv import load_dotenv

load_dotenv()
redis_conn = redis.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=int(os.getenv("REDIS_DB", 0))
)

class SubmitRequest(BaseModel):
    url: Optional[str] = None
    text: Optional[str] = None

def make_cache_key(text: str = None, url: str = None):
    raw = text if text else url
    return hashlib.sha256(raw.encode()).hexdigest()

models.Base.metadata.create_all(bind=engine)
app = FastAPI()

@app.get("/")
def home():
    return {"message": "Async Summarizer API Running "}

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.post("/submit")
def submit(body: SubmitRequest, db: Session = Depends(get_db)):

    if not body.url and not body.text:
        return {"error": "Provide either url or text"}

    # Build cache key
    cache_key = make_cache_key(text=body.text, url=body.url)
    # Check Redis cache
    cached_job_id = redis_conn.get(cache_key)
    if cached_job_id:
        cached_job_id = cached_job_id.decode()
        job = db.query(Job).filter(Job.id == cached_job_id).first()
        if job:
            return {
                "job_id": job.id,
                "status": job.status,
                "cached": True
            }
    # if no cache → create NEW job
    job_id = str(uuid.uuid4())
    job = Job(
        id=job_id,
        status="queued",
        url=body.url,
        text=body.text
    )

    db.add(job)
    db.commit()
    #queue with 3 retry
    queue.enqueue(process_job,
    job_id,retry=Retry(max=3, interval=[10, 30, 60]) )
    #time bound caching (valid for 1 hr)
    redis_conn.set(cache_key, job_id, ex=3600)


    return {
        "job_id": job_id,
        "status": "queued",
        "cached": False
    }


@app.get("/status/{job_id}")
def get_status(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()

    if not job:
        return {"error": "Job not found"}

    return {
        "job_id": job.id,
        "status": job.status,
        "created_at": job.created_at
    }




@app.get("/result/{job_id}")
def get_result(job_id: str, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()

    if not job:
        return {"error": "Job not found"}

    if job.status != "completed":
        return {
            "job_id": job.id,
            "status": job.status,
            "message": "Job not completed yet"
        }

    processing_time_ms = None
    if job.started_at and job.completed_at:
        processing_time_ms = int(
            (job.completed_at - job.started_at).total_seconds() * 1000
        )

    return {
        "job_id": job.id,
        "summary": job.summary,
        "original_url": job.url,
        "cached": False,   # we can improve later
        "processing_time_ms": processing_time_ms
    }

