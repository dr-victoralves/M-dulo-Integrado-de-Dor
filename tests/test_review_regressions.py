"""Regression cases use synthetic identifiers and numeric fixtures only."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from clinical_dashboard import ClinicalDashboard
from neuromodulation_ai import NeuromodulationAI
from omic_integration_pipeline import OmicPipeline
from lifestyle_biomarker_analytics import LifestyleBiomarkerAnalytics
from pain_data_warehouse import PainDataWarehouse
from research_protocols import ResearchProtocols


@pytest.mark.parametrize("required_value", ["chronic", None])
def test_cohort_requires_an_explicit_matching_field(required_value):
    warehouse = PainDataWarehouse()
    warehouse.register_patient("TEST_MATCH", {"pain_type": required_value})
    warehouse.register_patient("TEST_MISSING", {})
    warehouse.register_patient("TEST_WRONG", {"pain_type": "other"})
    records = warehouse.query_by_criteria({"pain_type": required_value})
    assert [record["patient"]["patient_id"] for record in records] == ["TEST_MATCH"]
    assert len(warehouse.export_research_dataset({"pain_type": required_value})) == 1


@pytest.mark.parametrize("outsider", ["TEST_OTHER_STUDY", "TEST_NOT_ENROLLED"])
def test_study_rejects_data_from_nonparticipants(outsider):
    research = ResearchProtocols()
    research.create_protocol("TEST_PROTOCOL", {"title": "Synthetic study"})
    research.create_protocol("TEST_OTHER_PROTOCOL", {"title": "Other synthetic study"})
    research.activate_protocol("TEST_PROTOCOL")
    research.enroll_participant("TEST_PROTOCOL", "TEST_ENROLLED")
    research.activate_protocol("TEST_OTHER_PROTOCOL")
    research.enroll_participant("TEST_OTHER_PROTOCOL", "TEST_OTHER_STUDY")
    research.collect_study_data("TEST_PROTOCOL", "TEST_ENROLLED", "visit", {"value": 1})
    with pytest.raises(ValueError, match="not enrolled"):
        research.collect_study_data("TEST_PROTOCOL", outsider, "visit", {"value": 2})
    status = research.get_protocol_status("TEST_PROTOCOL")
    analysis = research.analyze_protocol_data("TEST_PROTOCOL")
    assert status["total_participants"] == 1
    assert status["data_points_collected"] == 1
    assert analysis["participants_with_data"] == 1
    assert analysis["total_data_points"] == 1


def test_duplicate_protocol_id_preserves_original_metadata_and_study():
    research = ResearchProtocols()
    research.create_protocol("TEST_PROTOCOL", {"title": "Original synthetic study"})
    research.activate_protocol("TEST_PROTOCOL")
    research.enroll_participant("TEST_PROTOCOL", "TEST_ENROLLED")
    research.collect_study_data("TEST_PROTOCOL", "TEST_ENROLLED", "visit", {"value": 1})
    before = copy.deepcopy(research.export_study_results("TEST_PROTOCOL"))
    with pytest.raises(ValueError, match="already exists"):
        research.create_protocol("TEST_PROTOCOL", {"title": "Different synthetic study"})
    after = research.export_study_results("TEST_PROTOCOL")
    assert after["protocol"] == before["protocol"]
    assert after["status"] == before["status"]
    assert after["analysis"]["total_data_points"] == 1
    assert after["analysis"]["participants_with_data"] == 1


@pytest.mark.parametrize(
    "sleep,pain,expected",
    [
        ([1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5, 6, 7], 1.0),
        ([1, 2, 3, 4, 5, 6, 7], [7, 6, 5, 4, 3, 2, 1], -1.0),
        ([1, 2, 3, 4, 5, 6, 7], [1, 0, 1, 0, 1, 0, 1], 0.0),
    ],
)
def test_sleep_pain_correlation_uses_observed_pairs(sleep, pain, expected):
    analytics = LifestyleBiomarkerAnalytics()
    for index, (hours, level) in enumerate(zip(sleep, pain), start=1):
        analytics.record_lifestyle_data(
            "TEST_ONLY", f"2026-01-{index:02d}",
            {"sleep_hours": hours, "pain_level": level},
        )
    result = analytics.analyze_sleep_pain_correlation("TEST_ONLY")
    assert result["correlation"] == pytest.approx(expected)


@pytest.mark.parametrize(
    "sleep,pain",
    [
        ([5.02] * 7, [5.02] * 7),
        ([5.02] * 7, list(range(7))),
        (list(range(7)), [5.02] * 7),
        ([7] * 7, [1, 2, 3, 4, 5, 6, 7]),
        ([1, 2, 3, 4, 5, 6, 7], [4] * 7),
    ],
)
def test_correlation_is_undefined_for_a_constant_series(sleep, pain):
    analytics = LifestyleBiomarkerAnalytics()
    for index, (hours, level) in enumerate(zip(sleep, pain), start=1):
        analytics.record_lifestyle_data(
            "TEST_ONLY", f"2026-01-{index:02d}",
            {"sleep_hours": hours, "pain_level": level},
        )
    result = analytics.analyze_sleep_pain_correlation("TEST_ONLY")
    assert result["correlation"] is None


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_correlation_rejects_nonfinite_observations(invalid):
    analytics = LifestyleBiomarkerAnalytics()
    for index in range(1, 8):
        analytics.record_lifestyle_data(
            "TEST_ONLY", f"2026-01-{index:02d}",
            {"sleep_hours": invalid if index == 1 else index, "pain_level": index},
        )
    with pytest.raises(ValueError, match="finite"):
        analytics.analyze_sleep_pain_correlation("TEST_ONLY")


def test_partial_measurements_are_excluded_per_analysis():
    analytics = LifestyleBiomarkerAnalytics()
    for day in range(7):
        analytics.record_lifestyle_data("P", str(day), {"pain_level": 8})
    assert analytics.identify_pain_triggers("P") == []
    assert analytics.analyze_sleep_pain_correlation("P") is None
    analytics.record_lifestyle_data("P", "7", {"exercise_minutes": 20})
    assert analytics.analyze_exercise_impact("P") is None
    analytics.record_lifestyle_data("P", "8", {"pain_level": 8, "exercise_minutes": 0})
    assert analytics.identify_pain_triggers("P") == ["sedentary_lifestyle"]


def test_enrollment_retry_and_collection_before_first_enrollment():
    research = ResearchProtocols()
    research.create_protocol("S", {})
    with pytest.raises(ValueError, match="not enrolled"):
        research.collect_study_data("S", "P", "visit", {})
    assert research.enroll_participant("S", "P") is None
    assert research.get_protocol_status("S")["total_participants"] == 0
    research.activate_protocol("S")
    first = research.enroll_participant("S", "P")
    assert research.enroll_participant("S", "P") == first
    assert research.get_protocol_status("S")["total_participants"] == 1


def test_duplicate_patient_preserves_history():
    warehouse = PainDataWarehouse()
    warehouse.register_patient("P", {"group": "original"})
    warehouse.store_clinical_data("P", "visit", {"value": 1})
    before = copy.deepcopy(warehouse.query_patient_data("P"))
    with pytest.raises(ValueError, match="already exists"):
        warehouse.register_patient("P", {"group": "other"})
    assert warehouse.query_patient_data("P") == before


def test_unknown_protocol_rejects_collection():
    research = ResearchProtocols()
    research.create_protocol("S", {})
    research.activate_protocol("S")
    research.enroll_participant("S", "P")
    with pytest.raises(ValueError, match="UNKNOWN"):
        research.collect_study_data("UNKNOWN", "P", "visit", {})
    assert research.get_protocol_status("S")["data_points_collected"] == 0


@pytest.mark.parametrize("method", ["store_clinical_data", "store_treatment_data"])
def test_unregistered_patient_cannot_acquire_orphan_records(method):
    warehouse = PainDataWarehouse()
    before = warehouse.get_statistics()
    with pytest.raises(ValueError, match="UNKNOWN"):
        getattr(warehouse, method)("UNKNOWN", "visit", {})
    assert warehouse.get_statistics() == before
    warehouse.register_patient("UNKNOWN", {})
    assert warehouse.query_patient_data("UNKNOWN")["total_records"] == 0


@pytest.mark.parametrize("scores,trend", [
    ([8, 2], "worsening"), ([2, 8], "improving"), ([2, 2], "stable"), ([2], "stable")
])
def test_efficacy_trend(scores, trend):
    model = NeuromodulationAI()
    for score in scores:
        model.record_treatment_outcome("P", {}, {"pain_reduction": score})
    assert model.analyze_treatment_efficacy("P")["trend"] == trend


def test_overview_requires_a_known_patient_and_uses_recorded_values():
    warehouse = PainDataWarehouse()
    dashboard = ClinicalDashboard(warehouse)
    assert ClinicalDashboard().get_patient_overview("P") is None
    assert dashboard.get_patient_overview("P") is None
    warehouse.register_patient("P", {})
    empty = dashboard.get_patient_overview("P")
    assert empty["current_pain_level"] is None
    assert empty["treatment_status"] is None
    warehouse.store_clinical_data("P", "assessment", {"pain_level": 8})
    warehouse.store_clinical_data("P", "assessment", {"pain_level": 0})
    warehouse.store_clinical_data("P", "visit", {})
    warehouse.store_treatment_data("P", "therapy", {"status": "completed"})
    overview = dashboard.get_patient_overview("P")
    assert overview["current_pain_level"] == 0
    assert overview["treatment_status"] == "completed"
    assert overview["total_records"] == 4


def test_transcriptomic_only_profile_is_integrated_and_patient_specific():
    pipeline = OmicPipeline()
    entry = pipeline.ingest_transcriptomic_data("P", {"expression": [2, 3]})
    pipeline.ingest_transcriptomic_data("OTHER", {"expression": [4]})
    profile = pipeline.integrate_patient_omics("P")
    assert profile["transcriptomic"] == [entry]
    assert entry["type"] == "transcriptomic"
    assert entry["data"] == {"expression": [2, 3]}
    assert profile["genomic"] == []
    assert pipeline.integrate_patient_omics("UNKNOWN") is None
