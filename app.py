"""
Usage Metrics Service — starter scaffold (OPTIONAL).

You may modify or completely discard this file. Any language is fine.
Task: see README.md. Data: data/events.csv

Run:
    pip install fastapi uvicorn
    uvicorn app:app --reload
"""
from fastapi import FastAPI

app = FastAPI(title="Usage Metrics Service")

DATA_PATH = "data/events.csv"


@app.get("/health")
def health():
    return {"ok": True}


# TODO: ingestion + validation
# TODO: GET /metrics/summary?month=YYYY-MM
# TODO: GET /customers/{id}/timeline
