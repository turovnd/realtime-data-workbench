import asyncio
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import Session

from common.infrastructure.database import run_transaction
from common.logic.errors import AuthenticationError
from common.logic.ingestion import check_capacity
from common.logic.synthetic import SAMPLES
from common.repositories.accounts import account_session, create_account, find_account
from common.repositories.demo import save_examples
from common.repositories.ingestion import record_counts
from common.repositories.sessions import create_session, identity
from common.schemas.auth import Credentials, SessionResult

hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
hash_slots = asyncio.Semaphore(2)
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


async def register(engine: AsyncEngine, credentials: Credentials) -> SessionResult:
    async with hash_slots:
        password_hash = await asyncio.to_thread(hasher.hash, credentials.password)

    return await run_transaction(engine, create_account, credentials.email, password_hash)


async def login(engine: AsyncEngine, credentials: Credentials) -> SessionResult:
    account = await run_transaction(engine, find_account, credentials.email)
    encoded = account.password_hash if account is not None else dummy_hash

    try:
        async with hash_slots:
            await asyncio.to_thread(hasher.verify, encoded, credentials.password)
    except VerificationError as exc:
        raise AuthenticationError("Email or password is incorrect") from exc

    if account is None:
        raise AuthenticationError("Email or password is incorrect")

    return await run_transaction(engine, account_session, account)


def create_demo(session: Session) -> SessionResult:
    token = create_session(session)
    person = identity(session, token)
    assert person is not None

    own, total = record_counts(session, person.workspace_id)
    check_capacity(own, total, len(SAMPLES))
    save_examples(session, person.workspace_id, SAMPLES)
    return SessionResult(**person.model_dump(), token=token)
