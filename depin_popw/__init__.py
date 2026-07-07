"""depin_popw -- containment-first research artifact for a cross-category study
of software-only proof-of-physical-work forgery in DePIN networks.

Stage 1 provides the containment spine plus the first reference verifier
(environmental sensing). This package is a research artifact: it models the
*defender* and, in later stages, forgery modules that only ever attack these
in-process reference verifiers or allow-listed testnets. It is not a spoofing
tool and cannot target live networks.
"""
from __future__ import annotations

from . import baselines
from .containment import (
    ContainmentError,
    LocalVerifierTarget,
    TestnetTarget,
    audit_log,
    guard_target,
)
from .coverage import (
    BeaconReport,
    CoverageConfig,
    ProofOfCoverageVerifier,
    WitnessReport,
    free_space_path_loss_db,
    helium_snr_ceiling_db,
)
from .defenses import (
    CoPresenceWitness,
    DefenseOutcome,
    ReferenceField,
    SyntheticReferenceField,
    copresence_witnessing,
    external_reference_sensing,
    fleet_reference_sensing,
    independent_witness_attestation,
    require_attestation,
)
from .detectors import (
    CorpusReport,
    DetectorConfig,
    DetectorResult,
    DeviceSeries,
    StatisticalCorpusDetector,
    location_accuracy_series,
    sensing_temperature_series,
)
from .economics import EconomicParams, EconomicProfile, Strategy, evaluate
from .geo import haversine_km
from .harness import (
    AdversaryOutcome,
    DefenseMatrixRow,
    format_defense_matrix,
    format_economics,
    format_table,
    run_battery,
    run_defense_matrix,
    run_economics,
)
from .location import (
    GpsFix,
    LocationConfig,
    MobileDeviceRegistration,
    ProofOfLocationVerifier,
)
from .models import (
    cloned_sensing_fleet,
    diverse_sensing_fleet,
    naive_coverage,
    naive_location,
    naive_sensing,
    physics_aware_coverage,
    physics_aware_location,
    physics_aware_sensing,
)
from .proofs import Attestation, DeviceRegistration, SensorReading
from .sensing import EnvironmentalSensingVerifier, SensingConfig, magnus_dew_point
from .verdict import CheckResult, Decision, Severity, Verdict

__version__ = "0.1.0"

__all__ = [
    "ContainmentError",
    "LocalVerifierTarget",
    "TestnetTarget",
    "guard_target",
    "audit_log",
    "Attestation",
    "DeviceRegistration",
    "SensorReading",
    "EnvironmentalSensingVerifier",
    "SensingConfig",
    "magnus_dew_point",
    "BeaconReport",
    "WitnessReport",
    "CoverageConfig",
    "ProofOfCoverageVerifier",
    "free_space_path_loss_db",
    "helium_snr_ceiling_db",
    "MobileDeviceRegistration",
    "GpsFix",
    "LocationConfig",
    "ProofOfLocationVerifier",
    "haversine_km",
    "DeviceSeries",
    "DetectorConfig",
    "DetectorResult",
    "CorpusReport",
    "StatisticalCorpusDetector",
    "sensing_temperature_series",
    "location_accuracy_series",
    "naive_sensing",
    "physics_aware_sensing",
    "cloned_sensing_fleet",
    "diverse_sensing_fleet",
    "naive_coverage",
    "physics_aware_coverage",
    "naive_location",
    "physics_aware_location",
    "AdversaryOutcome",
    "run_battery",
    "format_table",
    "DefenseOutcome",
    "ReferenceField",
    "SyntheticReferenceField",
    "CoPresenceWitness",
    "external_reference_sensing",
    "fleet_reference_sensing",
    "require_attestation",
    "independent_witness_attestation",
    "copresence_witnessing",
    "baselines",
    "DefenseMatrixRow",
    "run_defense_matrix",
    "format_defense_matrix",
    "EconomicParams",
    "Strategy",
    "EconomicProfile",
    "evaluate",
    "run_economics",
    "format_economics",
    "CheckResult",
    "Decision",
    "Severity",
    "Verdict",
    "__version__",
]
