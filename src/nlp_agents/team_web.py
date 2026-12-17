"""Local, standard-library web chat API for the persisted four-role runtime.

This module intentionally stays outside ``team.py``: it wraps the existing
``TeamRuntime`` with an app-owned session directory (custom scenario snapshot,
JSON state, revision archives) and a small loopback-only HTTP server.  Model
providers are only constructed when an explicit run/reply needs one.
"""

from __future__ import annotations

import argparse
import base64
import codecs
import copy
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlsplit

from markdown_it import MarkdownIt

from nlp_agents import peer_review, review_rules, slides
from nlp_agents.experience import ExperienceError
from nlp_agents.git_service import (
    TOKEN_ENV,
    GitServiceError,
    GitWorkspaceService,
    validate_branch,
    validate_remote_url,
)
from nlp_agents.memory_transfer import reuse_validated_memory
from nlp_agents.providers import ProviderError, SchoolProvider
from nlp_agents.scenario import (
    EVALUATION_SUITE_FILENAME,
    Scenario,
    ScenarioError,
    discover_scenarios,
)
from nlp_agents.slides import RESPONSIVE_SLIDE_STYLE
from nlp_agents.strict_json import parse_json
from nlp_agents.team import (
    DEFAULT_MAX_STEPS,
    MAX_RETRY_OUTPUT_TOKENS,
    ProviderFactory,
    TeamError,
    TeamRuntime,
)
from nlp_agents.team_cli import make_provider_factory
from nlp_agents.workspace import WorkspaceError

APP_NAME = "团队工作台 / NLP Studio"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7860
DEFAULT_MAX_REQUESTS = 64
MIN_MAX_REQUESTS = 4
MAX_MAX_REQUESTS = 512
MAX_BATCH_STEPS = 3
MAX_AUTO_PARALLEL = 3
WEB_INITIAL_OUTPUT_TOKENS = 4096
WEB_MAX_REQUESTS = 35
WEB_TIMEOUT_SECONDS = 6
WEB_DNS_MODE = "public-doh"
WEB_AUTO_OUTPUT_CAPS = {2048: 4096, 4096: MAX_RETRY_OUTPUT_TOKENS}
INTERRUPTED_BATCH_MESSAGE = "工具执行被中断，先核对已产生的结果，再从命令行显式重试。"
AUTO_OUTPUT_RETRY_REASON = (
    "Automatic web recovery after provider_output_limit; resume the exact saved "
    "work item without replaying tools or a partial reply."
)
MAX_BODY_BYTES = 64 * 1024
MAX_FILE_BYTES = 64 * 1024
MAX_TITLE_CHARS = 120
MAX_TASK_CHARS = 32_000
MAX_MESSAGE_CHARS = 16_000
MAX_STATIC_BYTES = 4 * 1024 * 1024
STATIC_PAGES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/app.js": "app.js",
    "/styles.css": "styles.css",
    "/midtest": "midtest.html",
    "/midtest/": "midtest.html",
    "/midtest.css": "midtest.css",
}
# Only the reviewed, tracked artifacts are available here. Historical sessions,
# course source files, credentials and private agent messages stay outside this archive.
MIDTEST_ARCHIVE_FILES = {
    "booking-readme.md": "deliverables/meeting-room-booking/README.md",
    "booking-acceptance.md": "deliverables/meeting-room-booking/ACCEPTANCE.md",
    "dashboard.png": None,
    "dashboard-acceptance.md": "deliverables/meeting-room-booking/DASHBOARD_ACCEPTANCE.md",
    "dashboard-guide.md": "deliverables/meeting-room-booking/DASHBOARD.md",
    "dashboard-check.json": "deliverables/meeting-room-booking/dashboard_acceptance_result.json",
    "campus-ai.md": "deliverables/newsroom/campus-ai/final_article.md",
    "channel-drafts.md": "deliverables/newsroom/campus-ai/channel_drafts.md",
    "ai-detectors.md": "deliverables/newsroom/ai-writing-detectors/fact_check.md",
    "investment-proposal.md": "deliverables/fund/simulated-proposal/proposal.md",
    "semiconductor-slides.html": "deliverables/fund/semiconductor-outlook/slides.html",
    "report.md": "docs/evidence/midtest_report.md",
    "rerun-report.md": None,
    "rerun-booking.md": None,
    "rerun-dashboard.md": None,
    "rerun-campus.md": None,
    "rerun-detectors.md": None,
    "rerun-proposal.md": None,
    "rerun-slides.md": None,
    "rerun-semiconductor.html": None,
    "rerun-dashboard.png": None,
    "paired-booking.md": None,
    "paired-campus.md": None,
    "paired-comparison.md": None,
    "paired-dashboard.md": None,
    "paired-dashboard.png": None,
    "paired-detectors.md": None,
    "paired-evaluation.md": None,
    "paired-proposal.md": None,
    "paired-semiconductor.html": None,
    "paired-slides.md": None,
}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
)
# Retain the fixed navigation/style hashes. The view may also use our static
# layout rule. No hash is derived from a requested file or user-supplied data.
_DECK_STYLE_DIGEST = base64.b64encode(
    hashlib.sha256(RESPONSIVE_SLIDE_STYLE.encode()).digest()
).decode("ascii")
MIDTEST_DECK_POLICY = (
    "default-src 'none'; script-src 'sha256-xumh6+lgQxnY2dWhwZh4YLHoXmecgWmC8PzOrVc/uwI='; "
    "style-src 'sha256-Qd5xBlieL+DBzz5TQ5wJhukK759ht6M9FUMpACCIuTI=' "
    f"'sha256-{_DECK_STYLE_DIGEST}'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)
SESSION_ID_RE = re.compile(r"[0-9a-f]{32}\Z")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
PROVIDER_IDS = ("deepseek", "school")
PROVIDER_LABELS = {"deepseek": "DeepSeek", "school": "学校模型网关"}
PUBLIC_FILE_SUFFIXES = frozenset({".md", ".txt", ".py", ".html"})
PRIVATE_CONFIG_KEYS = (
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "SCHOOL_API_KEY",
    "SCHOOL_API_BASE_URL",
    "SCHOOL_MODEL",
    "SCHOOL_AUTH_MODE",
    "SCHOOL_TOKEN_PARAMETER",
)
PUBLIC_MESSAGE_TYPES = frozenset(
    {"task_started", "group_message", "finish_task", "session_revision"}
)
NONTERMINAL_STEP_STATUSES = frozenset({"continue", "queued", "subtask_completed"})
_FINISHED_STEP_STATUSES = frozenset({"delivered", "idle", "no_task"})
_FAILED_STEP_STATUSES = frozenset({"failed", "budget_exhausted"})
# Keep prose such as “risk-buffer” intact while masking embedded long token strings.
_SECRET_PATTERN = re.compile(
    r"(?:"
    r"(?<![A-Za-z0-9_])sk-[A-Za-z0-9_-]{6,}"
    r"|sk-[A-Za-z0-9_-]{24,}"
    r"|Bearer\s+[A-Za-z0-9._~+/-]{8,}"
    r")",
    re.IGNORECASE,
)


class APIError(Exception):
    """An HTTP/API failure with a stable code and a user-safe message."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _positive_int(value: object, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise APIError(400, f"invalid_{name}", f"{name} 必须是整数")
    return value


def _one_line(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    return text[:limit].strip()


def _json_safe(value: object) -> bool:
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        return False
    return True


def _atomic_write(path: Path, data: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            if temporary.exists():
                temporary.unlink()
        except OSError:
            pass


def _read_private_json(source: object, label: str) -> object:
    if isinstance(source, dict):
        return source
    path = Path(str(source)).expanduser()
    if path.is_symlink():
        raise ValueError(f"{label} must not be a symbolic link")
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"{label} could not be read") from exc
    if len(raw_bytes) > MAX_BODY_BYTES:
        raise ValueError(f"{label} is too large")
    try:
        return parse_json(raw_bytes.decode("utf-8"))
    except ValueError as exc:
        raise ValueError(f"{label} is not valid JSON") from exc


def _load_private_config(source: object) -> dict[str, str]:
    """Read only the allowlisted private file keys, never echoing values."""
    if source is None:
        return {}
    raw = _read_private_json(source, "Private config")
    if not isinstance(raw, dict):
        raise TypeError("Private config must be a JSON object")
    result: dict[str, str] = {}
    unknown = sorted(set(raw) - set(PRIVATE_CONFIG_KEYS))
    if unknown:
        raise ValueError(f"Private config key is not allowed: {unknown[0]}")
    for key, value in raw.items():
        if not isinstance(value, str):
            raise TypeError(f"Private config value for {key} must be text")
        result[key] = value
    return result


def _valid_git_token(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise TypeError("Git token must be non-empty text")
    token = value.strip()
    if len(token) > 4096 or any(marker in token for marker in ("\x00", "\n", "\r")):
        raise ValueError("Git token is invalid")
    return token


def _load_git_token(source: object) -> str | None:
    """Read only NLP_GITHUB_TOKEN from a host private JSON file."""
    if source is None:
        return None
    raw = _read_private_json(source, "Git token file")
    if not isinstance(raw, dict):
        raise TypeError("Git token file must be a JSON object")
    if TOKEN_ENV not in raw:
        raise ValueError(f"Git token file must contain {TOKEN_ENV}")
    return _valid_git_token(raw.get(TOKEN_ENV))


def _loopback_host(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("host must be a loopback host name")
    host = value.strip().lower()
    if host not in LOOPBACK_HOSTS:
        raise ValueError("host must be 127.0.0.1, localhost, or ::1")
    return host


def _host_header_is_local(value: str) -> bool:
    if not isinstance(value, str) or not value:
        return False
    if any(character in value for character in "/\\@ \t\r\n"):
        return False
    try:
        parsed = urlsplit(f"//{value}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return False
    if hostname is None or hostname.lower() not in LOOPBACK_HOSTS:
        return False
    return not (port is not None and not 0 < port <= 65535)


def _origin_is_same(request_host: str, origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.hostname.lower() not in LOOPBACK_HOSTS:
        return False
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return False
    try:
        expected = urlsplit(f"//{request_host}")
        expected_port = expected.port
    except ValueError:
        return False
    expected_host = (expected.hostname or "").lower()
    if expected_host not in LOOPBACK_HOSTS:
        return False
    origin_port = parsed.port
    if origin_port is None:
        origin_port = 80 if parsed.scheme == "http" else 443
    if expected_port is None:
        expected_port = 80 if parsed.scheme == "http" else 443
    return parsed.hostname.lower() == expected_host and origin_port == expected_port


def _safe_filename(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]", "_", value).strip("._")
    return name or "download.txt"


class _SessionRecord:
    def __init__(self, session_dir: Path, meta: dict):
        self.session_dir = session_dir
        self.id = str(meta["id"])
        self.meta = meta
        self.lock = threading.RLock()
        self.job_lock = threading.Lock()
        self.job: dict[str, object] = {
            "status": "idle",
            "steps_completed": 0,
            "max_steps": 0,
            "pause_requested": False,
        }
        self.thread: threading.Thread | None = None

    @property
    def session_path(self) -> Path:
        return self.session_dir / "session.json"

    @property
    def meta_path(self) -> Path:
        return self.session_dir / "meta.json"


def _archive_session_links(data: bytes, records: dict[str, _SessionRecord]) -> bytes:
    """Resolve the fixed archive's local workbench links without bundling private sessions."""
    def resolve(match: re.Match[bytes]) -> bytes:
        record = records.get(match[1].decode("ascii"))
        if (
            record is not None
            and not record.session_dir.is_symlink()
            and not record.session_path.is_symlink()
            and record.session_path.is_file()
        ):
            return match[0]
        return (
            '<span class="archive-session-unavailable">Local session unavailable '
            '<span lang="zh-CN">本机无此会话</span></span>'
        ).encode()

    # This matches only local links in our static gallery and MarkdownIt output.
    return re.sub(
        rb'<a href="/\?session=([a-f0-9]{32})&amp;channel=[A-Za-z0-9_-]+">[^<]*</a>',
        resolve,
        data,
    )


class ChatApplication:
    """Application state plus all API operations; independent of HTTP classes."""

    def __init__(
        self,
        scenario_dir: str | Path,
        sessions_root: str | Path,
        *,
        allow_live: bool = False,
        private_config: object = None,
        provider_factory: ProviderFactory | None = None,
        sandbox_factory: Callable[[object], object] | None = None,
        web_ui_dir: str | Path | None = None,
        git_remote_url: str | None = None,
        git_token_file: object = None,
    ):
        self.scenario_dir = Path(scenario_dir).expanduser().resolve(strict=True)
        if not self.scenario_dir.is_dir():
            raise ValueError("Scenario directory is not a directory")
        self.sessions_root = Path(sessions_root).expanduser().resolve(strict=False)
        if self.sessions_root.is_symlink():
            raise ValueError("Sessions root must not be a symbolic link")
        self.sessions_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.sessions_root.is_dir():
            raise ValueError("Sessions root is not a directory")
        self.allow_live = bool(allow_live)
        # Explicit empty settings disable inherited values. Never export the
        # private file to process-wide state or concurrently started jobs.
        self.private_config = {k: os.environ[k] for k in PRIVATE_CONFIG_KEYS if k in os.environ}
        self.private_config.update(_load_private_config(private_config))
        try:
            self.git_remote_url = validate_remote_url(git_remote_url)
        except GitServiceError as exc:
            raise ValueError(str(exc)) from exc
        self._git_token = _load_git_token(git_token_file)
        self.git_available = bool(self.allow_live and self.git_remote_url and self._git_token)
        self.provider_factory = provider_factory
        self.sandbox_factory = sandbox_factory
        self.web_ui_dir = (
            Path(web_ui_dir).expanduser().resolve(strict=False)
            if web_ui_dir is not None
            else Path(__file__).resolve().parent / "web_ui"
        )
        self.scenarios = {item.scenario_id: item for item in discover_scenarios(self.scenario_dir)}
        if not self.scenarios:
            raise ValueError("No scenarios were found")
        self.records: dict[str, _SessionRecord] = {}
        self._base_factories: dict[str, ProviderFactory] = {}
        self._load_existing_sessions()

    # ------------------------------------------------------------------
    # Configuration and provider helpers
    # ------------------------------------------------------------------
    def _effective(self, key: str) -> str:
        return self.private_config.get(key, "")

    def _provider_configured(self, provider: str) -> bool:
        if self.provider_factory is not None:
            # Test/in-process injection is deliberately not exposed over HTTP.
            return True
        if provider == "deepseek":
            return bool(self._effective("DEEPSEEK_API_KEY") and self._effective("DEEPSEEK_MODEL"))
        if provider == "school":
            try:
                SchoolProvider(settings=self.private_config)
            except ValueError:
                return False
            return True
        return False

    def _provider_model(self, provider: str) -> str:
        if provider == "deepseek":
            return self._effective("DEEPSEEK_MODEL") or "deepseek-chat"
        if provider == "school":
            return self._effective("SCHOOL_MODEL") if self._provider_configured(provider) else ""
        return ""

    def _factory_for(self, provider: str) -> ProviderFactory:
        if self.provider_factory is not None:
            return self.provider_factory
        base = self._base_factories.get(provider)
        if base is None:
            base = make_provider_factory(provider, None, settings=self.private_config.copy())
            self._base_factories[provider] = base
        return base

    def _secret_values(self) -> list[str]:
        values = {
            self.private_config.get(key, "")
            for key in PRIVATE_CONFIG_KEYS
            if key.endswith(("_KEY", "_TOKEN"))
        }
        values.update(
            os.environ.get(key, "")
            for key in PRIVATE_CONFIG_KEYS
            if key.endswith(("_KEY", "_TOKEN"))
        )
        values.add(self._git_token or "")
        return sorted((value for value in values if len(value) >= 4), key=len, reverse=True)

    def redact_text(self, text: str) -> str:
        if not isinstance(text, str):
            return ""
        for value in self._secret_values():
            text = text.replace(value, "[redacted]")
        return _SECRET_PATTERN.sub("[redacted]", text)

    def redact_object(self, value: object) -> object:
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, list):
            return [self.redact_object(item) for item in value]
        if isinstance(value, dict):
            return {str(key): self.redact_object(item) for key, item in value.items()}
        return value

    def config_payload(self) -> dict:
        providers = [
            {
                "id": provider,
                "label": PROVIDER_LABELS[provider],
                "model": self._provider_model(provider),
                "configured": self._provider_configured(provider),
            }
            for provider in PROVIDER_IDS
        ]
        profiles = [
            {
                "id": scenario.scenario_id,
                "label": scenario.title,
                "description": (
                    f"{scenario.source_name} · {len(scenario.roles)} 个角色 · 保留原始角色提示词"
                ),
                "roles": [
                    {"agent_id": role.agent_id, "role": role.role} for role in scenario.roles
                ],
            }
            for scenario in sorted(self.scenarios.values(), key=lambda item: item.scenario_id)
        ]
        return {
            "allow_live": self.allow_live,
            "git_available": self.git_available,
            "git_remote_url": self.git_remote_url,
            "providers": providers,
            "profiles": profiles,
            "max_batch_steps": MAX_BATCH_STEPS,
            "max_auto_parallel": MAX_AUTO_PARALLEL,
            "default_max_requests": DEFAULT_MAX_REQUESTS,
            "min_max_requests": MIN_MAX_REQUESTS,
            "max_max_requests": MAX_MAX_REQUESTS,
            "default_budget": DEFAULT_MAX_REQUESTS,
            "min_budget": MIN_MAX_REQUESTS,
            "max_budget": MAX_MAX_REQUESTS,
            "budget_limits": {
                "default": DEFAULT_MAX_REQUESTS,
                "min": MIN_MAX_REQUESTS,
                "max": MAX_MAX_REQUESTS,
            },
        }

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def _load_existing_sessions(self) -> None:
        try:
            children = sorted(self.sessions_root.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            raise ValueError("Sessions root could not be listed") from exc
        for child in children:
            if not child.is_dir() or child.is_symlink() or not SESSION_ID_RE.fullmatch(child.name):
                continue
            meta_path = child / "meta.json"
            session_path = child / "session.json"
            if meta_path.is_symlink() or session_path.is_symlink():
                continue
            try:
                meta = parse_json(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if (
                not isinstance(meta, dict)
                or meta.get("id") != child.name
                or meta.get("profile") not in self.scenarios
                or meta.get("provider") not in PROVIDER_IDS
            ):
                continue
            try:
                if not session_path.is_file():
                    continue
            except OSError:
                continue
            self.records[child.name] = _SessionRecord(child, meta)

    def _write_meta(self, record: _SessionRecord) -> None:
        record.meta["updated_at"] = _now()
        text = json.dumps(record.meta, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        _atomic_write(record.meta_path, text.encode("utf-8"))

    @staticmethod
    def _workbench_branch(session_id: str) -> str:
        return validate_branch(f"workbench/{session_id}")

    def _persisted_git_target(self, state: dict, session_id: str) -> tuple[str, str] | None:
        """Authorize only this session's host-configured remote and branch."""
        if not self.git_available:
            return None
        config = state.get("config")
        if not isinstance(config, dict) or config.get("git_enabled") is not True:
            return None
        try:
            remote = validate_remote_url(config.get("git_remote_url"))
            branch = validate_branch(config.get("git_branch"))
        except GitServiceError:
            return None
        if remote is None or remote != self.git_remote_url:
            return None
        if branch != self._workbench_branch(session_id):
            return None
        return remote, branch

    def _load_runtime(self, record: _SessionRecord, *, with_factory: bool) -> TeamRuntime:
        provider = str(record.meta["provider"])
        runtime = TeamRuntime.load(
            record.session_path,
            provider_factory=self._factory_for(provider) if with_factory else None,
            allow_live=self.allow_live,
            sandbox_factory=self.sandbox_factory,
        )
        target = self._persisted_git_target(runtime.state, record.id)
        if target is None:
            # A disabled or host-mismatched session must not inherit the web
            # process credential or expose Git tools.
            runtime.git_service = None
            return runtime
        config = runtime.state["config"]
        try:
            runtime.git_service = GitWorkspaceService(
                runtime.service_root / "git",
                remote_url=target[0],
                branch=target[1],
                token=self._git_token,
                allow_env_token=False,
                max_file_bytes=config["git_max_file_bytes"],
                max_files=config["git_max_files"],
                max_total_bytes=config["git_max_total_bytes"],
            )
        except GitServiceError:
            runtime.git_service = None
        return runtime

    def _require_record(self, session_id: str) -> _SessionRecord:
        if not SESSION_ID_RE.fullmatch(session_id or ""):
            raise APIError(404, "session_missing", "会话不存在")
        record = self.records.get(session_id)
        if record is None:
            raise APIError(404, "session_missing", "会话不存在")
        return record

    def _job_snapshot(self, record: _SessionRecord) -> dict:
        with record.job_lock:
            job = copy.deepcopy(record.job)
        result = {
            "status": job.get("status", "idle"),
            "steps_completed": int(job.get("steps_completed", 0)),
            "max_steps": int(job.get("max_steps", 0)),
            "pause_requested": bool(job.get("pause_requested", False)),
            "auto": bool(job.get("auto", False)),
            "mode": str(job.get("mode", "auto" if job.get("auto") else "steps")),
            "max_parallel": int(job.get("max_parallel", 1)),
            "collaborative_mode": bool(job.get("collaborative_mode", False)),
        }
        if job.get("error") is not None:
            result["error"] = copy.deepcopy(job["error"])
        return result

    def _job_status(self, record: _SessionRecord) -> str:
        with record.job_lock:
            return str(record.job.get("status", "idle"))

    def _busy(self, record: _SessionRecord) -> bool:
        return self._job_status(record) == "running"

    def _require_writable(self, record: _SessionRecord) -> None:
        if self._busy(record):
            raise APIError(409, "job_busy", "会话正在执行任务，请等待当前批次结束")
        if not record.lock.acquire(blocking=False):
            raise APIError(409, "job_busy", "会话正在写入，请稍后重试")

    def _release(self, record: _SessionRecord) -> None:
        record.lock.release()

    # ------------------------------------------------------------------
    # Current-task projection
    # ------------------------------------------------------------------
    @staticmethod
    def _current_task_id(state: dict) -> str:
        # The scheduler can clear the active id after finishing a turn.
        for spec in reversed(state["scenario"]["tasks"]):
            task_id = spec["task_id"]
            task = state["tasks"][task_id]
            if task.get("started_at") or task["delivered"] or task["status"] != "pending":
                return task_id
        return state["scenario"]["tasks"][0]["task_id"]

    @staticmethod
    def _following_task(state: dict, current_id: str) -> str | None:
        ids = iter(item["task_id"] for item in state["scenario"]["tasks"])
        for task_id in ids:
            if task_id == current_id:
                return next(ids, None)
        return None

    @classmethod
    def _next_task_conflict(cls, state: dict, current_id: str) -> tuple[str, str] | None:
        task = state["tasks"][current_id]
        if task["status"] != "delivered" or not task["delivered"]:
            return "task_not_delivered", "当前任务尚未交付"
        if state["pending_human"] is not None:
            return "waiting_human", "请先审阅并回复待处理请求"
        if state["active_item"] is not None or state["queue"]:
            return "task_busy", "当前任务仍有进行中的工作"
        budget = state["budget"]
        if (
            budget["exhausted"]
            or budget["requests_used"] >= budget["max_requests"]
            or budget["steps_used"] >= budget["max_steps"]
        ):
            return "budget_exhausted", "会话预算已用尽"
        following = state["tasks"].get(cls._following_task(state, current_id))
        if not following or following["status"] != "pending" or following.get("started_at"):
            return "task_delivered", "没有可开始的下一题"
        return None

    # ------------------------------------------------------------------
    # Session creation and listing
    # ------------------------------------------------------------------
    @staticmethod
    def _task_title(scenario: Scenario, task_id: str, text: str, fallback: str) -> str:
        # Exact course prompts retain their source identity for the evaluator.
        for task in scenario.tasks:
            if task.task_id == task_id and task.text == text:
                return task.title
        return fallback

    def _custom_scenario_text(
        self, scenario: Scenario, task_title: str
    ) -> dict[str, str]:
        roles = scenario.roles
        table = "\n".join(f"| `{role.agent_id}` | {role.role} |" for role in roles)
        sections = "\n\n".join(
            f"## {role.role} ({role.agent_id})\n\n```text\n{role.prompt}\n```" for role in roles
        )
        number_match = re.search(r"scenario_(\d+)", scenario.scenario_id)
        number = number_match.group(1) if number_match else "1"
        safe_title = _one_line(task_title, 120) or "自定义任务"
        # The external Markdown loader uses a single fenced text block. Always
        # write a harmless generated scaffold here; the exact freeform task
        # (including fences and surrounding whitespace) is injected into the
        # persisted state before ``start_task`` below.
        initial_scaffold = "（初始占位任务：用户任务原文在创建会话后写入会话状态。）"
        files = {
            "01_role_initialization.md": (
                f"# {scenario.title}\n\n"
                "The group consists of **4 agents**, with the human participating as the "
                "requester.\n\n"
                f"| Agent ID | Role |\n|---|---|\n{table}\n\n{sections}\n"
            ),
        }
        for index, task in enumerate(scenario.tasks, 1):
            title = safe_title if index == 1 else "占位任务"
            prompt = initial_scaffold if index == 1 else f"等待用户开始任务 {index}。"
            files[f"{index + 1:02d}_task_{index}.md"] = (
                f"# Scenario {number}, Task {task.task_id}: {title}\n\n```text\n{prompt}\n```\n"
            )
        return files

    def _memory_source_record(self, value: object, profile: str) -> _SessionRecord | None:
        if value is None:
            return None
        if not isinstance(value, str) or not SESSION_ID_RE.fullmatch(value):
            raise APIError(
                400,
                "invalid_memory_source_session_id",
                "memory_source_session_id 必须是已有会话 id",
            )
        record = self.records.get(value)
        if record is None:
            raise APIError(404, "memory_source_missing", "记忆来源会话不存在")
        if record.meta.get("profile") != profile:
            raise APIError(
                400,
                "memory_source_profile_mismatch",
                "只能复用同一团队模板会话中的已验证记忆",
            )
        return record

    def create_session(self, body: object) -> dict:
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        profile = body.get("profile")
        provider = body.get("provider")
        if not isinstance(profile, str) or profile not in self.scenarios:
            raise APIError(400, "unknown_profile", "未知的角色场景")
        if provider not in PROVIDER_IDS:
            raise APIError(400, "unknown_provider", "未知的模型提供方")
        raw_task = body.get("task")
        if not isinstance(raw_task, str) or not raw_task.strip():
            raise APIError(400, "invalid_task", "任务不能为空")
        if len(raw_task) > MAX_TASK_CHARS:
            raise APIError(400, "invalid_task", "任务内容过长")
        max_requests = body.get("max_requests", DEFAULT_MAX_REQUESTS)
        max_requests = _positive_int(max_requests, "max_requests")
        if not MIN_MAX_REQUESTS <= max_requests <= MAX_MAX_REQUESTS:
            raise APIError(
                400,
                "invalid_max_requests",
                f"max_requests 必须在 {MIN_MAX_REQUESTS} 到 {MAX_MAX_REQUESTS} 之间",
            )
        title_value = body.get("title")
        if title_value is not None and not isinstance(title_value, str):
            raise APIError(400, "invalid_title", "标题必须是文本")
        title = _one_line(title_value or raw_task, MAX_TITLE_CHARS) or "新会话"
        reviewers = body.get("reviewers", [])
        if not peer_review.valid_reviewers(
            reviewers, [role.agent_id for role in self.scenarios[profile].roles]
        ):
            raise APIError(400, "invalid_reviewers", "请选择不同的审稿人，负责人不能审核自己的稿件")
        rules = body.get("review_rules", {})
        task_ids = {task.task_id for task in self.scenarios[profile].tasks}
        if not review_rules.valid(rules, task_ids, reviewers):
            raise APIError(400, "invalid_review_rules", "请检查审稿人、任务编号和交付文件要求")
        if reviewers and max_requests < len(reviewers) + 2:
            raise APIError(400, "review_budget", "请为送审、每位审稿人和最终交付各预留一次请求")
        require_approval = body.get("require_execution_approval", False)
        if not isinstance(require_approval, bool):
            raise APIError(
                400,
                "invalid_require_execution_approval",
                "require_execution_approval 必须是布尔值",
            )
        enable_git = body.get("enable_git", False)
        if not isinstance(enable_git, bool):
            raise APIError(400, "invalid_enable_git", "enable_git 必须是布尔值")
        enable_web = body.get("enable_web", False)
        if not isinstance(enable_web, bool):
            raise APIError(400, "invalid_enable_web", "enable_web 必须是布尔值")
        enable_html_slides = body.get("enable_html_slides", False)
        if not isinstance(enable_html_slides, bool):
            raise APIError(
                400,
                "invalid_enable_html_slides",
                "enable_html_slides 必须是布尔值",
            )
        if enable_git and not self.git_available:
            raise APIError(
                400,
                "git_unavailable",
                "宿主尚未配置可用的 Git 远端与凭据",
            )
        if self.allow_live and not self._provider_configured(provider):
            raise APIError(400, "provider_not_configured", "模型、网关或凭据配置无效，请检查宿主配置")
        memory_source = self._memory_source_record(body.get("memory_source_session_id"), profile)
        source_locked = False
        if memory_source is not None:
            if not memory_source.lock.acquire(blocking=False):
                raise APIError(409, "job_busy", "记忆来源会话正在写入，请稍后重试")
            source_locked = True
        try:
            scenario = self.scenarios[profile]
            session_id = uuid.uuid4().hex
            git_branch = self._workbench_branch(session_id) if enable_git else "main"
            session_dir = self.sessions_root / session_id
            try:
                session_dir.mkdir(mode=0o700)
            except OSError as exc:
                raise APIError(500, "storage_error", "无法创建会话目录") from exc
            try:
                scenario_root = session_dir / "scenario"
                scenario_dir = scenario_root / scenario.scenario_id
                scenario_dir.mkdir(parents=True, mode=0o700)
                scaffold = self._custom_scenario_text(scenario, title)
                for filename, text in scaffold.items():
                    _atomic_write(scenario_dir / filename, text.encode("utf-8"))
                # The generated files have safe local names and preserve the declared order.
                tasks = [name for name in scaffold if name != "01_role_initialization.md"]
                manifest = {"name": "Workbench", "scenarios": {scenario.scenario_id: tasks}}
                _atomic_write(
                    scenario_root / EVALUATION_SUITE_FILENAME,
                    json.dumps(manifest).encode("utf-8"),
                )
                runtime = TeamRuntime.create(
                    session_dir / "session.json",
                    scenario_root,
                    scenario.scenario_id,
                    provider_name=provider,
                    allow_live=self.allow_live,
                    sandbox_factory=self.sandbox_factory,
                    require_execution_approval=require_approval,
                    reviewers=reviewers,
                    review_rules=rules,
                    max_requests=max_requests,
                    max_steps=max(DEFAULT_MAX_STEPS, max_requests * 3),
                    max_output_tokens=WEB_INITIAL_OUTPUT_TOKENS,
                    timeout=30,
                    max_history_messages=128,
                    allow_web=enable_web,
                    web_dns_mode=WEB_DNS_MODE,
                    web_max_requests=WEB_MAX_REQUESTS,
                    web_timeout=WEB_TIMEOUT_SECONDS,
                    allow_git=enable_git,
                    git_remote_url=self.git_remote_url if enable_git else None,
                    git_branch=git_branch,
                    allow_html_tasks=["1"] if enable_html_slides else [],
                )
                task_title = self._task_title(scenario, "1", raw_task, title)
                runtime.state["scenario"]["tasks"][0].update(text=raw_task, title=task_title)
                runtime.state["tasks"]["1"]["title"] = task_title
                # Preserve the complete inventory for strict evaluation of partial runs.
                # Only start_task places each newly started prompt in role histories.
                if raw_task == scenario.tasks[0].text:
                    for index, spec in enumerate(scenario.tasks[1:], 1):
                        runtime.state["scenario"]["tasks"][index].update(
                            text=spec.text, title=spec.title
                        )
                        runtime.state["tasks"][spec.task_id]["title"] = spec.title
                if self.provider_factory is None and self._provider_configured(provider):
                    model = self._provider_model(provider)
                    if self.redact_text(model) != model:
                        raise APIError(400, "invalid_model", "模型名称配置无效")
                    runtime.state["provider"]["model"] = model
                    if provider == "school":
                        checked = SchoolProvider(settings=self.private_config)
                        runtime.state["provider"]["gateway_sha256"] = checked.gateway_sha256
                runtime.start_task("1")
                if memory_source is not None:
                    source_runtime = self._load_runtime(memory_source, with_factory=False)
                    try:
                        reuse_validated_memory(source_runtime, runtime)
                    except TeamError as exc:
                        if exc.code in {"session_busy", "stale_session"}:
                            raise APIError(409, exc.code, "来源会话已变化或忙碌，请刷新后重试") from exc
                        raise
                    except ExperienceError as exc:
                        raise APIError(400, exc.code, str(exc)) from exc
                created_at = str(runtime.state.get("created_at") or _now())
                meta = {
                    "id": session_id,
                    "title": title,
                    "profile": profile,
                    "provider": provider,
                    "created_at": created_at,
                    "revisions": 0,
                }
                record = _SessionRecord(session_dir, meta)
                self._write_meta(record)
                self.records[session_id] = record
            except Exception:
                self.records.pop(session_id, None)
                try:
                    if session_dir.is_dir() and not session_dir.is_symlink():
                        shutil.rmtree(session_dir)
                except OSError:
                    pass
                raise
        finally:
            if source_locked and memory_source is not None:
                memory_source.lock.release()
        return self.snapshot(record, "group")

    def list_sessions(self) -> dict:
        sessions: list[dict] = []
        for record in sorted(
            self.records.values(),
            key=lambda item: str(item.meta.get("created_at", "")),
            reverse=True,
        ):
            try:
                runtime = self._load_runtime(record, with_factory=False)
                state = runtime.state
                summary = runtime.summary()
                current_task_id = self._current_task_id(state)
                task = state["tasks"].get(current_task_id) or {}
                status = str(task.get("status", "pending"))
                if self._busy(record):
                    status = "running"
                elif state.get("pending_human") is not None:
                    status = "waiting_human"
                elif status == "running" and not state["active_item"] and not state["queue"]:
                    status = "idle"
                sessions.append(
                    {
                        "id": record.id,
                        "title": str(record.meta.get("title", "新会话")),
                        "profile": str(record.meta["profile"]),
                        "provider": str(record.meta["provider"]),
                        "created_at": str(
                            state.get("created_at", record.meta.get("created_at", ""))
                        ),
                        "updated_at": str(state.get("updated_at", "")),
                        "status": status,
                        "requests_used": int(summary["budget"]["requests_used"]),
                        "max_requests": int(summary["budget"]["max_requests"]),
                        "budget_exhausted": bool(summary["budget"].get("exhausted")),
                        "busy": self._busy(record),
                    }
                )
            except (APIError, TeamError, OSError):
                continue
        return {"sessions": sessions}

    # ------------------------------------------------------------------
    # Snapshot and channel/privacy shaping
    # ------------------------------------------------------------------
    @staticmethod
    def _event_turns(events: list[dict]) -> list[str]:
        """Return the UI turn channel active at each event index."""
        turns: list[str] = []
        current = "group"
        for event in events:
            event_type = event.get("type")
            if event_type == "task_started":
                current = "group"
            elif event_type == "ui_chat_turn":
                channel = event.get("channel")
                current = channel if isinstance(channel, str) and channel else "group"
            turns.append(current)
        return turns

    @staticmethod
    def _public_active_item(value: object) -> dict | None:
        if not isinstance(value, dict):
            return None
        allowed = ("recipient", "sender", "kind", "depth", "chain", "task_id")
        return {key: copy.deepcopy(value[key]) for key in allowed if key in value}

    def _hide_private_completions(self, summary: dict, state: dict, selected: str) -> None:
        """Hide task summaries whose latest root completion was a private UI turn."""
        tasks = summary.get("tasks")
        if not isinstance(tasks, dict):
            return
        events = state["event_log"]
        turns = self._event_turns(events)
        latest_finish: dict[str, tuple[str, str]] = {}
        for index, event in enumerate(events):
            if event.get("type") != "finish_task":
                continue
            task_id = event.get("task_id")
            sender = event.get("sender")
            if isinstance(task_id, str) and isinstance(sender, str):
                latest_finish[task_id] = (turns[index], sender)
        for task_id, (turn, sender) in latest_finish.items():
            task = tasks.get(task_id)
            if isinstance(task, dict) and turn != "group" and (selected != turn or sender != turn):
                task["summary"] = None

    def _visible_events(self, state: dict, channel: str) -> list[dict]:
        events = state["event_log"]
        turns = self._event_turns(events)

        def in_turn_scope(index: int, event: dict) -> bool:
            if event.get("type") != "finish_task":
                return True
            turn = turns[index]
            return turn == "group" or (channel == turn and event.get("sender") == turn)

        visible: list[dict] = []
        for index, event in enumerate(events):
            if event.get("type") == "ui_chat_turn" or not in_turn_scope(index, event):
                continue
            if channel == "group":
                if not event.get("private") and (
                    event.get("group") is True or event.get("type") in PUBLIC_MESSAGE_TYPES
                ):
                    visible.append(event)
            elif event.get("sender") == channel or channel in (event.get("recipients") or []):
                visible.append(event)
        return visible

    @staticmethod
    def _message_content(event: dict) -> str | None:
        for key in ("content", "summary", "question"):
            value = event.get(key)
            if isinstance(value, str) and value:
                return value
        return None

    def _messages(self, events: list[dict]) -> list[dict]:
        messages: list[dict] = []
        for event in events:
            content = self._message_content(event)
            if content is None:
                continue
            messages.append(
                {
                    "id": str(event.get("event_id", "")),
                    "sender": str(event.get("sender", "")),
                    "recipients": [str(item) for item in (event.get("recipients") or [])],
                    "type": str(event.get("type", "")),
                    "content": content,
                    "timestamp": str(event.get("timestamp", "")),
                    "private": bool(event.get("private", False)),
                }
            )
        return messages

    def _activity(self, events: list[dict]) -> list[dict]:
        return [
            {
                "id": str(event.get("event_id", "")),
                "agent_id": str(event.get("recipient") or event.get("sender", "")),
                "type": str(event.get("type", "")),
                "status": str(event.get("status", "")),
                "timestamp": str(event.get("timestamp", "")),
            }
            for event in events
        ]

    @staticmethod
    def _pending_payload(pending: dict | None) -> dict | None:
        if not isinstance(pending, dict):
            return None
        preview: object | None = None
        if pending.get("kind") == "approval":
            raw_preview = pending.get("approval_preview")
            if isinstance(raw_preview, dict):
                preview = copy.deepcopy(raw_preview)
            else:
                preview = {"tool": "unknown"}
                resume = pending.get("resume_action")
                call = resume.get("tool_call") if isinstance(resume, dict) else None
                function = call.get("function") if isinstance(call, dict) else None
                name = function.get("name") if isinstance(function, dict) else None
                arguments = function.get("arguments") if isinstance(function, dict) else None
                if isinstance(name, str):
                    preview["tool"] = name
                if isinstance(arguments, str):
                    try:
                        parsed = parse_json(arguments)
                    except ValueError:
                        parsed = None
                    if isinstance(parsed, dict):
                        if name == "execute_python" and isinstance(parsed.get("code"), str):
                            preview["code"] = parsed["code"]
                        else:
                            preview.update({str(key): value for key, value in parsed.items()})
        return {
            "request_id": str(pending.get("request_id", "")),
            "agent_id": str(pending.get("agent_id", "")),
            "kind": str(pending.get("kind", "")),
            "question": str(pending.get("question", "")),
            "preview": preview,
            "execution_claimed": bool(pending.get("execution_claimed_at")),
        }

    def _public_files(self, runtime: TeamRuntime, agent_id: str) -> list[dict]:
        workspace = runtime.workspaces.get(agent_id)
        if workspace is None:
            return []
        return [
            {
                "agent_id": agent_id,
                "path": item["path"],
                "size_bytes": item["size_bytes"],
            }
            for item in self._workspace_files(workspace)
        ]

    def snapshot(self, record: _SessionRecord, channel: str | None = None) -> dict:
        job_before = self._job_snapshot(record)
        try:
            runtime = self._load_runtime(record, with_factory=False)
        except (TeamError, WorkspaceError, ScenarioError) as exc:
            raise APIError(500, "invalid_state", "会话状态无法读取") from exc
        job = self._job_snapshot(record)
        if job != job_before:
            # A worker may have saved a step between the first job read and the
            # state read. Reload once so a completed job cannot be paired with
            # the pre-step snapshot.
            try:
                runtime = self._load_runtime(record, with_factory=False)
            except (TeamError, WorkspaceError, ScenarioError) as exc:
                raise APIError(500, "invalid_state", "会话状态无法读取") from exc
        state = runtime.state
        selected = (channel or "group").strip()
        if selected.lower() == "group":
            selected = "group"
        elif selected not in state["agents"]:
            raise APIError(400, "unknown_channel", "未知的频道")
        events = self._visible_events(state, selected)
        pending = state.get("pending_human")
        pending_payload = None
        if (
            selected != "group"
            and isinstance(pending, dict)
            and pending.get("agent_id") == selected
        ):
            pending_payload = self._pending_payload(pending)
        files = [] if selected == "group" else self._public_files(runtime, selected)
        roles = []
        for scenario_role in state["scenario"]["roles"]:
            agent_id = str(scenario_role["agent_id"])
            agent = state["agents"][agent_id]
            roles.append(
                {
                    "agent_id": agent_id,
                    "role": agent["role"],
                    "status": agent["status"],
                    "turns": agent["turns"],
                }
            )
        summary = runtime.summary()
        # Provider diagnostics may quote a private conversation. Only expose
        # their status code here and leave the original in the local session.
        for entry in [summary, *summary["tasks"].values()]:
            key = "last_error" if entry is summary else "error"
            error = entry.get(key)
            if isinstance(error, dict):
                entry[key] = {"code": error.get("code")}
        # Human review notes are not channel messages. Keep the verdict only.
        for review in summary["acceptance"].values():
            review.pop("evidence", None)
            review.pop("reason", None)
        summary["artifacts"] = {
            key: item
            for key, item in summary["artifacts"].items()
            if selected == item["owner"] or selected in item["recipients"]
        }
        summary["exports"] = [
            item for item in summary["exports"] if item.get("agent_id") == selected
        ]
        summary["active_item"] = self._public_active_item(summary.get("active_item"))
        self._hide_private_completions(summary, state, selected)
        pending_matches = isinstance(pending, dict) and pending.get("agent_id") == selected
        if selected == "group" or not pending_matches:
            summary["pending_human"] = None
        approval_required = bool(state["config"].get("require_execution_approval", True))
        git_target = None
        if runtime.git_service is not None:
            target = self._persisted_git_target(state, record.id)
            if target is not None:
                git_target = {"remote_url": target[0], "branch": target[1]}
        activity_events = events
        if selected == "group":
            visible_ids = {event["event_id"] for event in events}
            collaboration = {
                "delegation",
                "wave_attempt",
                "subtask_completed",
                "subtask_returned",
                "parent_continuation",
            }
            activity_events = [
                event
                for event, turn in zip(
                    state["event_log"], self._event_turns(state["event_log"]), strict=True
                )
                if event["event_id"] in visible_ids
                or (turn == "group" and event["type"] in collaboration)
            ]
        current_task_id = self._current_task_id(state)
        can_start_next_task = (
            job.get("status") != "running"
            and self._next_task_conflict(state, current_task_id) is None
        )
        payload = {
            "id": record.id,
            "title": str(record.meta.get("title", "新会话")),
            "profile": str(record.meta["profile"]),
            "provider": str(record.meta["provider"]),
            "model": state["provider"].get("model")
            or self._provider_model(str(record.meta["provider"])),
            "summary": summary,
            "current_task_id": current_task_id,
            "can_start_next_task": can_start_next_task,
            "can_retry_output_limit": (
                job.get("status") != "running"
                and self._output_limit_recovery(runtime)["status"] == "ready"
            ),
            "execution_policy": {
                "require_execution_approval": approval_required,
                "sandbox_read_only": not approval_required,
                "sandbox_network": "none",
                "automatic_routine_python": not approval_required,
            },
            "git_target": git_target,
            "busy": job.get("status") == "running",
            "job": job,
            "roles": roles,
            "channel": selected,
            "messages": self._messages(events),
            "activity": self._activity(activity_events),
            "pending": pending_payload,
            "files": files,
        }
        return self.redact_object(payload)  # type: ignore[return-value]

    # ------------------------------------------------------------------
    # Message, revision and reply operations
    # ------------------------------------------------------------------
    def _archive_revision(self, record: _SessionRecord, runtime: TeamRuntime) -> str:
        archive_dir = record.session_dir / "archive"
        if archive_dir.is_symlink():
            raise APIError(500, "storage_error", "修订归档目录不可用")
        archive_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        revision = int(record.meta.get("revisions", 0)) + 1
        name = f"revision-{revision:04d}.json"
        target = archive_dir / name
        if target.exists() or target.is_symlink():
            raise APIError(500, "storage_error", "修订归档已存在")
        text = json.dumps(runtime.state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        _atomic_write(target, text.encode("utf-8"))
        record.meta["revisions"] = revision
        return f"archive/{name}"

    def _enqueue_human_followup(
        self,
        runtime: TeamRuntime,
        *,
        text: str,
        target: str,
        source_event_id: str,
        revision: bool,
        channel: str,
    ) -> None:
        state = runtime.state
        if state.get("active_item") is not None or state.get("queue"):
            return
        task_id = self._current_task_id(state)
        item = {
            "recipient": target,
            "sender": "human",
            "task": text,
            "task_id": task_id,
            "kind": "revision" if revision else "task",
            "depth": 0,
            "chain": [target],
            "parent": "human",
            "created_at": _now(),
            "source_event": source_event_id,
        }
        state["queue"].append(item)
        state["active_task_id"] = task_id
        task = state["tasks"].get(task_id)
        if task is not None and task.get("status") != "running":
            task["status"] = "running"
            task["finished_at"] = None
        runtime._event(
            "ui_chat_turn",
            sender="runtime",
            recipients=[],
            status="queued",
            channel=channel,
            private=True,
        )
        runtime._save()

    @staticmethod
    def _check_interruption(state: dict) -> None:
        task = state["tasks"][ChatApplication._current_task_id(state)]
        if (task.get("error") or {}).get("code") == "interrupted_batch":
            raise APIError(409, "interrupted_batch", INTERRUPTED_BATCH_MESSAGE)

    def send_message(self, record: _SessionRecord, body: object) -> dict:
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        raw_recipient = body.get("recipient")
        raw_text = body.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise APIError(400, "invalid_message", "消息不能为空")
        text = raw_text.strip()
        if len(text) > MAX_MESSAGE_CHARS:
            raise APIError(400, "invalid_message", "消息内容过长")
        self._require_writable(record)
        try:
            runtime = self._load_runtime(record, with_factory=False)
            state = runtime.state
            role_ids = [str(role["agent_id"]) for role in state["scenario"]["roles"]]
            if not isinstance(raw_recipient, str):
                raise APIError(400, "invalid_recipient", "收件人必须是 group 或角色 id")
            recipient = raw_recipient.strip()
            if recipient.casefold() in {"group", "all", "everyone", "*"}:
                channel = "group"
                runtime_recipient: str | None = None
            elif recipient in state["agents"]:
                channel = recipient
                runtime_recipient = recipient
            else:
                raise APIError(400, "invalid_recipient", "未知的收件人")
            if state.get("pending_human") is not None:
                raise APIError(409, "waiting_human", "请先审阅并回复待处理请求")
            self._check_interruption(state)
            budget = state["budget"]
            if (
                budget.get("exhausted")
                or budget["requests_used"] >= budget["max_requests"]
                or budget["steps_used"] >= budget["max_steps"]
            ):
                raise APIError(409, "budget_exhausted", "会话预算已用尽，不能继续发送")
            task_id = self._current_task_id(state)
            task = state["tasks"].get(task_id)
            if not isinstance(task, dict):
                raise APIError(500, "invalid_state", "会话缺少当前任务")
            if task["status"] == "failed" and self._retry_context_available(state, task_id, task):
                # A private correction belongs to the failed delegation. Reuse
                # its parent and siblings instead of starting a new root turn.
                item = task["retry_item"]
                if channel != "group" and channel != item["recipient"]:
                    raise APIError(409, "retry_channel_mismatch", "请在失败角色的频道提供补充说明")
                if state["acceptance"][task_id]["verdict"] != "unreviewed":
                    raise APIError(409, "task_reviewed", "已审阅任务不能自动重试")
                runtime.send_human_message(text, runtime_recipient)
                if not item["depth"]:
                    runtime._event(
                        "ui_chat_turn",
                        sender="runtime",
                        recipients=[],
                        status="queued",
                        channel=channel,
                        private=True,
                    )
                runtime.retry_task(task_id, "Retry the saved assignment after human clarification.")
                self._write_meta(record)
                return self.snapshot(record, channel)
            previous_delivered = bool(task.get("delivered")) or task.get("status") == "delivered"
            archive_name = None
            if previous_delivered:
                archive_name = self._archive_revision(record, runtime)
                task["status"] = "running"
                task["delivered"] = False
                task["human_acceptance"] = "unverified"
                task["summary"] = None
                task["finished_at"] = None
                task["error"] = None
                state["acceptance"][task_id] = {
                    "verdict": "unreviewed",
                    "evidence": None,
                    "reason": None,
                    "reviewed_at": None,
                }
                state["active_task_id"] = task_id
                revision = int(record.meta["revisions"])
                recipients = role_ids if channel == "group" else [channel]
                runtime._event(
                    "session_revision",
                    sender="human",
                    recipients=recipients,
                    status="reopened",
                    task_id=task_id,
                    revision=revision,
                    previous_delivered=True,
                    archive=archive_name,
                    group=channel == "group",
                    private=channel != "group",
                )
                runtime._save()
            sent = runtime.send_human_message(text, runtime_recipient)
            leader = str(state["scenario"]["roles"][0]["agent_id"])
            target = leader if channel == "group" else channel
            self._enqueue_human_followup(
                runtime,
                text=text,
                target=target,
                source_event_id=str(sent["event_id"]),
                revision=previous_delivered,
                channel=channel,
            )
            self._write_meta(record)
            return self.snapshot(record, channel)
        finally:
            self._release(record)

    def start_next_task(self, record: _SessionRecord, body: object) -> dict:
        """Start the next declared task only after the current one was delivered.

        The supplied text is stored byte-for-byte (including Markdown fences and
        surrounding whitespace); only the display title is normalized.  A stale
        expected id or a repeated request is rejected before any state or meta
        write, and the session lock makes the check/start sequence atomic.
        """
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        raw_text = body.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise APIError(400, "invalid_task", "任务不能为空")
        if len(raw_text) > MAX_TASK_CHARS:
            raise APIError(400, "invalid_task", "任务内容过长")
        expected_task_id = body.get("expected_task_id")
        if not isinstance(expected_task_id, str) or not expected_task_id.strip():
            raise APIError(400, "invalid_expected_task_id", "缺少当前任务 id")
        expected_task_id = expected_task_id.strip()
        enable_html_slides = body.get("enable_html_slides", False)
        if not isinstance(enable_html_slides, bool):
            raise APIError(
                400,
                "invalid_enable_html_slides",
                "enable_html_slides 必须是布尔值",
            )
        if not record.lock.acquire(blocking=False):
            raise APIError(409, "job_busy", "会话正在写入，请稍后重试")
        try:
            if self._busy(record):
                raise APIError(409, "job_busy", "会话正在执行任务，请等待当前批次结束")
            runtime = self._load_runtime(record, with_factory=False)
            state = runtime.state
            current_task_id = self._current_task_id(state)
            if expected_task_id != current_task_id:
                raise APIError(
                    409,
                    "stale_task",
                    "当前任务已变化，请刷新后重试",
                )
            conflict = self._next_task_conflict(state, current_task_id)
            if conflict is not None:
                raise APIError(409, *conflict)
            next_task_id = self._following_task(state, current_task_id)
            if next_task_id is None:
                raise APIError(409, "task_delivered", "没有可开始的下一题")
            next_task = state["tasks"][next_task_id]
            scenario_task = next(
                s for s in state["scenario"]["tasks"] if s["task_id"] == next_task_id
            )
            title = self._task_title(
                self.scenarios[record.meta["profile"]],
                next_task_id,
                raw_text,
                _one_line(raw_text, MAX_TITLE_CHARS),
            )
            scenario_task["text"] = raw_text
            scenario_task["title"] = title
            next_task["title"] = title
            html_tasks = state["config"]["html_tasks"]
            if enable_html_slides:
                if next_task_id not in html_tasks:
                    # Persist this task’s grant in the same atomic save as the start.
                    html_tasks.append(next_task_id)
            elif next_task_id in html_tasks:
                # A pre-granted placeholder must not survive an explicit opt-out;
                # keep every other task grant and its order unchanged.
                html_tasks.remove(next_task_id)
            runtime.start_task(next_task_id)
            return self.snapshot(record, "group")
        finally:
            self._release(record)

    def reply(self, record: _SessionRecord, body: object) -> dict:
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        request_id = body.get("request_id")
        if not isinstance(request_id, str) or not request_id.strip():
            raise APIError(400, "invalid_request_id", "缺少待处理请求 id")
        text = body.get("text", "")
        if text is None:
            text = ""
        if not isinstance(text, str):
            raise APIError(400, "invalid_reply", "回复必须是文本")
        decision = body.get("decision")
        if decision is not None and decision not in ("approve", "reject"):
            raise APIError(400, "invalid_decision", "decision 只能是 approve 或 reject")
        self._require_writable(record)
        try:
            runtime = self._load_runtime(record, with_factory=True)
            pending = runtime.state.get("pending_human")
            if isinstance(pending, dict) and pending.get("kind") == "approval":
                if decision not in ("approve", "reject"):
                    raise APIError(400, "invalid_decision", "审批请求必须选择批准或拒绝")
                if decision == "approve" and not self.allow_live:
                    raise APIError(409, "live_not_allowed", "当前服务未启用执行审批")
            elif (
                isinstance(pending, dict)
                and pending.get("kind") == "question"
                and decision is not None
            ):
                raise APIError(400, "invalid_decision", "问题回复不使用审批选项")
            try:
                runtime.reply(
                    request_id.strip(),
                    text,
                    approve=True if decision == "approve" else None,
                    reject=True if decision == "reject" else None,
                )
            except TeamError as exc:
                raise APIError(self._status_for_code(exc.code), exc.code, str(exc)) from exc
            except (WorkspaceError, ProviderError) as exc:
                raise APIError(409, getattr(exc, "code", "reply_failed"), "回复处理失败") from exc
            self._settle_budget(runtime)
            self._write_meta(record)
            agent_id = pending.get("agent_id") if isinstance(pending, dict) else None
            channel = (
                agent_id
                if isinstance(agent_id, str) and agent_id in runtime.state["agents"]
                else "group"
            )
            return self.snapshot(record, channel)
        finally:
            self._release(record)

    # ------------------------------------------------------------------
    # Explicit, audited budget increases
    # ------------------------------------------------------------------
    @staticmethod
    def _valid_retry_item(state: dict, item: object, task_id: str) -> bool:
        if not isinstance(item, dict):
            return False
        if item.get("recipient") not in state["agents"]:
            return False
        if item.get("task_id") != task_id:
            return False
        chain = item.get("chain")
        if not isinstance(chain, list) or not all(
            isinstance(role, str) and role in state["agents"] for role in chain
        ):
            return False
        depth = item.get("depth")
        return isinstance(depth, int) and not isinstance(depth, bool) and depth >= 0

    def _retry_context_available(self, state: dict, task_id: str, task: dict) -> bool:
        """Resume only the original saved work item, not an inferred root task."""
        return self._valid_retry_item(state, task.get("retry_item"), task_id)

    def raise_budget(self, record: _SessionRecord, body: object) -> dict:
        """Explicitly raise one session budget while preserving cumulative usage."""
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        target = body.get("max_requests")
        if target is None:
            target = body.get("new_max_requests")
        if target is None:
            raise APIError(400, "invalid_max_requests", "缺少新的 max_requests")
        target = _positive_int(target, "max_requests")
        if target > MAX_MAX_REQUESTS:
            raise APIError(
                400,
                "invalid_max_requests",
                f"max_requests 不能超过 {MAX_MAX_REQUESTS}",
            )
        self._require_writable(record)
        try:
            runtime = self._load_runtime(record, with_factory=False)
            state = runtime.state
            budget = state["budget"]
            current = int(budget["max_requests"])
            used = int(budget["requests_used"])
            old_steps = int(budget["max_steps"])
            used_steps = int(budget["steps_used"])
            if target <= current:
                raise APIError(
                    409,
                    "budget_not_increased",
                    f"新预算必须高于当前上限 {current}",
                )
            if target < used:
                raise APIError(
                    400,
                    "invalid_max_requests",
                    f"新预算不能低于已用请求数 {used}",
                )
            new_steps = max(
                old_steps,
                DEFAULT_MAX_STEPS,
                target * 3,
                used_steps + max(1, target - used),
            )
            budget["max_requests"] = target
            budget["max_steps"] = new_steps
            budget["exhausted"] = False
            budget["exhausted_reason"] = None

            task_id = self._current_task_id(state)
            task = state["tasks"].get(task_id)
            if not isinstance(task, dict):
                task = None
            acceptance = state["acceptance"].get(task_id, {})
            verdict = acceptance.get("verdict") if isinstance(acceptance, dict) else None
            task_error = task.get("error") if isinstance(task, dict) else None
            budget_error = isinstance(task_error, dict) and task_error.get("code") in {
                "budget_exhausted",
                "request_budget",
                "step_budget",
            }
            # A failed attempt can consume the final request with untouched
            # siblings still queued. A normal limit stop, in contrast, may
            # retain a retry_item from an earlier, already completed retry.
            failed_step = bool(
                task
                and isinstance(task_error, dict)
                and not budget_error
                and (
                    task["status"] == "budget_exhausted"
                    or (task["status"] == "failed" and (used >= current or used_steps >= old_steps))
                )
            )
            needs_retry = bool(
                task
                and not task.get("delivered")
                and task.get("status") != "delivered"
                and (task.get("status") == "budget_exhausted" or budget_error or failed_step)
            )
            queue_pending = bool(state.get("queue"))
            active_pending = state.get("active_item") is not None
            human_pending = state.get("pending_human") is not None
            error_code = task_error.get("code") if isinstance(task_error, dict) else None
            truncated = error_code == "provider_output_limit"
            retry_cap = (
                WEB_AUTO_OUTPUT_CAPS.get(state["config"]["requested_output_tokens"])
                if truncated
                else None
            )
            blocked = error_code == "interrupted_batch" or (truncated and retry_cap is None)
            can_retry = bool(
                needs_retry
                and failed_step
                and not blocked
                and not active_pending
                and not human_pending
                and verdict in {None, "unreviewed"}
                and self._retry_context_available(state, task_id, task)
            )
            if needs_retry and task is not None:
                if can_retry or blocked:
                    task["status"] = "failed"
                elif not failed_step and (active_pending or queue_pending):
                    task["status"] = "running"
                    task["error"] = None
                else:
                    task["status"] = "failed"
                    task["error"] = {
                        "code": "retry_context_unavailable",
                        "message": (
                            "预算已提高，但未找到可安全恢复的失败上下文；"
                            "请新建会话或在角色频道发送新的说明后继续。"
                        ),
                    }

            event = runtime._event(
                "budget_increased",
                sender="human",
                recipients=[],
                status="raised",
                task_id=task_id,
                old_max_requests=current,
                new_max_requests=target,
                old_max_steps=old_steps,
                new_max_steps=new_steps,
                requests_used=used,
                steps_used=used_steps,
                requeued=can_retry,
                reason="explicit_raise",
            )
            if can_retry:
                # retry_task saves once with both the raised limit and the
                # failed work at the front of the original queue.
                try:
                    runtime.retry_task(
                        task_id,
                        "Explicit budget raise requeues the saved retry context.",
                        max_output_tokens=retry_cap,
                    )
                except TeamError as exc:
                    raise APIError(
                        self._status_for_code(getattr(exc, "code", None)),
                        getattr(exc, "code", "retry_unavailable"),
                        str(exc),
                    ) from exc
            else:
                runtime._save()

            if can_retry:
                notice = (
                    f"预算上限已从 {current} 提高到 {target}；"
                    "已恢复保存的失败上下文并重新排队，累计用量保持不变。"
                )
            elif blocked:
                notice = (
                    self._output_limit_message(runtime) if truncated else INTERRUPTED_BATCH_MESSAGE
                )
            elif human_pending:
                notice = f"预算上限已从 {current} 提高到 {target}；当前待处理回复保持不变。"
            elif (queue_pending or active_pending) and not failed_step:
                notice = (
                    f"预算上限已从 {current} 提高到 {target}；"
                    "已保留进行中的工作，累计用量保持不变。"
                )
            elif needs_retry:
                notice = (
                    f"预算上限已从 {current} 提高到 {target}；"
                    "未找到可安全恢复的失败上下文，请新建会话或发送新的说明后继续。"
                )
            else:
                notice = (
                    f"预算上限已从 {current} 提高到 {target}；"
                    "累计用量保持不变，可以继续发送消息或运行。"
                )
            snapshot = self.snapshot(record, "group")
            snapshot["budget"] = copy.deepcopy(runtime.state["budget"])
            snapshot["budget_change"] = {
                "old_max_requests": current,
                "new_max_requests": target,
                "old_max_steps": old_steps,
                "new_max_steps": new_steps,
                "requests_used": used,
                "steps_used": used_steps,
                "requeued": can_retry,
                "event_id": str(event.get("event_id", "")),
                "message": notice,
            }
            snapshot["message"] = notice
            return snapshot
        finally:
            self._release(record)

    def increase_budget(self, record: _SessionRecord, body: object) -> dict:
        """Compatibility alias for the explicit budget operation."""
        return self.raise_budget(record, body)

    # ------------------------------------------------------------------
    # Bounded async jobs
    # ------------------------------------------------------------------
    @staticmethod
    def _status_for_code(code: str | None) -> int:
        if code in {"session_missing", "unknown_agent", "unknown_request"}:
            return 404
        if code in {
            "already_answered",
            "approval_in_progress",
            "session_busy",
            "stale_session",
            "waiting_human",
            "budget_exhausted",
            "budget_not_increased",
            "retry_context_unavailable",
            "task_busy",
            "live_not_allowed",
            "provider_unavailable",
            "provider_output_limit",
            "task_active",
            "job_busy",
        }:
            return 409
        return 400

    @staticmethod
    def _output_limit_task_id(state: dict, preferred: str | None = None) -> str | None:
        tasks = state.get("tasks")
        if not isinstance(tasks, dict):
            return None
        candidates: list[str] = []
        for value in (
            preferred,
            state.get("active_task_id"),
            ChatApplication._current_task_id(state),
        ):
            if isinstance(value, str) and value in tasks and value not in candidates:
                candidates.append(value)
        for value in tasks:
            if isinstance(value, str) and value not in candidates:
                candidates.append(value)
        for task_id in candidates:
            task = tasks.get(task_id)
            if not isinstance(task, dict) or task.get("delivered"):
                continue
            error = task.get("error")
            if isinstance(error, dict) and error.get("code") == "provider_output_limit":
                return task_id
        return None

    @staticmethod
    def _output_limit_message(runtime: TeamRuntime) -> str:
        cap = runtime.state["config"].get("requested_output_tokens")
        cap_text = str(cap) if isinstance(cap, int) and not isinstance(cap, bool) else "当前"
        return (
            f"模型输出达到单次输出上限（{cap_text} tokens），自动恢复已停止；"
            "工作进度与累计用量已保留，请新建会话或缩短单次输出后重试。"
        )

    def _output_limit_recovery(self, runtime: TeamRuntime, *, task_id: str | None = None) -> dict:
        """Check whether a saved truncated turn can resume without mutating it."""
        state = runtime.state
        if state.get("pending_human") is not None:
            return {"status": "blocked", "reason": "pending_human"}
        if state.get("active_item") is not None:
            return {"status": "blocked", "reason": "active_item"}
        budget = state["budget"]
        remaining_requests = max(0, int(budget["max_requests"]) - int(budget["requests_used"]))
        remaining_steps = max(0, int(budget["max_steps"]) - int(budget["steps_used"]))
        if budget.get("exhausted") or remaining_requests <= 0 or remaining_steps <= 0:
            return {"status": "blocked", "reason": "budget"}
        selected = self._output_limit_task_id(state, task_id)
        if selected is None:
            return {"status": "not_applicable"}
        task = state["tasks"][selected]
        if task.get("status") != "failed":
            return {"status": "not_applicable"}
        acceptance = state["acceptance"].get(selected)
        verdict = acceptance.get("verdict") if isinstance(acceptance, dict) else None
        if verdict != "unreviewed":
            return {"status": "blocked", "reason": "reviewed"}
        current = state["config"].get("requested_output_tokens")
        if not isinstance(current, int) or isinstance(current, bool):
            return {"status": "unrecoverable"}
        next_cap = WEB_AUTO_OUTPUT_CAPS.get(current)
        if next_cap is None:
            return {"status": "unrecoverable"}
        # Use only the exact saved work item; retry_task must never infer a new one.
        if not runtime._valid_retry_item(task.get("retry_item"), selected):
            return {"status": "unrecoverable"}
        return {"status": "ready", "task_id": selected, "old_cap": current, "new_cap": next_cap}

    def _auto_recover_output_limit(
        self, runtime: TeamRuntime, *, task_id: str | None = None
    ) -> dict:
        """Resume one saved truncated turn in auto mode, with bounded cap growth."""
        plan = self._output_limit_recovery(runtime, task_id=task_id)
        if plan["status"] != "ready":
            return plan
        try:
            result = runtime.retry_task(
                plan["task_id"],
                AUTO_OUTPUT_RETRY_REASON,
                max_output_tokens=plan["new_cap"],
                automatic=True,
            )
        except TeamError as exc:
            code = getattr(exc, "code", None)
            if code in {"waiting_human", "task_active", "budget_exhausted"}:
                return {"status": "blocked", "reason": code}
            return {"status": "unrecoverable"}
        return {**plan, "status": "retried", "result": result}

    @staticmethod
    def _settle_budget(runtime: TeamRuntime) -> bool:
        """Preserve unfinished work when the last allowed request or step completes."""
        state = runtime.state
        budget = state["budget"]
        if budget["exhausted"]:
            return True
        if budget["requests_used"] >= budget["max_requests"]:
            reason = "request_budget"
        elif budget["steps_used"] >= budget["max_steps"]:
            reason = "step_budget"
        else:
            return False
        task = state["tasks"].get(state["active_task_id"])
        if (
            state["pending_human"] is None
            and (state["active_item"] or state["queue"])
            and task
            and task["status"] not in {"failed", "delivered"}
        ):
            runtime._exhaust_budget(reason, resumable=True)
        return True

    def _check_provider(self, record: _SessionRecord, runtime: TeamRuntime) -> None:
        saved = runtime.state["provider"]
        if record.meta["provider"] != saved["name"]:
            raise APIError(409, "provider_mismatch", "会话与运行配置的模型提供方不一致，已停止调用")

        if (
            self.provider_factory is None
            and saved.get("model")
            and self._provider_model(saved["name"]) != saved["model"]
        ):
            raise APIError(
                409, "provider_mismatch", "模型与已保存的会话不一致，请恢复原模型或新建会话"
            )

        if self.provider_factory is None and saved.get("gateway_sha256"):
            try:
                checked = SchoolProvider(settings=self.private_config)
            except ValueError as exc:
                raise APIError(409, "provider_not_configured", "学校网关配置无效") from exc
            if checked.gateway_sha256 != saved["gateway_sha256"]:
                raise APIError(
                    409, "provider_mismatch", "网关配置已变化，请恢复原配置或新建会话"
                )

    def start_run(self, record: _SessionRecord, body: object) -> dict:
        if not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        auto = body.get("auto", False)
        if not isinstance(auto, bool):
            raise APIError(400, "invalid_auto", "auto 必须是布尔值")
        steps = 1
        if not auto:
            steps = body.get("steps", 1)
            steps = _positive_int(steps, "steps")
            if not 1 <= steps <= MAX_BATCH_STEPS:
                raise APIError(
                    400,
                    "invalid_steps",
                    f"steps 必须在 1 到 {MAX_BATCH_STEPS} 之间",
                )
        if not self.allow_live:
            raise APIError(409, "live_not_allowed", "当前服务未启用模型执行")
        provider = str(record.meta["provider"])
        if not self._provider_configured(provider):
            raise APIError(409, "provider_not_configured", "模型、网关或凭据配置无效，请检查宿主配置")
        if not record.lock.acquire(blocking=False):
            raise APIError(409, "job_busy", "会话正在执行任务")
        try:
            with record.job_lock:
                if record.job.get("status") == "running":
                    raise APIError(409, "job_busy", "会话已有运行中的任务")
            try:
                runtime = self._load_runtime(record, with_factory=False)
            except (TeamError, WorkspaceError, ScenarioError) as exc:
                raise APIError(409, "invalid_state", "会话状态无法读取") from exc
            self._check_provider(record, runtime)
            state = runtime.state
            self._check_interruption(state)
            if state["pending_human"] is not None:
                raise APIError(409, "waiting_human", "请先审阅并回复待处理请求")
            if self._settle_budget(runtime):
                raise APIError(409, "budget_exhausted", "会话预算已用尽，请先显式提高预算")
            budget = state["budget"]
            quota = min(
                budget["max_requests"] - budget["requests_used"],
                budget["max_steps"] - budget["steps_used"],
            )
            with record.job_lock:
                record.job = {
                    "status": "running",
                    "steps_completed": 0,
                    "max_steps": quota if auto else min(steps, quota),
                    "pause_requested": False,
                    "auto": auto,
                    "mode": "auto" if auto else "steps",
                    "max_parallel": MAX_AUTO_PARALLEL if auto else 1,
                    "collaborative_mode": True,
                }
        finally:
            record.lock.release()
        thread = threading.Thread(
            target=self._run_worker,
            args=(record, steps, auto),
            name=f"chat-job-{record.id[:8]}",
            daemon=True,
        )
        record.thread = thread
        thread.start()
        return {"job": self._job_snapshot(record)}

    @staticmethod
    def _job_error_payload(runtime: TeamRuntime, status: str) -> dict:
        last_error = runtime.state.get("last_error")
        code = "job_failed"
        if isinstance(last_error, dict) and isinstance(last_error.get("code"), str):
            code = last_error["code"]
        if code == "interrupted_batch":
            return {"code": code, "message": INTERRUPTED_BATCH_MESSAGE}
        budget = runtime.state["budget"]
        if (
            status == "budget_exhausted"
            or budget.get("exhausted")
            or budget["requests_used"] >= budget["max_requests"]
            or budget["steps_used"] >= budget["max_steps"]
        ):
            code = "budget_exhausted"
        if budget.get("exhausted_reason") == "review_budget":
            needed = len(runtime.state["config"]["reviewers"]) + 2
            return {
                "code": "budget_exhausted",
                "reason": "review_budget",
                "message": f"剩余额度不足以完成复核和交付，至少需要 {needed} 个回合，已保留进度。",
            }
        if code == "provider_output_limit":
            return {
                "code": code,
                "message": ChatApplication._output_limit_message(runtime),
            }
        return {
            "code": code,
            "message": (
                "调用预算已用尽，可提高预算继续"
                if code == "budget_exhausted"
                else "运行失败，请查看角色频道状态"
            ),
        }

    def _run_worker(self, record: _SessionRecord, steps: int, auto: bool = False) -> None:
        final_status = "done"
        error_payload: dict | None = None
        try:
            with record.lock:
                runtime = self._load_runtime(record, with_factory=True)
                self._check_provider(record, runtime)
                # Web chat opts in to generic collaboration guidance; the CLI
                # runtime keeps its original step-only behavior and prompts.
                runtime.collaborative_mode = True
                if auto:
                    final_status, error_payload = self._run_auto_worker(record, runtime)
                else:
                    final_status, error_payload = self._run_step_worker(record, runtime, steps)
                with record.job_lock:
                    if (
                        record.job.get("pause_requested")
                        and final_status == "done"
                        and (runtime.state["active_item"] or runtime.state["queue"])
                    ):
                        final_status = "paused"
        except (APIError, TeamError, WorkspaceError, ScenarioError, ProviderError) as exc:
            final_status = "error"
            error_payload = {
                "code": str(getattr(exc, "code", "job_failed")),
                "message": "会话执行失败，请检查配置或预算",
            }
        except Exception:  # noqa: BLE001 - job boundary keeps unexpected text private
            final_status = "error"
            error_payload = {"code": "internal_error", "message": "会话执行失败"}
        finally:
            with record.job_lock:
                record.job["status"] = final_status
                record.job["pause_requested"] = False
                if error_payload is not None:
                    record.job["error"] = error_payload
                else:
                    record.job.pop("error", None)

    def _run_step_worker(
        self, record: _SessionRecord, runtime: TeamRuntime, steps: int
    ) -> tuple[str, dict | None]:
        initial_steps = runtime.state["budget"]["steps_used"]
        for _ in range(steps):
            with record.job_lock:
                if bool(record.job.get("pause_requested")):
                    return "paused", None
            status = runtime.step()["status"]
            with record.job_lock:
                record.job["steps_completed"] = (
                    runtime.state["budget"]["steps_used"] - initial_steps
                )
            if status == "waiting_human":
                return "paused", None
            if status in _FINISHED_STEP_STATUSES:
                return "done", None
            if status in _FAILED_STEP_STATUSES:
                return "error", self._job_error_payload(runtime, status)
            if self._settle_budget(runtime):
                return "error", self._job_error_payload(runtime, "budget_exhausted")
        return "done", None

    def _run_auto_worker(
        self, record: _SessionRecord, runtime: TeamRuntime
    ) -> tuple[str, dict | None]:
        with record.job_lock:
            if bool(record.job.get("pause_requested")):
                return "paused", None
        recovery = self._auto_recover_output_limit(runtime)
        if recovery["status"] == "unrecoverable":
            return "error", {
                "code": "provider_output_limit",
                "message": self._output_limit_message(runtime),
            }
        while True:
            with record.job_lock:
                if bool(record.job.get("pause_requested")):
                    return "paused", None
                completed = int(record.job.get("steps_completed", 0))
                job_limit = int(record.job.get("max_steps", 0))
            budget = runtime.state["budget"]
            remaining_job = max(0, job_limit - completed)
            remaining_requests = max(0, int(budget["max_requests"]) - int(budget["requests_used"]))
            remaining_steps = max(0, int(budget["max_steps"]) - int(budget["steps_used"]))
            quota = min(
                MAX_AUTO_PARALLEL,
                remaining_job,
                remaining_requests,
                remaining_steps,
            )
            if quota <= 0:
                if self._settle_budget(runtime):
                    return "error", self._job_error_payload(runtime, "budget_exhausted")
                return "done", None
            # Siblings can consume budget even if an earlier failure prevents
            # applying their replies. Count all reserved steps in that wave.
            prior_steps = budget["steps_used"]
            outcomes = runtime.step_wave(max_parallel=quota)
            with record.job_lock:
                record.job["steps_completed"] = completed + budget["steps_used"] - prior_steps
            outcomes = [item for item in outcomes if isinstance(item, dict)]
            if not outcomes:
                return "done", None
            terminal_status: str | None = None
            for outcome in outcomes:
                status = str(outcome.get("status", ""))
                if status not in NONTERMINAL_STEP_STATUSES:
                    terminal_status = status
                    break
            if terminal_status is None:
                if self._settle_budget(runtime):
                    return "error", self._job_error_payload(runtime, "budget_exhausted")
                continue
            if terminal_status == "waiting_human":
                return "paused", None
            if terminal_status in _FAILED_STEP_STATUSES:
                with record.job_lock:
                    if bool(record.job.get("pause_requested")):
                        return "paused", None
                if terminal_status == "failed":
                    recovery = self._auto_recover_output_limit(runtime)
                    if recovery["status"] == "retried":
                        continue
                    if recovery["status"] == "unrecoverable":
                        return "error", {
                            "code": "provider_output_limit",
                            "message": self._output_limit_message(runtime),
                        }
                return "error", self._job_error_payload(runtime, terminal_status)
            return "done", None

    def stop_run(self, record: _SessionRecord, body: object | None = None) -> dict:
        if body is not None and not isinstance(body, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        with record.job_lock:
            if record.job.get("status") != "running":
                raise APIError(409, "job_not_running", "没有运行中的任务")
            record.job["pause_requested"] = True
        return {"job": self._job_snapshot(record)}

    # ------------------------------------------------------------------
    # Workspace file access
    # ------------------------------------------------------------------
    @staticmethod
    def _file_relative_path(raw_path: object) -> PurePosixPath:
        if not isinstance(raw_path, str) or not raw_path:
            raise APIError(400, "invalid_path", "路径不能为空")
        if "\x00" in raw_path or "\\" in raw_path:
            raise APIError(400, "invalid_path", "路径包含不支持字符")
        path = PurePosixPath(raw_path)
        if path.is_absolute() or raw_path.startswith("/") or re.match(r"[A-Za-z]:", raw_path):
            raise APIError(400, "absolute_path", "不允许绝对路径")
        parts = raw_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise APIError(400, "path_escape", "不允许路径穿越")
        if any(part.startswith(".") for part in parts):
            raise APIError(400, "hidden_path", "不允许隐藏文件")
        if path.parts != tuple(parts):
            raise APIError(400, "invalid_path", "路径不是规范相对路径")
        if path.suffix.lower() not in PUBLIC_FILE_SUFFIXES:
            raise APIError(400, "invalid_suffix", "仅允许 .md/.txt/.py/.html 文件")
        return path

    def _file_path(self, workspace: object, relative: PurePosixPath) -> Path:
        agent_dir = Path(workspace.agent_dir)  # type: ignore[attr-defined]
        current = agent_dir
        for part in relative.parts:
            current = current / part
            try:
                if current.is_symlink():
                    raise APIError(400, "symlink_escape", "不允许符号链接")
            except OSError as exc:
                raise APIError(400, "invalid_path", "路径无法读取") from exc
        try:
            resolved = current.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise APIError(400, "invalid_path", "路径无法解析") from exc
        if not resolved.is_relative_to(agent_dir):
            raise APIError(400, "path_escape", "路径超出角色工作区")
        try:
            if not resolved.is_file():
                raise APIError(404, "not_found", "文件不存在")
        except OSError as exc:
            raise APIError(404, "not_found", "文件不存在") from exc
        return resolved

    def _workspace_files(self, workspace: object) -> list[dict]:
        agent_dir = Path(workspace.agent_dir)  # type: ignore[attr-defined]
        found: list[dict] = []

        def walk(directory: Path, prefix: tuple[str, ...]) -> None:
            try:
                entries = sorted(os.scandir(directory), key=lambda item: item.name)
            except OSError:
                return
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        walk(Path(entry.path), (*prefix, entry.name))
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if Path(entry.name).suffix.lower() not in PUBLIC_FILE_SUFFIXES:
                        continue
                    found.append(
                        {
                            "path": "/".join((*prefix, entry.name)),
                            "size_bytes": int(entry.stat(follow_symlinks=False).st_size),
                        }
                    )
                except OSError:
                    continue

        walk(agent_dir, ())
        found.sort(key=lambda item: item["path"])
        return found

    @staticmethod
    def _file_open_error(exc: OSError) -> APIError:
        if exc.errno == errno.ELOOP:
            return APIError(400, "symlink_escape", "不允许符号链接")
        return APIError(404, "not_found", "文件无法读取")

    @staticmethod
    def _read_file_beneath(root: Path, relative: PurePosixPath, max_bytes: int) -> bytes:
        """Read one regular file without following any path-component symlink."""
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        directory = getattr(os, "O_DIRECTORY", 0)
        if not nofollow or os.open not in os.supports_dir_fd:
            current = root
            for part in relative.parts:
                current = current / part
                try:
                    if current.is_symlink():
                        raise APIError(400, "symlink_escape", "不允许符号链接")
                except OSError as exc:
                    raise APIError(400, "invalid_path", "路径无法读取") from exc
            try:
                resolved = current.resolve(strict=False)
            except (OSError, RuntimeError) as exc:
                raise APIError(400, "invalid_path", "路径无法解析") from exc
            if not resolved.is_relative_to(root):
                raise APIError(400, "path_escape", "路径超出角色工作区")
            try:
                if not resolved.is_file():
                    raise APIError(404, "not_found", "文件不存在")
                with resolved.open("rb") as handle:
                    return handle.read(max_bytes + 1)
            except OSError as exc:
                raise APIError(404, "not_found", "文件无法读取") from exc

        base_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | nofollow
        directory_flags = base_flags | directory
        try:
            directory_fd = os.open(root, directory_flags)
        except OSError as exc:
            raise ChatApplication._file_open_error(exc) from exc
        try:
            for part in relative.parts[:-1]:
                try:
                    next_fd = os.open(part, directory_flags, dir_fd=directory_fd)
                except OSError as exc:
                    raise ChatApplication._file_open_error(exc) from exc
                os.close(directory_fd)
                directory_fd = next_fd
            file_flags = base_flags | getattr(os, "O_NONBLOCK", 0)
            try:
                file_fd = os.open(relative.parts[-1], file_flags, dir_fd=directory_fd)
            except OSError as exc:
                raise ChatApplication._file_open_error(exc) from exc
        finally:
            os.close(directory_fd)
        try:
            if not stat.S_ISREG(os.fstat(file_fd).st_mode):
                raise APIError(404, "not_found", "文件不存在")
            with os.fdopen(file_fd, "rb") as handle:
                file_fd = -1
                return handle.read(max_bytes + 1)
        finally:
            if file_fd >= 0:
                os.close(file_fd)

    @staticmethod
    def _registered_html_exports(runtime: TeamRuntime, agent_id: str, path: str) -> list[dict]:
        # TeamRuntime.load validated descriptor identities, sizes and hashes.
        allowed_tasks = runtime.state["config"]["html_tasks"]
        return [
            entry
            for entry in runtime.state["exports"]
            if entry["agent_id"] == agent_id
            and entry["path"] == path
            and entry["task_id"] in allowed_tasks
        ]

    def read_file(self, record: _SessionRecord, query: dict[str, list[str]]) -> dict:
        agent_id = (query.get("agent_id") or [""])[0]
        raw_path = (query.get("path") or [""])[0]
        if not isinstance(agent_id, str) or not agent_id:
            raise APIError(400, "invalid_agent", "缺少 agent_id")
        runtime = self._load_runtime(record, with_factory=False)
        workspace = runtime.workspaces.get(agent_id)
        if workspace is None:
            raise APIError(404, "unknown_agent", "未知角色")
        relative = self._file_relative_path(raw_path)
        self._file_path(workspace, relative)
        agent_dir = Path(workspace.agent_dir)  # type: ignore[attr-defined]
        download_requested = (query.get("download") or ["0"])[0] in {
            "1",
            "true",
            "yes",
        }
        descriptors: list[dict] = []
        if download_requested and relative.suffix.lower() == ".html":
            descriptors = self._registered_html_exports(runtime, agent_id, relative.as_posix())
        if descriptors:
            data = self._read_file_beneath(agent_dir, relative, slides.DEFAULT_MAX_OUTPUT_BYTES)
            if len(data) > slides.DEFAULT_MAX_OUTPUT_BYTES:
                raise APIError(
                    409,
                    "export_too_large",
                    "HTML 导出文件超过允许大小",
                )
            digest = hashlib.sha256(data).hexdigest()
            if not any(
                entry["size_bytes"] == len(data) and entry["sha256"] == digest
                for entry in descriptors
            ):
                raise APIError(
                    409,
                    "export_changed",
                    "HTML 导出文件已更改或与登记信息不一致",
                )
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise APIError(400, "not_text", "文件不是 UTF-8 文本") from exc
            if self.redact_text(content) != content:
                raise APIError(
                    409,
                    "export_redacted",
                    "HTML 导出包含敏感内容，请重新生成后下载",
                )
            result = {
                "agent_id": agent_id,
                "path": relative.as_posix(),
                "content": content,
                "truncated": False,
            }
            return self.redact_object(result)  # type: ignore[return-value]

        data = self._read_file_beneath(agent_dir, relative, MAX_FILE_BYTES)
        truncated = len(data) > MAX_FILE_BYTES
        try:
            # The preview boundary can fall inside a valid multibyte character.
            decoder = codecs.getincrementaldecoder("utf-8")()
            content = decoder.decode(data[:MAX_FILE_BYTES], final=not truncated)
        except UnicodeDecodeError as exc:
            raise APIError(400, "not_text", "文件不是 UTF-8 文本") from exc
        result = {
            "agent_id": agent_id,
            "path": relative.as_posix(),
            "content": content,
            "truncated": truncated,
        }
        return self.redact_object(result)  # type: ignore[return-value]


class _ChatHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], app: ChatApplication):
        self.app = app
        super().__init__(address, _ChatHandler)


class _ChatHandler(BaseHTTPRequestHandler):
    server: _ChatHTTPServer
    server_version = "nlp-chat"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    # ------------------------------------------------------------------
    # Response helpers
    # ------------------------------------------------------------------
    def _headers(
        self,
        status: int,
        content_type: str,
        length: int,
        *,
        policy: str = CONTENT_SECURITY_POLICY,
        **extra: str,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", policy)
        for key, value in extra.items():
            self.send_header(key.replace("_", "-"), value)
        self.end_headers()

    def _json(self, status: int, payload: object) -> None:
        safe = self.server.app.redact_object(payload)
        data = json.dumps(safe, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(data))
        if self.command != "HEAD":
            self.wfile.write(data)

    def _error(self, status: int, code: str, message: str) -> None:
        self._json(
            status,
            {"error": {"code": code, "message": self.server.app.redact_text(message)}},
        )

    def _api_error(self, exc: APIError) -> None:
        self._error(exc.status, exc.code, exc.message)

    def _request_host(self) -> str:
        return self.headers.get("Host", "")

    def _guard_request(self) -> bool:
        host = self._request_host()
        if not _host_header_is_local(host):
            self._error(403, "invalid_host", "仅允许本机访问")
            return False
        origin = self.headers.get("Origin")
        if origin is not None and not _origin_is_same(host, origin):
            self._error(403, "invalid_origin", "跨站请求被拒绝")
            return False
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site is not None and fetch_site.lower() not in {
            "same-origin",
            "none",
        }:
            self._error(403, "invalid_origin", "跨站请求被拒绝")
            return False
        return True

    @staticmethod
    def _content_type(name: str) -> str:
        return {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".md": "text/plain; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".png": "image/png",
        }.get(PurePosixPath(name).suffix, "application/octet-stream")

    # ------------------------------------------------------------------
    # HTTP methods
    # ------------------------------------------------------------------
    def do_GET(self) -> None:
        try:
            if not self._guard_request():
                return
            parsed = urlsplit(self.path)
            path = parsed.path
            if path == "/api/config":
                self._json(200, self.server.app.config_payload())
                return
            if path == "/api/sessions":
                self._json(200, self.server.app.list_sessions())
                return
            match = re.fullmatch(r"/api/sessions/([0-9a-f]{32})", path)
            if match:
                record = self.server.app._require_record(match.group(1))
                query = parse_qs(parsed.query, keep_blank_values=True)
                channel = (query.get("channel") or ["group"])[0]
                self._json(200, self.server.app.snapshot(record, channel))
                return
            match = re.fullmatch(r"/api/sessions/([0-9a-f]{32})/file", path)
            if match:
                record = self.server.app._require_record(match.group(1))
                query = parse_qs(parsed.query, keep_blank_values=True)
                result = self.server.app.read_file(record, query)
                if (query.get("download") or ["0"])[0] in {"1", "true", "yes"}:
                    data = str(result["content"]).encode("utf-8")
                    filename = _safe_filename(PurePosixPath(result["path"]).name)
                    self._headers(
                        200,
                        "text/plain; charset=utf-8",
                        len(data),
                        Content_Disposition=f'attachment; filename="{filename}"',
                    )
                    if self.command != "HEAD":
                        self.wfile.write(data)
                    return
                self._json(200, result)
                return
            if path in STATIC_PAGES:
                name = STATIC_PAGES[path]
                data = self._read_static_file(self.server.app.web_ui_dir, name)
                if name == "midtest.html":
                    data = _archive_session_links(data, self.server.app.records)
                self._asset(data, self._content_type(name))
                return
            if path.startswith("/midtest/artifacts/"):
                name = path.removeprefix("/midtest/artifacts/")
                raw = parse_qs(parsed.query).get("raw") == ["1"]
                self._serve_midtest_artifact(name, raw=raw)
                return
            self._error(404, "not_found", "接口或文件不存在")
        except APIError as exc:
            self._api_error(exc)
        except TeamError as exc:
            self._error(
                self.server.app._status_for_code(getattr(exc, "code", None)),
                getattr(exc, "code", "team_error"),
                str(exc),
            )
        except (WorkspaceError, ScenarioError) as exc:
            self._error(400, getattr(exc, "code", "workspace_error"), str(exc))
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:  # noqa: BLE001 - HTTP boundary never leaks exception text
            self._error(500, "internal_error", "服务器内部错误")

    @staticmethod
    def _read_static_file(root: Path, name: str) -> bytes:
        missing = APIError(404, "not_found", "静态文件不存在")
        if root.is_symlink():
            raise missing
        target = root / name
        try:
            if target.is_symlink() or not target.is_file():
                raise missing
            resolved = target.resolve(strict=False)
            if not resolved.is_relative_to(root.resolve(strict=False)):
                raise missing
            if resolved.stat().st_size > MAX_STATIC_BYTES:
                raise missing
            return resolved.read_bytes()
        except OSError as exc:
            raise missing from exc

    def _asset(self, data: bytes, content_type: str, **headers: str) -> None:
        self._headers(200, content_type, len(data), **headers)
        if self.command != "HEAD":
            self.wfile.write(data)

    def _serve_midtest_artifact(self, name: str, *, raw: bool) -> None:
        if name not in MIDTEST_ARCHIVE_FILES:
            raise APIError(404, "not_found", "中期测试产物不存在")
        archive = self.server.app.web_ui_dir / "midtest_artifacts"
        source_path = MIDTEST_ARCHIVE_FILES[name]
        if source_path is not None and not (archive / name).is_file():
            # An editable checkout uses the original files. The wheel bundles
            # the same files under their archive names.
            data = self._read_static_file(Path(__file__).resolve().parents[2], source_path)
        else:
            data = self._read_static_file(archive, name)
        if name.endswith(".md"):
            if raw:
                self._asset(
                    data,
                    self._content_type(name),
                    Content_Disposition=f'attachment; filename="{name}"',
                )
                return
            page = _archive_session_links(
                self._midtest_markdown_page(name, data), self.server.app.records
            )
            self._asset(page, self._content_type("page.html"))
            return
        if name.endswith(".html") and not raw:
            style = f"<style>{RESPONSIVE_SLIDE_STYLE}</style>".encode()
            data = data.replace(b"</head>", style + b"</head>", 1)
        policy = MIDTEST_DECK_POLICY if name.endswith(".html") else CONTENT_SECURITY_POLICY
        self._asset(data, self._content_type(name), policy=policy)

    @staticmethod
    def _midtest_markdown_page(name: str, data: bytes) -> bytes:
        markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
        env = {}
        blocks = markdown.parse(data.decode("utf-8"), env)
        # Repository documents link to siblings under their original names.
        # Resolve only listed sources and leave raw downloads byte-for-byte intact.
        if source := MIDTEST_ARCHIVE_FILES.get(name):
            directory = PurePosixPath(source).parent
            aliases = {path: key for key, path in MIDTEST_ARCHIVE_FILES.items() if path}
            for block in blocks:
                for token in block.children or []:
                    if token.type != "link_open":
                        continue
                    url = urlsplit(token.attrGet("href") or "")
                    if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                        continue
                    if alias := aliases.get(str(directory / url.path)):
                        target = url._replace(path=f"/midtest/artifacts/{alias}")
                        token.attrSet("href", target.geturl())
        body = markdown.renderer.render(blocks, markdown.options, env)
        filename = escape(name)
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{filename} · Mid-test results</title>
  <link rel="stylesheet" href="/midtest.css">
</head>
<body>
  <main class="archive-document">
    <nav aria-label="Artifact navigation">
      <a href="/midtest">Back to mid-test results
        <span lang="zh-CN" class="ui-translation">返回中期结果</span></a>
      <a href="{filename}?raw=1" download>Download Markdown
        <span lang="zh-CN" class="ui-translation">下载原文件</span></a>
    </nav>
    <article>{body}</article>
  </main>
</body>
</html>
""".encode()

    def do_POST(self) -> None:
        try:
            if not self._guard_request():
                return
            parsed = urlsplit(self.path)
            path = parsed.path
            body = self._read_json_body()
            if path == "/api/sessions":
                self._json(200, self.server.app.create_session(body))
                return
            match = re.fullmatch(
                r"/api/sessions/([0-9a-f]{32})/(message|run|reply|stop|budget|next-task)",
                path,
            )
            if match is None:
                self._error(404, "not_found", "接口不存在")
                return
            record = self.server.app._require_record(match.group(1))
            action = match.group(2)
            if action == "message":
                self._json(200, self.server.app.send_message(record, body))
                return
            if action == "next-task":
                self._json(200, self.server.app.start_next_task(record, body))
                return
            if action == "run":
                self._json(200, self.server.app.start_run(record, body))
                return
            if action == "reply":
                self._json(200, self.server.app.reply(record, body))
                return
            if action == "budget":
                self._json(200, self.server.app.raise_budget(record, body))
                return
            self._json(200, self.server.app.stop_run(record, body))
        except APIError as exc:
            self._api_error(exc)
        except TeamError as exc:
            self._error(
                self.server.app._status_for_code(getattr(exc, "code", None)),
                getattr(exc, "code", "team_error"),
                str(exc),
            )
        except (WorkspaceError, ScenarioError) as exc:
            self._error(400, getattr(exc, "code", "workspace_error"), str(exc))
        except ProviderError:
            self._error(502, "provider_error", "模型调用失败，未返回任何凭据或原始错误")
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:  # noqa: BLE001 - HTTP boundary never leaks exception text
            self._error(500, "internal_error", "服务器内部错误")

    def do_OPTIONS(self) -> None:
        if self._guard_request():
            self._error(405, "method_not_allowed", "不支持的方法")

    def do_PUT(self) -> None:
        if self._guard_request():
            self._error(405, "method_not_allowed", "不支持的方法")

    def do_DELETE(self) -> None:
        if self._guard_request():
            self._error(405, "method_not_allowed", "不支持的方法")

    def _read_json_body(self) -> object:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self.close_connection = True
            raise APIError(411, "length_required", "缺少请求长度")
        try:
            length = int(raw_length)
        except (TypeError, ValueError) as exc:
            raise APIError(400, "invalid_length", "请求长度无效") from exc
        if length < 0:
            raise APIError(400, "invalid_length", "请求长度无效")
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            raise APIError(413, "payload_too_large", "请求体超过 64 KiB")
        data = self.rfile.read(length)
        if len(data) != length:
            raise APIError(400, "invalid_body", "请求体不完整")
        try:
            value = parse_json(data.decode("utf-8"))
        except ValueError as exc:
            raise APIError(400, "invalid_json", "请求体不是有效 JSON") from exc
        if not isinstance(value, dict):
            raise APIError(400, "invalid_body", "请求体必须是 JSON 对象")
        return value


def make_server(
    scenario_dir: str | Path,
    sessions_root: str | Path,
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    allow_live: bool = False,
    private_config: object = None,
    provider_factory: ProviderFactory | None = None,
    sandbox_factory: Callable[[object], object] | None = None,
    web_ui_dir: str | Path | None = None,
    git_remote_url: str | None = None,
    git_token_file: object = None,
) -> ThreadingHTTPServer:
    """Create an independent loopback server; ``port=0`` binds an ephemeral port."""
    bind_host = _loopback_host(host)
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise ValueError("port must be an integer from 0 to 65535")
    app = ChatApplication(
        scenario_dir,
        sessions_root,
        allow_live=allow_live,
        private_config=private_config,
        provider_factory=provider_factory,
        sandbox_factory=sandbox_factory,
        web_ui_dir=web_ui_dir,
        git_remote_url=git_remote_url,
        git_token_file=git_token_file,
    )
    return _ChatHTTPServer((bind_host, port), app)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nlp-chat",
        description=f"{APP_NAME}: local standard-library team chat server",
    )
    parser.add_argument("--scenario-dir", required=True)
    parser.add_argument("--sessions-root", default="runs/web-chat")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--private-config", default=None)
    parser.add_argument(
        "--git-remote-url",
        default=None,
        help="Fixed HTTPS github.com/<owner>/<repo>.git remote (no credentials)",
    )
    parser.add_argument(
        "--git-token-file",
        default=None,
        help="Private JSON containing NLP_GITHUB_TOKEN (never printed or persisted)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        server = make_server(
            args.scenario_dir,
            args.sessions_root,
            host=args.host,
            port=args.port,
            allow_live=bool(args.allow_live),
            private_config=args.private_config,
            git_remote_url=args.git_remote_url,
            git_token_file=args.git_token_file,
        )
    except (TypeError, ValueError, OSError) as exc:
        print(f"nlp-chat: {exc}")
        return 2
    print(f"{APP_NAME} listening on http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
