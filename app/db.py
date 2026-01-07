from __future__ import annotations

from typing import Optional

from pymongo import MongoClient

from app.settings import get_settings


def build_mongo_client() -> MongoClient:
    settings = get_settings()
    client_kwargs = {
        "serverSelectionTimeoutMS": 20000,
        "connectTimeoutMS": 20000,
        "socketTimeoutMS": 20000,
    }

    if settings.mongo_uri:
        return MongoClient(settings.mongo_uri, **client_kwargs)

    host = settings.db_host
    port = settings.db_port
    username = settings.db_user_name
    password = settings.db_password

    if username and password:
        return MongoClient(
            host=host,
            port=port,
            username=username,
            password=password,
            authSource=settings.db_name or "admin",
            **client_kwargs,
        )

    return MongoClient(host=host, port=port, **client_kwargs)
