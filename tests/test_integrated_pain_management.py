"""
Tests for Integrated Pain Management core module
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from integrated_pain_management import PainManagementSystem


def test_system_initialization():
    """Test that the system initializes correctly."""
    system = PainManagementSystem()
    assert system is not None
    assert system.modules == {}


def test_system_with_config():
    """Test system initialization with configuration."""
    config = {"log_level": "DEBUG"}
    system = PainManagementSystem(config)
    assert system.config == config


def test_module_registration():
    """Test module registration."""
    system = PainManagementSystem()
    
    class DummyModule:
        pass
    
    module = DummyModule()
    system.register_module("test_module", module)
    
    assert system.get_system_status()["status"] == "partial"
    assert "test_module" in system.modules
    assert system.get_module("test_module") == module


def test_get_nonexistent_module():
    """Test getting a module that doesn't exist."""
    system = PainManagementSystem()
    assert system.get_module("nonexistent") is None


def test_system_status():
    """Test getting system status."""
    system = PainManagementSystem()
    status = system.get_system_status()
    
    assert "system" in status
    assert "version" in status
    assert status["version"] == "1.0.0"
    assert status["status"] == "uninitialized"


def test_initialize_modules_preserves_registered_instances_and_patient_data():
    from pain_data_warehouse import PainDataWarehouse

    system = PainManagementSystem()
    warehouse = PainDataWarehouse()
    system.register_module("data_warehouse", warehouse)
    system.initialize_modules()
    assert set(system.modules) == {
        "clinical_assessment", "omic_pipeline", "neuromodulation_ai",
        "lifestyle_analytics", "research", "dashboard", "data_warehouse"
    }
    warehouse.register_patient("P", {})
    warehouse.store_clinical_data("P", "assessment", {"pain_level": 4})
    modules = system.modules.copy()
    system.initialize_modules()
    assert system.modules == modules
    overview = system.get_module("dashboard").get_patient_overview("P")
    assert overview["current_pain_level"] == 4
    assert system.get_system_status()["status"] == "operational"


def test_initialize_modules_wires_default_warehouse():
    system = PainManagementSystem()
    system.initialize_modules()
    assert system.get_module("data_warehouse") is not None
    assert system.get_module("dashboard").data_warehouse is system.get_module("data_warehouse")
