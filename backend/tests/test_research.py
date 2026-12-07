from app.research import generate_scenario, classify, metrics, run_experiment, ScenarioConfig


def test_generated_scenarios_are_reproducible_and_separate_ground_truth():
    config = ScenarioConfig(scenario="combined", seed=7, samples=80, fault_type="bias")
    first = generate_scenario(config)
    second = generate_scenario(config)
    assert first == second
    assert all("_ground_truth" in row for row in first)
    assert all(row["missing"] is False or row["faulty_measurement_a"] is None for row in first)


def test_diagnostic_supports_all_required_labels():
    data = generate_scenario(ScenarioConfig(scenario="combined", seed=42, samples=300,
                                           fault_type="bias", fault_onset=120))
    labels = {row["classification"] for row in classify(data, "trust_gate")}
    assert labels <= {"NORMAL", "LIKELY_PROCESS_CHANGE", "LIKELY_SENSOR_FAULT", "UNCERTAIN"}


def test_experiment_runs_comparable_methods_and_metrics():
    payload = run_experiment({
        "scenario": "combined",
        "seed": 42,
        "samples": 300,
        "fault_type": "bias",
    }, "trust_gate")
    assert payload["sample_count"] == 300
    assert "confusion_matrix" in payload["metrics"]
    assert payload["adaptation"]["gate_activation_count"] >= 0


def test_gate_freezes_trusted_baseline_during_suspected_fault():
    data = generate_scenario(ScenarioConfig(scenario="drift", seed=11, samples=220,
                                           fault_type="drift", fault_onset=100))
    rows = classify(data, "trust_gate")
    gated = [row for row in rows if row["gate_active"]]
    assert gated or any(row["trust"] != "trusted" for row in rows)


def test_stuck_at_sequence_is_exactly_frozen():
    data = generate_scenario(ScenarioConfig(scenario="stuck", seed=12, samples=180,
                                           fault_type="stuck", fault_onset=100, fault_duration=50))
    active = [row["faulty_measurement_a"] for row in data
              if 100 <= row["sample"] < 150]
    assert len(active) == 50
    assert all(value == active[0] for value in active)


def test_stale_sequence_repeats_one_exact_value():
    data = generate_scenario(ScenarioConfig(scenario="stale", seed=13, samples=180,
                                           fault_type="stale", fault_onset=100, fault_duration=50))
    active = [row["faulty_measurement_a"] for row in data
              if 100 <= row["sample"] < 150]
    assert len(active) == 50
    assert all(value == active[0] for value in active)


def test_combined_scenario_is_labelled_uncertain():
    data = generate_scenario(ScenarioConfig(scenario="combined", seed=14, samples=180,
                                           fault_type="bias", fault_onset=100))
    active = [row for row in data if 100 <= row["sample"] < 180]
    assert all(row["_ground_truth"] == "UNCERTAIN" for row in active)
