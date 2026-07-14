"""depin_popw -- containment-first research artifact for a cross-category study
of software-only proof-of-physical-work forgery in DePIN networks.

The package provides the containment spine, three reference verifiers
(environmental sensing, wireless coverage, location/mapping), corpus-level
statistical detectors, contained adversary models, countermeasures, genuine
baselines, an attack-economics model, and the measurement harness that emits the
three result tables.

This is a research artifact: it models the *defender*, and every contained
adversary model only ever attacks these in-process reference verifiers (resolved
through the containment guard). It is not a spoofing tool and cannot target live
networks -- there is no network client, submission path, or reward integration
anywhere in the package.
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
    tables_as_dict,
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
from .serialization import canonical_json
from .verdict import CheckResult, Decision, Severity, Verdict, aggregate_decision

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
    "tables_as_dict",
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
    "aggregate_decision",
    "canonical_json",
    "__version__",
]
