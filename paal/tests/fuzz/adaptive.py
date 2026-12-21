"""
Adaptive decaying-score mutation scheduler for coverage- and instability-guided fuzzing.

Tracks each mutation strategy (AST transformations, bytecode mutators, hybrid chains) with an exponentially decaying
reward score plus an exploration bonus so campaigns dynamically focus on recently productive strategies without
starving under-explored ones.
"""
import dataclasses as dc
import math
import random
import typing as ta


##


@dc.dataclass(slots=True)
class ArmStats:
    name: str
    uses: int = 0
    successes: int = 0
    findings: int = 0
    decayed_score: float = 1.0
    total_reward: float = 0.0
    last_step: int = 0


class AdaptiveMutatorEngine:
    """Greedy/exploration bandit over named mutation strategies with exponentially decaying scores."""

    def __init__(
            self,
            arm_names: ta.Sequence[str],
            *,
            decay: float = 0.92,
            explore_c: float = 0.85,
            min_weight: float = 0.15,
            greedy_prob: float = 0.20,
    ) -> None:
        super().__init__()

        if not arm_names:
            raise ValueError('arm_names must not be empty')
        self._decay = float(decay)
        self._explore_c = float(explore_c)
        self._min_weight = float(min_weight)
        self._greedy_prob = float(greedy_prob)
        self._step = 0
        self._arms: dict[str, ArmStats] = {name: ArmStats(name=name) for name in arm_names}

    @property
    def arm_names(self) -> tuple[str, ...]:
        return tuple(self._arms)

    def ensure_arm(self, name: str) -> ArmStats:
        arm = self._arms.get(name)
        if arm is None:
            arm = ArmStats(name=name)
            self._arms[name] = arm
        return arm

    def _effective_weight(self, arm: ArmStats) -> float:
        total = max(1, self._step)
        # Age decay normalized by arm pool size so large strategy pools do not prematurely starve.
        age = max(0, total - arm.last_step)
        norm_age = min(16.0, age / max(1.0, float(len(self._arms))))
        aged_score = arm.decayed_score * (self._decay ** norm_age)
        ucb_bonus = self._explore_c * math.sqrt(math.log(total + 2.0) / (arm.uses + 1.0))
        return max(self._min_weight, aged_score + ucb_bonus)

    def select(
            self,
            rng: random.Random,
            *,
            allowed: ta.AbstractSet[str] | None = None,
    ) -> str:
        """Select a mutation strategy using decaying score + exploration bonus."""

        pool = [
            arm for name, arm in self._arms.items()
            if allowed is None or name in allowed
        ]
        if not pool:
            raise ValueError('no mutation strategies match allowed filter')

        # Explore completely untouched strategies first.
        untried = [arm for arm in pool if arm.uses == 0]
        if untried:
            return rng.choice(untried).name

        weights = [self._effective_weight(arm) for arm in pool]
        if rng.random() < self._greedy_prob:
            best_idx = max(range(len(pool)), key=lambda i: weights[i])
            return pool[best_idx].name

        return rng.choices(pool, weights=weights, k=1)[0].name

    def record_outcome(
            self,
            name: str,
            *,
            novelty: int = 0,
            instability_score: float = 0.0,
            found_bug: bool = False,
            applicable: bool = True,
    ) -> None:
        """Update arm score after executing a mutated case."""

        arm = self.ensure_arm(name)
        self._step += 1
        arm.uses += 1
        arm.last_step = self._step

        if not applicable:
            # Mild penalty when a strategy rarely applies to the current corpus.
            arm.decayed_score = max(self._min_weight, arm.decayed_score * self._decay)
            return

        reward = 0.0
        if novelty > 0:
            reward += min(12.0, 1.5 + 0.8 * novelty)
            arm.successes += 1
        if instability_score > 0.0:
            reward += min(4.0, instability_score * 0.35)
        if found_bug:
            reward += 15.0
            arm.findings += 1
            arm.successes += 1

        arm.total_reward += reward
        if arm.uses == 1:
            arm.decayed_score = max(self._min_weight, reward)
        else:
            alpha = max(0.05, 1.0 - self._decay)
            arm.decayed_score = (arm.decayed_score * self._decay) + (alpha * reward)

    def top_arms(self, n: int = 8) -> list[dict[str, ta.Any]]:
        ranked = sorted(
            self._arms.values(),
            key=lambda a: (self._effective_weight(a), a.total_reward),
            reverse=True,
        )
        return [
            {
                'name': a.name,
                'uses': a.uses,
                'successes': a.successes,
                'findings': a.findings,
                'score': round(a.decayed_score, 3),
                'weight': round(self._effective_weight(a), 3),
            }
            for a in ranked[:n]
        ]

    def summary_dict(self) -> dict[str, ta.Any]:
        return {
            'total_steps': self._step,
            'arm_count': len(self._arms),
            'top_arms': self.top_arms(10),
        }
