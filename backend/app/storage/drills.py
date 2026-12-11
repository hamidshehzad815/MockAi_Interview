"""Drills, in `<data_dir>/drills/` (see json_folder.py for how they're kept)."""

from app.models import Drill
from app.storage.errors import DrillNotFound
from app.storage.json_folder import JsonFolder


class DrillStore(JsonFolder[Drill]):
    model = Drill
    folder = "drills"
    noun = "drill"
    not_found = DrillNotFound

    def for_question(self, question_id: str) -> Drill | None:
        """The drill of a question, if it has one already."""
        return next((d for d in self.load_all() if d.question.id == question_id), None)
