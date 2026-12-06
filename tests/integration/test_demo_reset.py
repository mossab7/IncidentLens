import asyncio

import pytest
from app import auth, main
from app.config import Settings
from app.models import Workspace
from app.services import demo_reset
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

PRIMARY = {"Authorization": "Bearer demo-owner-token"}
SECONDARY = {"Authorization": "Bearer secondary-owner-token"}
CONFIRM = {"confirm": "RESET_DEMO_WORKSPACE"}


def configure_demo(monkeypatch: pytest.MonkeyPatch, *, enabled: bool = True) -> Settings:
    settings = Settings(
        demo_mode=enabled,
        demo_workspace_slug="demo",
        dev_workspace_tokens=SecretStr("demo-owner-token:demo,secondary-owner-token:secondary"),
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    return settings


@pytest.mark.integration
async def test_demo_reset_requires_auth_and_is_disabled_by_default(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_demo(monkeypatch, enabled=False)
    unauthenticated = await api_client.post("/api/v1/demo/reset", json=CONFIRM)
    disabled = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)

    assert unauthenticated.status_code == 404
    assert disabled.status_code == 404


@pytest.mark.integration
async def test_enabled_demo_reset_requires_auth_and_owner_role(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_demo(monkeypatch)
    unauthenticated = await api_client.post("/api/v1/demo/reset", json=CONFIRM)
    responder = await api_client.post(
        "/api/v1/demo/reset",
        headers={"Authorization": "Bearer dev-responder-token"},
        json=CONFIRM,
    )
    viewer = await api_client.post(
        "/api/v1/demo/reset",
        headers={"Authorization": "Bearer dev-viewer-token"},
        json=CONFIRM,
    )

    assert unauthenticated.status_code == 401
    assert responder.status_code == viewer.status_code == 403


def test_production_configuration_rejects_demo_mode() -> None:
    settings = Settings(
        security_mode="production",
        demo_mode=True,
        workspace_tokens=SecretStr("a" * 64 + ":demo"),
        webhook_workspace_tokens=SecretStr("b" * 64 + ":demo"),
    )
    with pytest.raises(ValueError, match="demo mode must be disabled"):
        settings.validate_security_configuration()


@pytest.mark.integration
async def test_demo_reset_is_workspace_scoped_and_rejects_cross_workspace_reset(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_demo(monkeypatch)
    demo_incident = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "demo-only record"}
    )
    secondary_incident = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "preserve other tenant"}
    )
    assert demo_incident.status_code == secondary_incident.status_code == 201

    forbidden = await api_client.post("/api/v1/demo/reset", headers=SECONDARY, json=CONFIRM)
    reset = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)
    demo_rows = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    secondary_rows = await api_client.get("/api/v1/incidents", headers=SECONDARY)

    assert forbidden.status_code == 404
    assert reset.status_code == 200
    assert reset.json() == {"reset": True, "workspace": "demo"}
    assert demo_rows.status_code == secondary_rows.status_code == 200
    assert demo_rows.json() == []
    assert [row["id"] for row in secondary_rows.json()] == [secondary_incident.json()["id"]]


@pytest.mark.integration
async def test_demo_reset_confirmation_and_active_investigation_boundaries(
    api_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_demo(monkeypatch)
    missing_confirmation = await api_client.post(
        "/api/v1/demo/reset", headers=PRIMARY, json={"confirm": "reset"}
    )
    attempted_workspace_override = await api_client.post(
        "/api/v1/demo/reset",
        headers=PRIMARY,
        json={**CONFIRM, "workspace": "secondary"},
    )
    incident = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "active investigation guard"}
    )
    investigation = await api_client.post(
        f"/api/v1/incidents/{incident.json()['id']}/investigations", headers=PRIMARY
    )
    refused = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)

    assert missing_confirmation.status_code == 422
    assert attempted_workspace_override.status_code == 422
    assert investigation.status_code == 202
    assert refused.status_code == 409
    remains = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    assert [row["id"] for row in remains.json()] == [incident.json()["id"]]


@pytest.mark.integration
async def test_repeated_demo_resets_are_idempotent_and_scoped(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_demo(monkeypatch)
    created = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "repeatable demo seed"}
    )
    foreign = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "untouched secondary"}
    )
    assert created.status_code == foreign.status_code == 201

    first = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)
    repeated = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)
    async with session_factory() as verify_session:
        workspace_after_resets = await verify_session.scalar(
            select(Workspace.id).where(Workspace.slug == "demo")
        )
    demo_rows = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    secondary_rows = await api_client.get("/api/v1/incidents", headers=SECONDARY)

    assert first.status_code == 200
    assert repeated.status_code == 200
    assert workspace_after_resets is None
    assert demo_rows.json() == []
    assert [row["id"] for row in secondary_rows.json()] == [foreign.json()["id"]]


@pytest.mark.integration
async def test_concurrent_resets_recover_from_quota_upsert_after_workspace_delete(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_demo(monkeypatch)
    created = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "deterministic reset race"}
    )
    foreign = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "untouched secondary"}
    )
    assert created.status_code == foreign.status_code == 201

    actual_quota_upsert = demo_reset.enforce_general_limit
    both_workspace_ids_captured = asyncio.Event()
    first_request_entered = asyncio.Event()
    first_reset_committed = asyncio.Event()
    captured_workspace_ids = []
    calls = 0
    observed_stale_workspace_fk: list[IntegrityError] = []

    async def synchronized_quota_upsert(session: AsyncSession, workspace_id) -> None:
        nonlocal calls
        calls += 1
        request_number = calls
        captured_workspace_ids.append(workspace_id)
        if request_number == 1:
            first_request_entered.set()
        elif request_number == 2:
            both_workspace_ids_captured.set()
        else:
            raise AssertionError("unexpected extra reset quota request")

        await asyncio.wait_for(both_workspace_ids_captured.wait(), timeout=5)
        if request_number == 2:
            await asyncio.wait_for(first_reset_committed.wait(), timeout=8)
        try:
            await actual_quota_upsert(session, workspace_id)
        except IntegrityError as error:
            if request_number != 2 or not demo_reset._is_demo_quota_workspace_delete_race(error):
                raise
            observed_stale_workspace_fk.append(error)
            raise

    monkeypatch.setattr(demo_reset, "enforce_general_limit", synchronized_quota_upsert)

    async def reset() -> object:
        return await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)

    first_task = asyncio.create_task(reset())
    second_task: asyncio.Task[object] | None = None
    try:
        await asyncio.wait_for(first_request_entered.wait(), timeout=5)
        second_task = asyncio.create_task(reset())
        await asyncio.wait_for(both_workspace_ids_captured.wait(), timeout=5)

        first_response = await asyncio.wait_for(first_task, timeout=8)
        assert first_response.status_code == 200
        first_reset_committed.set()
        second_response = await asyncio.wait_for(second_task, timeout=8)
    finally:
        first_reset_committed.set()
        pending = [task for task in (first_task, second_task) if task is not None]
        if any(not task.done() for task in pending):
            try:
                await asyncio.wait_for(asyncio.gather(*pending, return_exceptions=True), timeout=5)
            except TimeoutError:
                for task in pending:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)

    assert second_response.status_code == 200
    assert len(captured_workspace_ids) == 2
    assert captured_workspace_ids[0] == captured_workspace_ids[1]
    assert len(observed_stale_workspace_fk) == 1
    async with session_factory() as verify_session:
        workspace_after_resets = await verify_session.scalar(
            select(Workspace.id).where(Workspace.slug == "demo")
        )
    demo_rows = await api_client.get("/api/v1/incidents", headers=PRIMARY)
    secondary_rows = await api_client.get("/api/v1/incidents", headers=SECONDARY)
    assert workspace_after_resets is None
    assert demo_rows.json() == []
    assert [row["id"] for row in secondary_rows.json()] == [foreign.json()["id"]]


@pytest.mark.integration
async def test_demo_reset_racing_investigation_creation_is_serialized_and_tenant_scoped(
    api_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_demo(monkeypatch)
    incident = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "race the demo reset"}
    )
    foreign = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "foreign workspace survives"}
    )
    assert incident.status_code == foreign.status_code == 201

    async def investigate() -> int:
        response = await api_client.post(
            f"/api/v1/incidents/{incident.json()['id']}/investigations", headers=PRIMARY
        )
        return response.status_code

    async def reset() -> int:
        response = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)
        return response.status_code

    investigate_status, reset_status = await asyncio.gather(investigate(), reset())
    assert (investigate_status, reset_status) in {(202, 409), (404, 200)}

    secondary_rows = await api_client.get("/api/v1/incidents", headers=SECONDARY)
    assert [row["id"] for row in secondary_rows.json()] == [foreign.json()["id"]]
    if reset_status == 409:
        demo_rows = await api_client.get("/api/v1/incidents", headers=PRIMARY)
        assert [row["id"] for row in demo_rows.json()] == [incident.json()["id"]]
    else:
        demo_rows = await api_client.get("/api/v1/incidents", headers=PRIMARY)
        assert demo_rows.json() == []


@pytest.mark.integration
@pytest.mark.parametrize("first_request", ["investigation", "reset"])
async def test_demo_reset_race_is_ordered_at_the_postgres_workspace_lock(
    api_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    first_request: str,
) -> None:
    """Hold the tenant row lock until both real HTTP requests are queued behind it."""
    configure_demo(monkeypatch)
    incident = await api_client.post(
        "/api/v1/incidents", headers=PRIMARY, json={"title": "ordered reset race"}
    )
    foreign = await api_client.post(
        "/api/v1/incidents", headers=SECONDARY, json={"title": "foreign sentinel"}
    )
    assert incident.status_code == foreign.status_code == 201

    async def investigate() -> int:
        response = await api_client.post(
            f"/api/v1/incidents/{incident.json()['id']}/investigations", headers=PRIMARY
        )
        return response.status_code

    async def reset() -> int:
        response = await api_client.post("/api/v1/demo/reset", headers=PRIMARY, json=CONFIRM)
        return response.status_code

    async def wait_for_blocked_workspace_updates(
        expected: int,
        tasks: list[asyncio.Task[int]],
        blocker_pid: int,
    ) -> None:
        deadline = asyncio.get_running_loop().time() + 5
        wait_query = text(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND state = 'active' "
            "AND wait_event_type = 'Lock' "
            "AND query ILIKE '%workspaces%' AND query ILIKE '%FOR UPDATE%'"
        )
        activity_query = text(
            "SELECT pid, usename, application_name, state, wait_event_type, wait_event, "
            "query, pg_blocking_pids(pid) AS blocking_pids "
            "FROM pg_stat_activity WHERE datname = current_database() ORDER BY pid"
        )
        while asyncio.get_running_loop().time() < deadline:
            async with session_factory() as observer:
                waiting = await observer.scalar(wait_query)
            if (waiting or 0) >= expected:
                assert all(not task.done() for task in tasks), (
                    f"HTTP request completed before lock release; blocker_pid={blocker_pid}"
                )
                return
            await asyncio.sleep(0.025)
        async with session_factory() as observer:
            activities = (await observer.execute(activity_query)).mappings().all()
        task_states: list[str] = []
        for task in tasks:
            if task.done():
                try:
                    task_states.append(f"done,result={task.result()}")
                except BaseException as error:
                    task_states.append(f"done,error={type(error).__name__}:{error}")
            else:
                task_states.append("pending")
        raise AssertionError(
            f"expected {expected} HTTP request(s) blocked on workspace row lock; "
            f"blocker_pid={blocker_pid}; tasks={task_states}; "
            f"pg_stat_activity={[dict(row) for row in activities]}"
        )

    async with session_factory() as blocker:
        # Quota upserts take FK KEY SHARE locks on the workspace row. Holding
        # KEY SHARE lets those commits finish while queueing the route's FOR UPDATE.
        await blocker.execute(
            select(Workspace.id).where(Workspace.slug == "demo").with_for_update(key_share=True)
        )
        blocker_pid = await blocker.scalar(text("SELECT pg_backend_pid()"))

        tasks: list[asyncio.Task[int]] = []
        try:
            first = asyncio.create_task(
                investigate() if first_request == "investigation" else reset()
            )
            tasks.append(first)
            await wait_for_blocked_workspace_updates(1, tasks, blocker_pid)
            second = asyncio.create_task(
                reset() if first_request == "investigation" else investigate()
            )
            tasks.append(second)
            await wait_for_blocked_workspace_updates(2, tasks, blocker_pid)
            await blocker.commit()
            first_status, second_status = await asyncio.wait_for(
                asyncio.gather(first, second), timeout=8
            )
        except BaseException:
            await blocker.rollback()
            try:
                await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), timeout=5)
            except TimeoutError:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            raise

    if first_request == "investigation":
        assert (first_status, second_status) == (202, 409)
    else:
        assert (first_status, second_status) == (200, 404)

    secondary_rows = await api_client.get("/api/v1/incidents", headers=SECONDARY)
    assert [row["id"] for row in secondary_rows.json()] == [foreign.json()["id"]]
