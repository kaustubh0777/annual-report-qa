"""Vercel entry point: exposes the FastAPI application."""

from app.api import app

__all__ = ["app"]
