"""Report queue status without depending on the worker process."""

import json

from week7.db import connect
from week7.settings import settings


def queue_status(db):
    oldest = db.execute(
        """SELECT job_id, EXTRACT(EPOCH FROM (clock_timestamp()-created)) AS seconds
           FROM report_jobs WHERE status='queued' ORDER BY created,job_id LIMIT 1"""
    ).fetchone()
    return {"oldest_job": str(oldest["job_id"]), "wait_seconds": float(oldest["seconds"])} if oldest else {
        "oldest_job": None, "wait_seconds": 0.0,
    }


def main():
    with connect(settings()) as db:
        print(json.dumps(queue_status(db)))


if __name__ == "__main__":
    main()
