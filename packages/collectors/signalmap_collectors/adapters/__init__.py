"""Broad public record adapters."""

from .automotive import (
    CertificateTransparencyAdapter,
    FccExperimentalGrantsAdapter,
    FccGlobalGrantsAdapter,
    NhtsaMakeRegistry,
    NhtsaModelsAdapter,
    WebsiteRegistrationAdapter,
)
from .clinical_trials import ClinicalTrialsGovAdapter
from .public_records import (
    AcccAcquisitionsLiveAdapter,
    AcquisitionRegisterAdapter,
    AusTenderRssAdapter,
    CertificateLogAdapter,
    CompaniesHouseLiveAdapter,
    CompanyRegisterAdapter,
    FederalRegisterAdapter,
    NswPlanningLiveAdapter,
    PlanningApplicationAdapter,
    ProcurementOpportunityAdapter,
    SavedRecordsAdapter,
    SecFilingAdapter,
)

__all__ = [
    "AcccAcquisitionsLiveAdapter",
    "AcquisitionRegisterAdapter",
    "AusTenderRssAdapter",
    "CertificateLogAdapter",
    "CertificateTransparencyAdapter",
    "ClinicalTrialsGovAdapter",
    "CompaniesHouseLiveAdapter",
    "CompanyRegisterAdapter",
    "FccExperimentalGrantsAdapter",
    "FccGlobalGrantsAdapter",
    "FederalRegisterAdapter",
    "NhtsaMakeRegistry",
    "NhtsaModelsAdapter",
    "NswPlanningLiveAdapter",
    "PlanningApplicationAdapter",
    "ProcurementOpportunityAdapter",
    "SavedRecordsAdapter",
    "SecFilingAdapter",
    "WebsiteRegistrationAdapter",
]
