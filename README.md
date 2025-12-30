Async Content Summarizer

An asynchronous AI-powered summarization system that accepts raw text or webpage URLs, processes them in the background using Redis queues, and returns summaries via job tracking APIs. Built as part of an internship assignment, but designed like a production-ready service.


## Features

*  Submit either **raw text** or **URL**
*  Processing is **async & non-blocking**
*  Redis Queue + Worker System
*  HuggingFace Transformer Model (`facebook/bart-large-cnn`)
*  SQLite + SQLAlchemy persistence
*  Retry mechanism for failed tasks
*  Caching identical requests
*  Processing time tracking (ms)
*  RQ Dashboard for real-time monitoring
*  macOS MPS fork-safety fixes applied
*  `.env.example` & configurable environment

------------------------

## Architecture Overview

1️. Client sends request → `/submit`
2️. Job stored in DB + pushed to Redis queue
3️. Background Worker picks job
4️. If URL → content scraped using BeautifulSoup
5️. AI Model generates summary
6️. DB updated → completed / failed
7️. Client polls `/status` or fetches `/result`

**Tech Stack Used**

- FastAPI
- Redis + RQ
- HuggingFace Transformers
- SQLite + SQLAlchemy
- BeautifulSoup
- Uvicorn
- RQ Dashboard

------------------------

## Installation & Setup

### 1️. Clone & Open Project

git clone <repo-url>
cd assignment_swiggy


### 2. Create & Activate Virtual Environment

python3 -m venv venv
source venv/bin/activate

### 3️. Install Requirements

pip install fastapi uvicorn redis rq transformers beautifulsoup4 requests python-dotenv sqlalchemy

------------------------

##  Environment Setup

Create `.env` from example:

cp .env.example .env

You can modify if needed:

DATABASE_URL=sqlite:///./summarizer.db
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
QUEUE_NAME=summary_queue
MODEL_NAME=facebook/bart-large-cnn
USE_CPU_ONLY=true
ENVIRONMENT=local

## if host is unavaiable please stop the running app using this host port and run the envi before running this app since some apps might be running on 6379 already
run in terminal to check if another app is already using this port 
sudo lsof -i :<6379>

------------------------

## Start Redis

macOS:

brew services start redis

Check running:

redis-cli ping

Expected O/P: 

PONG

------------------------

##  Run the System

### 1. Start FastAPI

uvicorn app.main:app --reload

API Docs:

http://127.0.0.1:8000/docs

------------------------

### 2️. Start Worker

rq worker summary_queue

> Mac fork safety handled in worker logic + CPU device enforcement(or else pytorch will keep crashing python and force stop the thread)


### 3️.(Optional) Start RQ Dashboard(reccomended to see running jobs)

rq-dashboard

Dashboard:
http://127.0.0.1:9181


------------------------

##  API Endpoints

### Submit Job

POST /submit

### Request Body (One of the two required)

#### Submit Text

json
{
  "text": "Your long article text here..."
}


#### Submit URL

json
{
  "url": "https://example.com/article"
}


### Response

json
{
  "job_id": "uuid",
  "status": "queued",
  "cached": false
}


------------------------

###  Check Status

GET /status/{job_id}

Response:

json
{
  "job_id": "uuid",
  "status": "queued/processing/completed/failed",
  "created_at": "timestamp"
}

------------------------

###  Get Result

GET /result/{job_id}


Response (Completed):

json
{
  "job_id": "uuid",
  "summary": "generated summary...",
  "original_url": "www.google.com",
  "cached": false,
  "processing_time_ms": 7365
}


If not finished:

json
{
  "job_id": "uuid",
  "status": "processing",
  "message": "Job not completed yet"
}

------------------------

##  Caching

* If same input submitted again
* System:

  * skips recomputation
  * reuses previous job
  * returns `cached = true`
* Cache lifetime: **1 hour**

---

##  Error Handling

Handled cases:

* Invalid URL
* Empty request
* Failed scrape
* Very short / meaningless summary
* Worker crash retry (3 attempts)

------------------------

##  Demo Flow for Reviewers

1️⃣ Start Redis
2️⃣ Start FastAPI
3️⃣ Start Worker
4️⃣ Submit text / URL
5️⃣ Watch job in RQ Dashboard
6️⃣ Fetch summary
7️⃣ Re-submit same → see caching
8️⃣ Show processing time

------------------------

##  Notes

* Model forced to CPU (mac stability)
* DB schema auto-created
* SQLite used for assignment simplicity
* Performer logs included

------------------------

## Author

Built by **Prabhpreet Singh Sidana**
For internship assignment swiggy ⚡

------------------------

FLOWCHART FOR REFERENCE OF WORKING FLOW

A[Client / User] -->|Submit Text or URL| B[/ FastAPI: /submit /]
B -->|Create Job + Save to DB| C[(SQLite DB)]
B -->|Enqueue Job| D[[Redis Queue]]

subgraph Worker Service
E[Background Worker]
E -->|Fetch Job| D
E -->|Fetch Web Content if URL| F[BeautifulSoup Scraper]
E -->|Summarize Text| G[HuggingFace Model]
E -->|Update Result| C
end

A -->|Check Status| H[/ FastAPI: /status /]
H --> C

A -->|Get Result| I[/ FastAPI: /result /]
I --> C

subgraph Monitoring
J[RQ Dashboard]
J --> D
J --> E
end

Flow Summary
1️. User calls /submit
accepts either:
raw text
webpage URL
validates request
stores a job in DB
pushes job into Redis Queue
2️. Background Worker processes job
runs independently from API
pulls job from Redis
if URL → scrapes webpage content using BeautifulSoup
summarizes text using HuggingFace bart-large-cnn
updates job → completed / failed
stores timestamps for processing duration
3️. User checks /status/{job_id}
sees queued / processing / completed / failed
4️. User fetches /result/{job_id}
receives:
summary
original URL
cached flag
processing time in ms

