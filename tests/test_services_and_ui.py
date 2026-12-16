"""Headless Qt tests for AppStateController concurrency and PySide6 MainWindow UI."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QMessageBox

from bpic17_analyzer.services.controller import AppStateController
from bpic17_analyzer.ui.main_window import MainWindow
from bpic17_analyzer.ui.theme import build_app_stylesheet
from tests.conftest import make_events_df, write_synthetic_xes


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        app.setStyleSheet(build_app_stylesheet())
    return app


def _pump_events_until_idle(controller: AppStateController) -> None:
    assert controller.wait_for_idle(15000)
    for _ in range(10):
        QCoreApplication.processEvents()


def test_controller_async_import_analyses_reset_and_export(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))

    xes_path = write_synthetic_xes(
        make_events_df(
            [
                {
                    "case_id": "C1",
                    "activity": "O_Cancelled",
                    "timestamp": "2024-01-01T00:00:00Z",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
                {
                    "case_id": "C1",
                    "activity": "W_Assess potential fraud",
                    "timestamp": "2024-01-01T02:00:00Z",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
                {
                    "case_id": "C1",
                    "activity": "W_Assess potential fraud",
                    "timestamp": "2024-01-01T04:00:00Z",
                    "lifecycle": "complete",
                    "resource": "User_2",
                },
                {
                    "case_id": "C1",
                    "activity": "O_Accepted",
                    "timestamp": "2024-01-02T00:00:00Z",
                    "lifecycle": "complete",
                    "resource": "User_1",
                },
            ]
        ),
        tmp_path / "ui_test.xes",
    )

    controller = AppStateController()
    window = MainWindow(controller)

    # Initially on empty state
    assert window._stack.currentWidget() is window._empty_state

    # Import XES asynchronously
    assert controller.import_log(xes_path) is True
    _pump_events_until_idle(controller)

    assert controller.log_context is not None
    assert controller.overview is not None
    assert window._stack.currentWidget() is window._overview_view
    assert "ui_test.xes" in window._file_label.text()

    # Failed import must preserve the existing valid LogContext
    bad_file = tmp_path / "corrupt.xes"
    bad_file.write_text("<bad", encoding="utf-8")
    assert controller.import_log(bad_file) is True
    _pump_events_until_idle(controller)
    assert controller.log_context is not None
    assert controller.log_context.file_path == xes_path

    # Run all 4 exercise groups asynchronously
    assert controller.run_exercise_11_7() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.7_C").matched_case_count == 1

    assert controller.run_exercise_11_15() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.15").matched_case_count == 1

    assert controller.run_exercise_11_18() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.18").matched_case_count == 1

    assert controller.run_exercise_11_22() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.22").matched_case_count == 1

    # Jump to Case Explorer with 11.22 evidence highlight
    window._jump_to_case_explorer("C1", "11.22")
    assert window._stack.currentWidget() is window._explorer_view
    assert window._explorer_view._trace_model.rowCount() == 4
    assert window._explorer_view._meta_case_id.text() == "C1"

    # Reset Exercise 11.15 without reloading file
    controller.reset_exercise("11.15")
    assert controller.get_result("11.15") is None
    assert window._ex11_15_view._run_btn.text() == "Run Analysis"

    # Export All Summary computes missing 11.15 and writes UTF-8 BOM CSV
    summary_csv = tmp_path / "all_summary.csv"
    assert controller.export_all_summary(summary_csv) is True
    _pump_events_until_idle(controller)
    assert summary_csv.exists()
    summary_df = pd.read_csv(summary_csv, encoding="utf-8-sig")
    assert len(summary_df) == 8

    window.close()


def test_sample_synthetic_edge_cases_xes_end_to_end(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sample_data/synthetic_edge_cases.xes loads cleanly and exercises all edge cases."""
    sample_xes = Path(__file__).resolve().parent.parent / "sample_data" / "synthetic_edge_cases.xes"
    assert sample_xes.exists()

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))

    controller = AppStateController()
    assert controller.import_log(sample_xes) is True
    _pump_events_until_idle(controller)

    assert controller.overview is not None
    assert controller.overview.total_cases == 12

    assert controller.run_exercise_11_7() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.7_A").matched_case_count == 12
    assert controller.get_result("11.7_C").matched_case_count == 5
    assert controller.get_result("11.7_D").matched_case_count == 1
    assert controller.get_result("11.7_E").matched_case_count == 2

    assert controller.run_exercise_11_15() is True
    _pump_events_until_idle(controller)
    assert controller.get_result("11.15").matched_case_count == 4

    assert controller.run_exercise_11_18() is True
    _pump_events_until_idle(controller)
    res_18 = controller.get_result("11.18")
    assert res_18.matched_case_count == 2
    assert res_18.metrics["qualifying_pair_count"] == 3
    assert res_18.metrics["excluded_missing_resource_events"] == 2

    assert controller.run_exercise_11_22() is True
    _pump_events_until_idle(controller)
    res_22 = controller.get_result("11.22")
    assert res_22.matched_case_count == 2
    assert res_22.metrics["percentage"] == pytest.approx(2 / 12 * 100.0)


def test_filter_studio_raw_vs_active_log_and_anti_stale_reset(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Filter Studio separation, Top Bar badge, 0-case safety, and anti-stale discovery reset."""
    from bpic17_analyzer.core.filters import FilterRule

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))

    sample_xes = Path(__file__).resolve().parent.parent / "sample_data" / "synthetic_edge_cases.xes"
    controller = AppStateController()
    window = MainWindow(controller)

    assert controller.import_log(sample_xes) is True
    _pump_events_until_idle(controller)

    assert controller.raw_log_context is not None
    assert controller.active_log_context is controller.raw_log_context
    assert controller.is_filtered is False
    assert window._filter_badge.text() == "Full Log"
    assert window._reset_filter_btn.isVisible() is False

    # Discover Alpha model on Full Log
    assert controller.run_discovery("alpha") is True
    _pump_events_until_idle(controller)
    assert controller.active_discovery is not None
    assert controller.active_discovery.evaluated_case_count == 12

    # Apply a Filter Studio rule -> active_log_ctx updates, raw_log_ctx untouched, discovery cleared!
    rule = FilterRule(
        rule_id="f1",
        rule_type="activity_contains",
        params={"values": ["O_Refused"], "attribute": "concept:name", "match_mode": "any"},
    )
    assert controller.apply_filters([rule]) is True
    _pump_events_until_idle(controller)

    assert controller.is_filtered is True
    assert len(controller.raw_log_context.case_summary_df) == 12
    assert len(controller.active_log_context.case_summary_df) == 1
    assert controller.active_discovery is None  # Anti-stale policy verified
    assert "Filtered: 1 / 12" in window._filter_badge.text()

    # Apply impossible filter (0 retained cases) -> Overview & Filter Studio must not crash
    zero_rule = FilterRule(
        rule_id="f_zero",
        rule_type="activity_contains",
        params={"values": ["NON_EXISTENT_ACT"], "attribute": "concept:name"},
    )
    assert controller.apply_filters([zero_rule]) is True
    _pump_events_until_idle(controller)
    assert len(controller.active_log_context.case_summary_df) == 0

    # Reset Filter -> restores Full Log immediately without re-importing
    window._on_reset_filter_clicked()
    assert controller.is_filtered is False
    assert controller.active_log_context is controller.raw_log_context
    assert window._filter_badge.text() == "Full Log"

    window.close()


def test_discovery_view_canvas_simulator_evaluation_and_exports(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Option B interactive Petri canvas, Token Simulator, F11/F12 UI, and PNG/SVG/CSV exports."""
    import codecs

    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))

    sample_xes = Path(__file__).resolve().parent.parent / "sample_data" / "synthetic_edge_cases.xes"
    controller = AppStateController()
    window = MainWindow(controller)

    assert controller.import_log(sample_xes) is True
    _pump_events_until_idle(controller)

    window.navigate_to("discovery")
    assert window._stack.currentWidget() is window._discovery_view

    # Discover Inductive Miner model (noise_threshold=0.0)
    assert controller.run_discovery("inductive") is True
    _pump_events_until_idle(controller)

    disc = controller.active_discovery
    assert disc is not None
    assert disc.algorithm == "inductive"
    assert "Discovery:" in window._discovery_view._meta_label.text()
    assert "Initial Marking:" in window._discovery_view._meta_label.text()
    assert "Final Marking:" in window._discovery_view._meta_label.text()
    assert window._discovery_view._eval_btn.isEnabled() is True
    assert len(window._discovery_view.canvas._node_items_by_id) == (
        disc.place_count + disc.transition_count
    )

    # Toggle interactive Token-Game Simulator, step, and reset marking
    canvas = window._discovery_view.canvas
    canvas.set_simulator_active(True)
    assert canvas.step_simulation() is True
    canvas.reset_simulation()
    assert canvas._simulator is not None
    assert canvas._simulator.firing_history == []

    # Evaluate soundness + 4 quality dimensions in background
    assert controller.run_evaluation(soundness_timeout_seconds=None) is True
    _pump_events_until_idle(controller)

    ev = controller.active_evaluation
    assert ev is not None
    assert ev.soundness.status == "Sound"
    assert window._discovery_view._sound_badge.text() == "Sound"
    assert window._discovery_view._card_fitness._value_lbl.text() == "1.0000"

    # Export PNG, SVG, and Metrics CSV
    png_path = window._discovery_view.export_canvas_png(tmp_path / "model.png")
    svg_path = window._discovery_view.export_canvas_svg(tmp_path / "model.svg")
    assert png_path.exists() and png_path.read_bytes().startswith(b"\x89PNG")
    assert svg_path.exists() and "<svg" in svg_path.read_text(encoding="utf-8")

    csv_path = tmp_path / "metrics.csv"
    assert controller.export_discovery_report(csv_path) is True
    _pump_events_until_idle(controller)
    assert csv_path.exists()
    assert csv_path.read_bytes().startswith(codecs.BOM_UTF8)
    report_df = pd.read_csv(csv_path, encoding="utf-8-sig")
    assert len(report_df) == 1
    assert report_df.iloc[0]["soundness_status"] == "Sound"

    # Anti-stale check: running Alpha Miner clears prior Inductive evaluation immediately
    assert controller.run_discovery("alpha") is True
    assert controller.active_evaluation is None
    assert window._discovery_view._sound_badge.text() == "Not Evaluated"
    _pump_events_until_idle(controller)
    assert controller.active_discovery is not None
    assert controller.active_discovery.algorithm == "alpha"

    # Heuristics Miner & 3-algorithm Comparison Table check
    assert controller.run_discovery("heuristics") is True
    _pump_events_until_idle(controller)
    assert controller.active_discovery is not None
    assert controller.active_discovery.algorithm == "heuristics"
    comp_df = controller.build_comparison_df()
    assert list(comp_df.columns) == ["Parameter", "Alpha Miner", "Heuristics Miner", "Inductive Miner"]
    assert comp_df.loc[comp_df["Parameter"] == "Fitness", "Inductive Miner"].iloc[0] == "1.0000"
    assert comp_df.loc[comp_df["Parameter"] == "Places", "Heuristics Miner"].iloc[0] != "-"
    assert window._discovery_view._export_comp_btn.isEnabled() is True

    # Export active log to XES asynchronously
    out_xes = tmp_path / "exported_sublog.xes"
    assert controller.export_active_log_xes(out_xes) is True
    _pump_events_until_idle(controller)
    assert out_xes.exists()

    # Case Explorer dynamic activity filter: hides preset combo when no presets ran
    explorer = window._explorer_view
    assert explorer._source_combo.isVisible() is False
    activity_items = [
        explorer._activity_combo.itemText(i) for i in range(explorer._activity_combo.count())
    ]
    assert activity_items[0] == "All Activities"
    assert "O_Refused" in activity_items
    refused_idx = explorer._activity_combo.findData("O_Refused")
    assert refused_idx > 0
    explorer._activity_combo.setCurrentIndex(refused_idx)
    assert explorer._case_list_model.rowCount() == 1

    # Auto-Play safety step limit stops infinite token generation on unbounded/looping nets
    from pm4py.objects.petri_net.obj import Marking, PetriNet
    from pm4py.objects.petri_net.utils import petri_utils
    from bpic17_analyzer.core.petri_layout import compute_petri_net_layout

    unbounded_net = PetriNet("unbounded_test")
    p_start = PetriNet.Place("start")
    p_end = PetriNet.Place("end")
    t_gen = PetriNet.Transition("t_gen", "Generator")
    unbounded_net.places.add(p_start)
    unbounded_net.places.add(p_end)
    unbounded_net.transitions.add(t_gen)
    petri_utils.add_arc_from_to(t_gen, p_end, unbounded_net)
    im = Marking({p_start: 1})
    fm = Marking({p_end: 1})
    canvas.set_model(unbounded_net, im, fm, compute_petri_net_layout(unbounded_net, im, fm))
    canvas.set_simulator_active(True)
    canvas._toggle_auto_play()
    assert canvas._auto_timer.isActive() is True
    for _ in range(canvas.AUTO_PLAY_STEP_LIMIT):
        canvas._on_auto_play_tick()
    assert canvas._auto_timer.isActive() is False
    assert canvas._sim_badge.text() == "Paused (Limit)"
    assert "Auto-Play paused" in canvas._sim_banner_label.text()

    window.close()



