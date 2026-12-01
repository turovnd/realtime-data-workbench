"""Freeze one selection, retain prior versions, and fence cancellation atomically."""

from uuid import uuid4

from sqlalchemy.orm import Session

from common.logic.errors import ConflictError
from common.models import AnalysisBatch
from common.repositories import backfills
from common.repositories.coordination import changed, lock_workspace
from common.repositories.jobs import enqueue
from common.schemas.backfills import BackfillInput


def start_backfill(
    session: Session,
    request: BackfillInput,
    workspace_id: str = "test",
    provider: str = "deterministic-rules/1",
) -> str:
    lock_workspace(session)
    ids = list(dict.fromkeys(request.record_ids))
    identity = str(request.identity) if request.identity else None
    if identity:
        prior = backfills.find_request(session, workspace_id, identity)
        if prior:
            if set(prior.record_ids) != set(ids) or prior.config != request.config:
                raise ConflictError("This request identity was used for a different selection")
            return prior.id

    found = backfills.selected_records(session, workspace_id, ids)
    if len(found) != len(ids):
        raise ConflictError("Some selected records no longer exist")

    # Clients without a request key use the original one-time configuration backfill.
    reuse = {} if identity else _completed_configuration(session, ids, request)
    batch_id = str(uuid4())
    batch = AnalysisBatch(
        id=batch_id,
        workspace_id=workspace_id,
        request_identity=identity,
        config=request.config,
        record_ids=ids,
        watermark=max(row.sequence for row in found),
        job_ids=[],
        cancelled=False,
    )
    session.add(batch)
    session.flush()
    job_ids = []
    for record_id in ids:
        job_id = reuse.get(record_id)
        if job_id is None:
            job_id = enqueue(
                session, record_id, request.config, "backfill", batch_id, workspace_id, provider
            )
        job_ids.append(job_id)
    batch.job_ids = job_ids
    changed(session, workspace_id)
    return batch_id


def _completed_configuration(
    session: Session, ids: list[str], request: BackfillInput
) -> dict[str, str]:
    existing = backfills.configuration_jobs(session, ids, request.config)
    if any(job.status != "succeeded" for job in existing):
        raise ConflictError("Selected version already has work; retry or cancel its existing batch")
    if len(existing) == len(ids):
        raise ConflictError("This version is already complete for every selected record")
    return {job.record_id: job.id for job in existing}


def cancel_backfill(session: Session, batch_id: str, workspace_id: str = "test") -> None:
    lock_workspace(session)
    if not backfills.contains_backfill(session, workspace_id, batch_id):
        raise ConflictError("Batch does not exist")
    backfills.cancel_unfinished(session, workspace_id, batch_id)
    changed(session, workspace_id)
