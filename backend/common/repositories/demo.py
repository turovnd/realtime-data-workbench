from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from common.models import AnalysisJob, AnalysisResult, Feedback
from common.repositories.coordination import changed
from common.schemas.demo import DemoFeedback


def save_examples(session: Session, workspace_id: str, samples: list[DemoFeedback]) -> None:
    """Install the curated reading examples in a newly created workspace."""
    now = datetime.now(UTC)
    records = [
        Feedback(
            id=str(uuid4()),
            workspace_id=workspace_id,
            identity=f"example:{position}",
            sequence=position,
            text=sample.text,
            channel=sample.channel,
            ingested_at=now,
        )
        for position, sample in enumerate(samples, start=1)
    ]
    session.add_all(records)
    session.flush()

    for record, sample in zip(records, samples, strict=True):
        session.add(
            AnalysisJob(
                id=str(uuid4()),
                workspace_id=workspace_id,
                record_id=record.id,
                config="v1",
                run=1,
                origin="live",
                provider="deterministic-rules/1",
                status="succeeded",
                attempts=0,
                available_at=now,
            )
        )
        session.add(
            AnalysisResult(
                id=str(uuid4()),
                workspace_id=workspace_id,
                record_id=record.id,
                config="v1",
                run=1,
                provider="deterministic-rules/1",
                payload=sample.analysis.model_dump(mode="json"),
                created_at=now,
            )
        )

    changed(session, workspace_id)
