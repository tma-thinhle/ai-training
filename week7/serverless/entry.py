"""Lambda HTTP handlers for the app and the internal read-only Jira mock."""

import logging
from functools import lru_cache

from mangum import Mangum

from .api import local_app


@lru_cache(maxsize=1)
def app_adapter():
    return Mangum(local_app(), lifespan="off")


@lru_cache(maxsize=1)
def jira_adapter():
    from week7.mock_jira import app
    return Mangum(app, lifespan="off")


def api(event, context):
    logging.getLogger().setLevel(logging.INFO)
    return app_adapter()(event, context)


def jira(event, context):
    return jira_adapter()(event, context)
