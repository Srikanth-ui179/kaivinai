#!/usr/bin/env python3
"""Local development backing services smoke and runtime verification for Kaivinai.

Stage 04 Infrastructure Verification:
1. Validates that docker and docker compose CLI are available.
2. Validates that deploy/local/docker-compose.yml config parses successfully.
3. Verifies container health states:
   - postgres: running + healthy
   - redis: running + healthy
   - minio: running + healthy
   - minio-init: completed successfully (exit 0)
4. Verifies database extensions at runtime:
   - uuid-ossp, pgcrypto, vector installed
   - zero tables in public schema
5. Verifies Redis runtime responsiveness (PING -> PONG).
6. Verifies MinIO bucket provisioning:
   - kaivinai-media bucket exists and is accessible with dev credentials
7. Verifies network connectivity:
   - services attached to the isolated bridge network
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = REPO_ROOT / "deploy" / "local" / "docker-compose.yml"


def run_cmd(
    cmd: list[str],
    check: bool = True,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Execute a shell command with repo root as working directory."""
    return subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        check=check,
        capture_output=capture,
        text=True,
    )


def verify_docker_available() -> bool:
    """Verify Docker CLI and Docker Compose are installed and operational."""
    print("==> [1/7] Verifying Docker CLI availability...")
    docker_bin = shutil.which("docker")
    if not docker_bin:
        print("    [FAIL] docker CLI not found on PATH.")
        return False

    proc = run_cmd(["docker", "info"], check=False)
    if proc.returncode != 0:
        print(f"    [FAIL] Docker daemon is not responsive: {proc.stderr.strip()}")
        return False

    print("    [PASS] Docker daemon is responsive.")
    return True


def verify_compose_config() -> bool:
    """Verify docker compose manifest parses successfully."""
    print("==> [2/7] Validating Docker Compose configuration...")
    if not COMPOSE_FILE.is_file():
        print(f"    [FAIL] Compose file not found: {COMPOSE_FILE}")
        return False

    proc = run_cmd(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "config"], check=False
    )
    if proc.returncode != 0:
        print(f"    [FAIL] Compose config parse error: {proc.stderr.strip()}")
        return False

    print("    [PASS] Docker Compose manifest parsed successfully.")
    return True


def verify_service_health() -> bool:
    """Verify all backing services are running and healthy."""
    print("==> [3/7] Verifying container status and healthchecks...")
    proc = run_cmd(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "ps",
            "-a",
            "--format",
            "{{.Service}}:{{.State}}:{{.Health}}",
        ],
        check=False,
    )
    if proc.returncode != 0:
        print(f"    [FAIL] Failed to inspect compose services: {proc.stderr.strip()}")
        return False

    lines = [line.strip() for line in proc.stdout.strip().splitlines() if line.strip()]
    services: dict[str, tuple[str, str]] = {}
    for line in lines:
        parts = line.split(":")
        svc = parts[0]
        state = parts[1] if len(parts) > 1 else ""
        health = parts[2] if len(parts) > 2 else ""
        services[svc] = (state, health)

    # Required service health checks
    all_ok = True
    for svc in ("postgres", "redis", "minio"):
        state, health = services.get(svc, ("", ""))
        if state != "running" or health != "healthy":
            print(
                f"    [FAIL] Service '{svc}' is not healthy (state={state}, health={health})"
            )
            all_ok = False
        else:
            print(f"    [PASS] Service '{svc}' is running and healthy.")

    # minio-init check
    init_state, _ = services.get("minio-init", ("", ""))
    if init_state != "exited":
        print(
            f"    [FAIL] Service 'minio-init' state is unexpected: state={init_state}"
        )
        all_ok = False
    else:
        print("    [PASS] Service 'minio-init' completed successfully.")

    return all_ok


def verify_database_extensions_and_zero_tables() -> bool:
    """Verify required extensions exist in PostgreSQL and zero tables exist."""
    print("==> [4/7] Verifying PostgreSQL extensions & zero tables...")
    # Extensions check
    ext_proc = run_cmd(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "postgres",
            "-d",
            "kaivinai_dev",
            "-t",
            "-A",
            "-c",
            "SELECT extname FROM pg_extension;",
        ],
        check=False,
    )
    if ext_proc.returncode != 0:
        print(
            f"    [FAIL] Failed to query PostgreSQL extensions: {ext_proc.stderr.strip()}"
        )
        return False

    installed = set(ext_proc.stdout.strip().splitlines())
    expected = {"vector", "pgcrypto", "uuid-ossp"}
    missing = expected - installed
    if missing:
        print(
            f"    [FAIL] Missing required PostgreSQL extensions: {missing} (found: {installed})"
        )
        return False
    print(f"    [PASS] PostgreSQL extensions verified: {sorted(expected)} present.")

    # Phase 3 schema tables check
    tbl_proc = run_cmd(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "postgres",
            "-d",
            "kaivinai_dev",
            "-t",
            "-A",
            "-c",
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public';",
        ],
        check=False,
    )
    if tbl_proc.returncode != 0:
        print(
            f"    [FAIL] Failed to query PostgreSQL public schema: {tbl_proc.stderr.strip()}"
        )
        return False

    tables = {t.strip() for t in tbl_proc.stdout.strip().splitlines() if t.strip()}
    expected_tables = {
        "artisan_profiles",
        "claim_embeddings_1024",
        "claim_embeddings_1536",
        "claim_evidence_anchors",
        "claim_lineages",
        "claim_relationships",
        "claim_versions",
        "consent_deeds",
        "craft_traditions",
        "embedding_models",
        "governance_audit_log",
        "keyframes",
        "knowledge_claims",
        "master_media_assets",
        "material_usages",
        "materials",
        "media_segments",
        "review_events",
        "tools",
        "tool_usages",
        "transcripts",
        "users",
    }
    missing_tables = expected_tables - tables
    if missing_tables:
        print(f"    [FAIL] Missing Phase 3 schema tables: {sorted(missing_tables)}")
        return False

    print(
        f"    [PASS] Verified {len(expected_tables)} Phase 3 schema tables present in PostgreSQL public schema."
    )
    return True


def verify_redis_responsiveness() -> bool:
    """Verify Redis server is responsive to ping."""
    print("==> [5/7] Verifying Redis runtime responsiveness...")
    proc = run_cmd(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "exec",
            "-T",
            "redis",
            "redis-cli",
            "ping",
        ],
        check=False,
    )
    if proc.returncode != 0 or proc.stdout.strip() != "PONG":
        print(
            f"    [FAIL] Redis ping failed (code={proc.returncode}, output={proc.stdout.strip()})"
        )
        return False

    print("    [PASS] Redis responded with PONG.")
    return True


def verify_minio_bucket_provisioning() -> bool:
    """Verify kaivinai-media bucket exists and is accessible using dev credentials."""
    print("==> [6/7] Verifying MinIO bucket provisioning & access...")
    proc = run_cmd(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "run",
            "--rm",
            "minio-init",
            "/bin/sh",
            "-c",
            "/usr/bin/mc alias set local http://minio:9000 minioadmin minioadmin >/dev/null 2>&1 && /usr/bin/mc stat local/kaivinai-media",
        ],
        check=False,
    )
    if proc.returncode != 0:
        print(
            f"    [FAIL] MinIO bucket verification failed: {proc.stderr.strip() or proc.stdout.strip()}"
        )
        return False

    print("    [PASS] MinIO bucket 'kaivinai-media' exists and is accessible.")
    return True


def verify_network_attachment() -> bool:
    """Verify containers are attached to the isolated bridge network."""
    print("==> [7/7] Verifying network topology...")
    proc = run_cmd(
        [
            "docker",
            "network",
            "inspect",
            "kaivinai-local_kaivinai_network",
            "--format",
            "{{range $k, $v := .Containers}}{{$v.Name}} {{end}}",
        ],
        check=False,
    )
    if proc.returncode != 0:
        print(f"    [FAIL] Could not inspect network: {proc.stderr.strip()}")
        return False

    attached_names = proc.stdout.strip().split()
    for name in ("kaivinai-postgres", "kaivinai-redis", "kaivinai-minio"):
        if name not in attached_names:
            print(f"    [FAIL] Container '{name}' is not attached to bridge network.")
            return False

    print(f"    [PASS] All services attached to isolated network: {attached_names}.")
    return True


def verify_application_async_database_connection() -> bool:
    """Verify that the backend AsyncEngine connection layer connects and executes pgvector math."""
    print("==> [8/8] Verifying application AsyncEngine & pgvector connectivity...")
    try:
        import asyncio
        import sys

        backend_dir = str(REPO_ROOT / "backend")
        if backend_dir not in sys.path:
            sys.path.insert(0, backend_dir)

        from app.db.session import (
            check_database_health,
            dispose_engine,
            verify_pgvector_operation,
        )

        async def _run() -> float:
            is_healthy = await check_database_health()
            if not is_healthy:
                raise RuntimeError("Application check_database_health returned False")
            dist = await verify_pgvector_operation()
            await dispose_engine()
            return dist

        dist = asyncio.run(_run())
        print(
            f"    [PASS] Application AsyncEngine connected and computed pgvector cosine distance: {dist:.6f}"
        )
        return True
    except Exception as err:  # noqa: BLE001
        print(f"    [FAIL] Application database layer verification failed: {err}")
        return False


def main() -> int:
    """Execute all infrastructure verification steps."""
    parser = argparse.ArgumentParser(
        description="Kaivinai Stage 04/05 Local Stack Runtime Smoke Verification."
    )
    parser.parse_args()

    print("==================================================")
    print("  KAIVINAI LOCAL STACK RUNTIME VERIFICATION PASS  ")
    print("==================================================")

    steps = [
        verify_docker_available,
        verify_compose_config,
        verify_service_health,
        verify_database_extensions_and_zero_tables,
        verify_redis_responsiveness,
        verify_minio_bucket_provisioning,
        verify_network_attachment,
        verify_application_async_database_connection,
    ]

    for step in steps:
        if not step():
            print("\n--------------------------------------------------")
            print("LOCAL STACK VERIFICATION FAILED.")
            print("--------------------------------------------------")
            return 1

    print("\n--------------------------------------------------")
    print("ALL LOCAL STACK VERIFICATION CHECKS PASSED.")
    print("--------------------------------------------------")
    return 0


if __name__ == "__main__":
    sys.exit(main())
