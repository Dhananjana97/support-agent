"""Authenticated Foundry clients. Entra ID only — no keys."""
from __future__ import annotations

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from openai import OpenAI

from novamart.config import Settings


def build_project_client(settings: Settings) -> AIProjectClient:
    return AIProjectClient(endpoint=settings.project_endpoint, credential=DefaultAzureCredential())


def build_openai_client(project_client: AIProjectClient, settings: Settings) -> OpenAI:
    return project_client.get_openai_client(timeout=settings.request_timeout_s)
