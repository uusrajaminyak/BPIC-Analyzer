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

