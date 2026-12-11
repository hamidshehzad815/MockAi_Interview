"""What the routes share: settings, storage, the LLM and the running interviews."""

import asyncio
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.user_settings import UserSettingsStore, apply_saved
from app.interview.flow import InterviewEngine
from app.llm import LLMProvider, get_provider
from app.storage import DrillStore, SessionStore, get_session_store


class Services:
    """One per app. Running interviews stay in memory, so their background work (scoring,
    preparing sections) keeps going between requests; others are loaded from disk."""

    def __init__(
        self,
        settings: Settings,
        *,
        llm: LLMProvider | None = None,
        store: SessionStore | None = None,
        background: bool = True,
    ) -> None:
        self.base_settings = settings  # from .env and the environment
        self.user_settings = UserSettingsStore(settings.data_dir)
        self.settings = apply_saved(settings, self.user_settings)  # what the app runs with
        self.store = store or get_session_store(settings)
        self.drills = DrillStore(settings.data_dir)
        self._fixed_llm = llm is not None  # tests pass a fake LLM that must stay
        self.background = background
        self._llm = llm
        self._engines: dict[str, InterviewEngine] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def reload(self) -> None:
        """Use the settings just saved: new interviews get the new model right away
        (running interviews keep the model they started with)."""
        self.settings = apply_saved(self.base_settings, self.user_settings)
        if not self._fixed_llm:
            self._llm = None

    def llm(self) -> LLMProvider:
        """The LLM from settings. Raises `LLMNotConfigured` if no key is set."""
        if self._llm is None:
            self._llm = get_provider(self.settings)
        return self._llm

    def lock(self, key: str) -> asyncio.Lock:
        """One request at a time per interview or drill (no double answers)."""
        return self._locks.setdefault(key, asyncio.Lock())

    def keep(self, engine: InterviewEngine) -> None:
        self._engines[engine.session.id] = engine

    async def engine(self, session_id: str) -> InterviewEngine:
        engine = self._engines.get(session_id)
        if engine is None:
            engine = await InterviewEngine.resume(
                session_id, self.llm(), self.store, background=self.background
            )
            self._engines[session_id] = engine
        return engine

    def running(self, session_id: str) -> InterviewEngine | None:
        return self._engines.get(session_id)

    def forget(self, session_id: str) -> None:
        engine = self._engines.pop(session_id, None)
        if engine is not None:
            engine.close()
        self._locks.pop(session_id, None)

    def close(self) -> None:
        for session_id in list(self._engines):
            self.forget(session_id)


def get_services(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> Services:
    services = getattr(request.app.state, "services", None)
    if services is None:
        services = Services(settings)
        request.app.state.services = services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]
