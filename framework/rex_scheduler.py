"""REx: Exploration-Exploitation scheduler for iterative code refinement.

Adapted from Tang et al., "Code Repair with LLMs gives an Exploration-Exploitation
Tradeoff" (NeurIPS 2024). https://arxiv.org/abs/2405.17503

Core idea: frame iterative refinement as an arm-acquiring bandit problem.
Each candidate circuit design is a "bandit arm" with a Beta distribution.
Thompson Sampling selects which candidate to refine next.
"""

import numpy as np


def rex_schedule(domain, seed=0, smoothing=1, constant=5, max_steps=5, greedy=False):
    """Run REx bandit-based refinement.

    Args:
        domain: object implementing reset()/step() interface
        seed: random seed for Thompson Sampling
        smoothing: Beta distribution smoothing parameter
        constant: controls how strongly heuristic reward influences initial Beta
        max_steps: maximum refinement steps
        greedy: if True, always select the most recent arm (fixed retry baseline)

    Returns:
        dict with 'passed', 'best_reward', 'metrics', 'total_steps'
    """
    rng = np.random.default_rng(seed)

    def _new_arm(index, name, heuristic_reward):
        return {
            "index": index,
            "name": name,
            "heuristic_reward": heuristic_reward,
            "alpha": smoothing + (constant * heuristic_reward if heuristic_reward is not None else 0),
            "beta": smoothing + (constant * (1 - heuristic_reward) if heuristic_reward is not None else 0),
        }

    # Initialize with first generation
    initial_arms = domain.reset()
    arms = [_new_arm(*a) for a in initial_arms]

    # Track best reward across ALL arms (initial + refinements)
    best_reward = max(a[2] for a in initial_arms) if initial_arms else 0.0

    # Check if initial generation already passed
    if any(a[2] >= 1.0 for a in initial_arms):
        return {
            "passed": True,
            "best_reward": 1.0,
            "metrics": [{"step": 0, "selected": "initial", "reward": 1.0, "done": True, "n_arms": 1}],
            "total_steps": 0,
        }

    metrics = []
    for step in range(max_steps):
        if greedy:
            # Greedy baseline: always refine the most recent arm (= fixed retry)
            selected = arms[-1]
        else:
            # Thompson Sampling: pick arm with highest Beta sample
            selected = max(arms, key=lambda a: rng.beta(a["alpha"], a["beta"]))

        # Refine selected arm
        reward, done, new_arms = domain.step(selected["index"])

        # Update selected (parent) arm's Beta distribution with the child's
        # reward.  This is intentional per the REx paper: the parent's posterior
        # captures "how productive is it to refine from this conversation state?"
        # The parent's conversation state itself is not reused — domain.step()
        # always creates a new child arm with an extended message history.
        selected["alpha"] += reward
        selected["beta"] += 1 - reward

        # Track best reward
        best_reward = max(best_reward, reward)

        # Register new arms (children) with their own Beta priors
        arms.extend([_new_arm(*a) for a in new_arms])

        metrics.append({
            "step": step,
            "selected": selected["name"],
            "reward": reward,
            "done": done,
            "n_arms": len(arms),
        })

        if done:
            break

    return {
        "passed": any(m["done"] for m in metrics),
        "best_reward": best_reward,
        "metrics": metrics,
        "total_steps": len(metrics),
    }
