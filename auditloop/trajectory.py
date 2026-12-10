"""Trajectory store: one folder per shot. Every round's prompt, take, feedback sheet and the
Analyser's reasoning are on disk, so a run can resume and the Analyser can read the whole history."""
from __future__ import annotations

from pathlib import Path

from .schemas import Checklist, FeedbackSheet, Round, Status, Trajectory


class TrajectoryStore:
    def __init__(self, shot_dir: Path, trajectory: Trajectory):
        self.dir = shot_dir
        self.trajectory = trajectory

    @classmethod
    def start(cls, shot_dir: Path, checklist: Checklist) -> "TrajectoryStore":
        shot_dir.mkdir(parents=True, exist_ok=True)
        (shot_dir / "checklist.json").write_text(checklist.model_dump_json(indent=2))
        store = cls(shot_dir, Trajectory(shot_id=checklist.shot_id, checklist_path=str(shot_dir / "checklist.json")))
        store.save()
        return store

    @classmethod
    def load(cls, shot_dir: Path) -> "TrajectoryStore":
        return cls(shot_dir, Trajectory.model_validate_json((shot_dir / "trajectory.json").read_text()))

    def save(self) -> None:
        (self.dir / "trajectory.json").write_text(self.trajectory.model_dump_json(indent=2))

    def checklist(self) -> Checklist:
        return Checklist.model_validate_json(Path(self.trajectory.checklist_path).read_text())

    def round_dir(self, k: int) -> Path:
        d = self.dir / "rounds" / str(k)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def append(self, round_: Round) -> None:
        self.trajectory.rounds.append(round_)
        self.trajectory = Trajectory.model_validate(self.trajectory.model_dump())  # re-run the consistency checks
        self.save()

    def finish(self, status: str, output_round: int) -> None:
        self.trajectory = self.trajectory.model_copy(update={"status": status, "output_round": output_round})
        self.save()

    def sheets(self) -> list[FeedbackSheet]:
        return [FeedbackSheet.model_validate_json(Path(r.sheet_path).read_text()) for r in self.trajectory.rounds]

    def previous_statuses(self) -> dict[str, list[Status]]:
        out: dict[str, list[Status]] = {}
        for sheet in self.sheets():
            for v in sheet.verdicts:
                out.setdefault(v.item_id, []).append(v.status)
        return out

    def failed_targets(self) -> dict[str, int]:
        """Per item: the revisions so far that aimed at it and whose take still failed it."""
        out: dict[str, int] = {}
        for r, sheet in zip(self.trajectory.rounds, self.sheets()):
            if r.action != "revise":
                continue
            status = {v.item_id: v.status for v in sheet.verdicts}
            for t in r.targets:
                out[t] = out.get(t, 0) + (status.get(t) == "fail")
        return out
