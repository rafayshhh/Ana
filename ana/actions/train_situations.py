"""Action to train Ana on real-world relationship/breakup situations via Reddit."""

from __future__ import annotations

from ana.actions.base import ActionContext, ActionResult
from ana.core.training import SituationTrainer


def run(argument: str, ctx: ActionContext) -> ActionResult:
    topic = (argument or "").strip() or "breakups honesty boundaries"
    trainer = SituationTrainer(ctx.config.root / "logs" / "learned_situations.json")
    learned = trainer.train_from_reddit(topic=topic)
    if learned:
        return ActionResult.success(
            f"I just studied {len(learned)} real threads on '{topic}' and saved the lessons."
        )
    return ActionResult.failure(
        f"Could not reach Reddit right now for '{topic}', so I'll rely on what I already know."
    )
