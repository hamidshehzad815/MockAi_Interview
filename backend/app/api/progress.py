"""Progress: scores over time, per topic and level, and what practice improved."""

from fastapi import APIRouter

from app.api.services import ServicesDep
from app.progress import Progress, build_progress

router = APIRouter(prefix="/progress")


@router.get("")
def get_progress(services: ServicesDep) -> Progress:
    return build_progress(services.store.load_all(), services.drills.load_all())
