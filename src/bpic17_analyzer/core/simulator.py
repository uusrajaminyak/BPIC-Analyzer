"""Interactive Petri net Token-Game Simulator backed by PM4Py ClassicSemantics."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from typing import Any

from pm4py.objects.petri_net.semantics import ClassicSemantics


@dataclass(frozen=True)
class SimulationStep:
    """Single firing step recorded during interactive token-game execution."""

    step_number: int
    transition_name: str
    transition_label: str | None
    is_silent: bool
    marking_summary: str


class PetriNetSimulator:
    """Stateful token-game engine operating on a copy of initial_marking without mutating model."""

    def __init__(self, net: Any, initial_marking: Any, final_marking: Any) -> None:
        self._net = net
        self._initial_marking = copy(initial_marking)
        self._final_marking = copy(final_marking)
        self._semantics = ClassicSemantics()
        self._transitions_by_name: dict[str, Any] = {
            str(t.name): t for t in net.transitions
        }
        self._current_marking = copy(self._initial_marking)
        self._firing_history: list[SimulationStep] = []
        self._fire_counts: dict[str, int] = {}

    @property
    def current_marking(self) -> Any:
        """Return a defensive copy of the active marking."""
        return copy(self._current_marking)

    @property
    def firing_history(self) -> list[SimulationStep]:
        return list(self._firing_history)

    def get_place_tokens(self) -> dict[str, int]:
        """Return token count per place name for the current marking."""
        return {
            str(place.name): int(self._current_marking.get(place, 0))
            for place in self._net.places
        }

    def get_enabled_transition_names(self) -> set[str]:
        """Return names of all transitions enabled at the current marking."""
        enabled = self._semantics.enabled_transitions(self._net, self._current_marking)
        return {str(t.name) for t in enabled}

    def fire_transition(self, transition_name: str) -> SimulationStep:
        """Execute an enabled transition, updating only the internal current marking copy."""
        if transition_name not in self._transitions_by_name:
            raise ValueError(f"Transition not found in Petri net: {transition_name}")

        enabled_names = self.get_enabled_transition_names()
        if transition_name not in enabled_names:
            raise ValueError(
                f"Transition '{transition_name}' is not enabled at the current marking."
            )

        transition = self._transitions_by_name[transition_name]
        next_marking = self._semantics.execute(transition, self._net, self._current_marking)
        if next_marking is None:
            raise ValueError(f"Failed to fire transition '{transition_name}'.")

        self._current_marking = next_marking
        self._fire_counts[transition_name] = self._fire_counts.get(transition_name, 0) + 1

        step = SimulationStep(
            step_number=len(self._firing_history) + 1,
            transition_name=str(transition.name),
            transition_label=None if transition.label is None else str(transition.label),
            is_silent=(transition.label is None),
            marking_summary=self._format_marking(self._current_marking),
        )
        self._firing_history.append(step)
        return step

    def step_auto(self) -> SimulationStep | None:
        """Fire one enabled transition deterministically, prioritizing least-fired transitions."""
        enabled = self._semantics.enabled_transitions(self._net, self._current_marking)
        if not enabled:
            return None

        ordered = sorted(
            enabled,
            key=lambda t: (
                self._fire_counts.get(str(t.name), 0),
                1 if t.label is None else 0,
                "" if t.label is None else str(t.label),
                str(t.name),
            ),
        )
        chosen = ordered[0]
        return self.fire_transition(str(chosen.name))

    def is_final_marking_reached(self) -> bool:
        """Return True iff the current marking equals the model's final marking."""
        return bool(self._current_marking == self._final_marking)

    def is_deadlock(self) -> bool:
        """Return True iff no transition is enabled and the final marking is not reached."""
        return len(self.get_enabled_transition_names()) == 0 and not self.is_final_marking_reached()

    def reset(self) -> None:
        """Restore current marking to initial_marking copy and clear firing history."""
        self._current_marking = copy(self._initial_marking)
        self._firing_history.clear()
        self._fire_counts.clear()

    @staticmethod
    def _format_marking(marking: Any) -> str:
        active = sorted(
            (str(p.name), int(cnt))
            for p, cnt in marking.items()
            if int(cnt) > 0
        )
        if not active:
            return "{}"
        return "{" + ", ".join(f"{name}: {cnt}" for name, cnt in active) + "}"
