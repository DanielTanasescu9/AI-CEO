"""Runtime configuration. All secrets remain in environment variables."""
from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    database_url: str
    allow_signup: bool
    cookie_secure: bool
    allowed_provider_hosts: frozenset[str]
    local_model_base_url: str
    poll_seconds: float
    bootstrap_token: str = ""
    artifact_root: str | None = None
    trusted_local_model_hosts: frozenset[str] = frozenset()
    deployment_mode: str = 'development'
    trusted_hosts: frozenset[str] = frozenset()
    security_scan_max_inflight: int = 2

    def validate_deployment(self):
        """Explicit production opt-in fails closed before binding any HTTP route."""
        if type(self.security_scan_max_inflight) is not int or not 1 <= self.security_scan_max_inflight <= 8:
            raise ValueError('AI_CEO_SECURITY_SCAN_MAX_INFLIGHT must be an integer from 1 to 8')
        if self.deployment_mode not in ('development','production'):
            raise ValueError('AI_CEO_DEPLOYMENT_MODE must be development or production')
        if self.deployment_mode != 'production':
            return
        if not self.cookie_secure:
            raise ValueError('Production requires AI_CEO_COOKIE_SECURE=1 and HTTPS at the ingress')
        if self.allow_signup and len(self.bootstrap_token) < 32:
            raise ValueError('Production first-owner signup requires a 32+ character bootstrap secret')
        if not self.trusted_hosts or any(not host or '*' in host or '/' in host or ':' in host
                                         or any(ch.isspace() for ch in host) for host in self.trusted_hosts):
            raise ValueError('Production requires explicit AI_CEO_TRUSTED_HOSTS without wildcard/port')

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("AI_CEO_DATABASE_URL", "sqlite:///./data/ai_ceo.db"),
            allow_signup=os.getenv("AI_CEO_ALLOW_SIGNUP", "1") == "1",
            cookie_secure=os.getenv("AI_CEO_COOKIE_SECURE", "0") == "1",
            allowed_provider_hosts=frozenset(h.strip().lower() for h in os.getenv(
                "AI_CEO_ALLOWED_PROVIDER_HOSTS", "api.openai.com,api.groq.com,openrouter.ai"
            ).split(",") if h.strip()),
            local_model_base_url=os.getenv("AI_CEO_LOCAL_MODEL_BASE_URL", "http://127.0.0.1:8080/v1"),
            poll_seconds=float(os.getenv("AI_CEO_WORKER_POLL_SECONDS", "2")),
            deployment_mode=os.getenv("AI_CEO_DEPLOYMENT_MODE", "development").lower(),
            trusted_hosts=frozenset(host.strip().lower() for host in os.getenv('AI_CEO_TRUSTED_HOSTS','').split(',') if host.strip()),
            security_scan_max_inflight=int(os.getenv("AI_CEO_SECURITY_SCAN_MAX_INFLIGHT", "2")),
            bootstrap_token=os.getenv("AI_CEO_BOOTSTRAP_TOKEN", ""),
            artifact_root=os.getenv("AI_CEO_ARTIFACT_ROOT"),
            trusted_local_model_hosts=frozenset(h.strip().lower() for h in os.getenv("AI_CEO_TRUSTED_LOCAL_MODEL_HOSTS", "").split(",") if h.strip()),
        )
