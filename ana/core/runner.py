"""Processes spoken/typed turns and executes actions off the UI thread."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

from ana.actions import ActionContext, ActionResult, run_action
from ana.core.brain import AnaBrain, BrainResponse
from ana.core.config import Config
from ana.core.parser import UNKNOWN

log = logging.getLogger(__name__)

DID_NOT_GET_THAT = "I didn't quite catch that."


@dataclass
class TurnOutcome:
    """Result of one user turn: Ana's conversational response + optional action outcome."""

    response: BrainResponse
    action_result: ActionResult | None = None


class _CommandTask(QRunnable):
    def __init__(self, runner: CommandRunner, text: str) -> None:
        super().__init__()
        self._runner = runner
        self._text = text

    def run(self) -> None:
        outcome = self._runner.execute_turn(self._text)
        self._runner.task_finished.emit(outcome)


class CommandRunner(QObject):
    """Runs AnaBrain and any tool action on a worker pool, off the UI thread."""

    completed = pyqtSignal(object)  # TurnOutcome, emitted on the UI thread
    task_finished = pyqtSignal(object)  # internal, emitted on worker thread

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.context = ActionContext(config=config)
        self.brain = AnaBrain(config)
        self.parser = self.brain
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self.task_finished.connect(self._on_task_finished)

    def _on_task_finished(self, outcome: TurnOutcome) -> None:
        self.completed.emit(outcome)

    def submit(self, text: str) -> None:
        self._pool.start(_CommandTask(self, text))

    def execute(self, text: str) -> ActionResult:
        """Compatibility helper returning ActionResult directly."""
        outcome = self.execute_turn(text)
        if outcome.action_result is not None:
            return outcome.action_result
        ok = outcome.response.action != UNKNOWN
        return ActionResult(ok, outcome.response.reply or DID_NOT_GET_THAT)

    def execute_turn(self, text: str) -> TurnOutcome:
        """Process one conversational or action turn. Never raises."""
        if self.context.config.stt.log_transcripts:
            log.info("pipeline raw: %r", text)
        else:
            log.info("pipeline raw hidden (%d words)", len((text or "").split()))

        try:
            response = self.brain.respond(text)
        except Exception as exc:  # noqa: BLE001
            log.error("pipeline brain error: %s: %s", type(exc).__name__, exc)
            fallback = BrainResponse(
                action=UNKNOWN,
                argument="",
                reply=DID_NOT_GET_THAT,
                emotion="attentive",
                keep_listening=False,
                raw=text,
                source="error",
            )
            return TurnOutcome(fallback, ActionResult.failure(DID_NOT_GET_THAT))

        if response.action in {"chat", "sleep"}:
            return TurnOutcome(response, None)

        if response.action == UNKNOWN:
            return TurnOutcome(
                response,
                ActionResult.failure(response.reply or DID_NOT_GET_THAT),
            )

        requires_arg = response.action not in {"organize_files", "undo_organize", "train_situations"}
        if requires_arg and not response.argument:
            return TurnOutcome(
                response,
                ActionResult.failure(response.reply or DID_NOT_GET_THAT),
            )

        log.info("Running %s(%r) from %s", response.action, response.argument, response.source)
        result = run_action(response.action, response.argument, self.context)
        log.info("pipeline result: ok=%s message=%r", result.ok, result.message)
        return TurnOutcome(response, result)

    def wait_for_done(self, timeout_ms: int = 15000) -> bool:
        return self._pool.waitForDone(timeout_ms)

    def shutdown(self, timeout_ms: int = 3000) -> None:
        self._pool.waitForDone(timeout_ms)
