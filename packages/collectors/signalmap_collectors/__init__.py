"""Secondary-signal collectors for SignalMap."""

from .bridge import observation_to_event, store_observation
from .collection_runner import collect_target
from .correlation import SignalCluster, correlate_observations
from .evidence import EntityLink, InferredClaim, ObservedClaim, PublicEvent
from .github import GitHubBaseline, GitHubCollector
from .jobs import (
    CareersCollector,
    JobBaseline,
    parse_greenhouse_jobs,
    parse_lever_jobs,
    reconcile_job_observations,
)
from .models import RawObservation
from .pipeline import RunResult, SourceBatch, SourceRecord, run_adapter
from .policy import CollectionPolicy
from .rdap import RdapCollector, parse_rdap_domain
from .targets import CompanyTarget, load_targets
from .timeline import build_timeline

__all__ = [
    "CareersCollector",
    "CollectionPolicy",
    "CompanyTarget",
    "EntityLink",
    "GitHubBaseline",
    "GitHubCollector",
    "InferredClaim",
    "JobBaseline",
    "ObservedClaim",
    "PublicEvent",
    "RawObservation",
    "RdapCollector",
    "RunResult",
    "SignalCluster",
    "SourceBatch",
    "SourceRecord",
    "build_timeline",
    "collect_target",
    "correlate_observations",
    "load_targets",
    "observation_to_event",
    "parse_greenhouse_jobs",
    "parse_lever_jobs",
    "parse_rdap_domain",
    "reconcile_job_observations",
    "run_adapter",
    "store_observation",
]
