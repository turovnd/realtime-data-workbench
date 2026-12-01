"""Frozen batch selections and their original processing results."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import and_
from sqlalchemy.orm import Session

from common.models import AnalysisBatch, AnalysisJob, AnalysisResult, Feedback
from common.repositories.feedback import job_view, output_view
from common.schemas.backfill_details import BatchItem
from common.schemas.backfills import BatchView
from common.schemas.common import Config


def selected_records(session: Session, workspace_id: str, ids: list[str]) -> list[Feedback]:
    return (
        session.query(Feedback)
        .filter(Feedback.workspace_id == workspace_id, Feedback.id.in_(ids))
        .all()
    )


def configuration_jobs(session: Session, ids: list[str], config: Config) -> list[AnalysisJob]:
    return (
        session.query(AnalysisJob)
        .outerjoin(AnalysisBatch, AnalysisBatch.id == AnalysisJob.batch_id)
        .filter(
            AnalysisBatch.request_identity.is_(None),
            AnalysisJob.record_id.in_(ids),
            AnalysisJob.config == config,
            AnalysisJob.origin != "analysis",
        )
        .all()
    )


def find_request(session: Session, workspace_id: str, identity: str) -> AnalysisBatch | None:
    return (
        session.query(AnalysisBatch)
        .filter(
            AnalysisBatch.workspace_id == workspace_id, AnalysisBatch.request_identity == identity
        )
        .one_or_none()
    )


def contains_backfill(session: Session, workspace_id: str, batch_id: str) -> bool:
    return bool(
        session.query(AnalysisBatch.id)
        .filter(AnalysisBatch.workspace_id == workspace_id, AnalysisBatch.id == batch_id)
        .scalar()
    )


def cancel_unfinished(session: Session, workspace_id: str, batch_id: str) -> None:
    # Fencing every unfinished child in the same transaction prevents late results
    # from a worker which already started an external call.
    session.query(AnalysisBatch).filter(
        AnalysisBatch.workspace_id == workspace_id, AnalysisBatch.id == batch_id
    ).update({AnalysisBatch.cancelled: True})
    session.query(AnalysisJob).filter(
        AnalysisJob.workspace_id == workspace_id,
        AnalysisJob.batch_id == batch_id,
        AnalysisJob.status.in_(["queued", "leased"]),
    ).update(
        {
            AnalysisJob.status: "cancelled",
            AnalysisJob.fence: AnalysisJob.fence + 1,
            AnalysisJob.lease_until: None,
        }
    )


@dataclass(frozen=True)
class StoredBatch:
    view: BatchView
    record_ids: list[str]
    job_ids: list[str]


def batch_view(batch: AnalysisBatch, jobs: Sequence[AnalysisJob]) -> BatchView:
    job_ids = set(batch.job_ids)
    progress = [job.status for job in jobs if job.id in job_ids]
    return BatchView(
        id=batch.id,
        config=batch.config,
        selected=len(batch.record_ids),
        completed=progress.count("succeeded"),
        failed=progress.count("failed"),
        cancelled=batch.cancelled,
        watermark=batch.watermark,
    )


def get_backfill(session: Session, workspace_id: str, batch_id: str) -> StoredBatch | None:
    batch = (
        session.query(AnalysisBatch)
        .filter(AnalysisBatch.workspace_id == workspace_id, AnalysisBatch.id == batch_id)
        .one_or_none()
    )
    if batch is None:
        return None
    jobs = (
        session.query(AnalysisJob)
        .filter(
            AnalysisJob.workspace_id == workspace_id,
            AnalysisJob.id.in_(batch.job_ids),
        )
        .all()
    )
    return StoredBatch(
        view=batch_view(batch, jobs), record_ids=batch.record_ids, job_ids=batch.job_ids
    )


def batch_items(
    session: Session, workspace_id: str, ids: list[str], job_ids: list[str]
) -> list[BatchItem]:
    """Read exact historical batch results without a recent-history window."""
    if len(ids) > 50:
        raise ValueError("Batch detail pages are limited to 50 records")
    rows = (
        session.query(Feedback, AnalysisJob, AnalysisResult)
        .outerjoin(
            AnalysisJob,
            and_(
                AnalysisJob.record_id == Feedback.id,
                AnalysisJob.workspace_id == workspace_id,
                AnalysisJob.id.in_(job_ids),
            ),
        )
        .outerjoin(
            AnalysisResult,
            and_(
                AnalysisResult.record_id == Feedback.id,
                AnalysisResult.workspace_id == workspace_id,
                AnalysisResult.run == AnalysisJob.run,
                AnalysisResult.config == AnalysisJob.config,
            ),
        )
        .filter(Feedback.workspace_id == workspace_id, Feedback.id.in_(ids))
        .order_by(Feedback.sequence.desc())
        .all()
    )
    return [
        BatchItem(
            record_id=feedback.id,
            sequence=feedback.sequence,
            text=feedback.text,
            channel=feedback.channel,
            job=job_view(job) if job is not None else None,
            output=output_view(output) if output is not None else None,
        )
        for feedback, job, output in rows
    ]
