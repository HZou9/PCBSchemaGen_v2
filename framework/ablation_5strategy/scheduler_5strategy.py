"""5-Strategy refinement scheduler for ablation.

Wraps the existing PCBDomain (rex_domain.py) with 5 arm-selection strategies:
  S0: Greedy           — always refine latest arm
  S1: ε-greedy         — 80% best arm, 20% random
  S2: UCB1             — sqrt(2 ln t / n_i)
  S3: TS-binary        — Beta posterior with binary reward
  S4: TS-continuous    — Beta posterior with reward-informed prior + continuous reward (Ours)

Reuses domain.reset() / domain.step() interface unchanged.
"""

import math
import random
import numpy as np


def _arm_state_init(strategy_name, smoothing=1.0, prior_strength=5.0):
    """Initial state dict for a fresh arm based on strategy."""
    return {
        "n_pulls": 0,         # times this arm was selected as parent
        "cum_reward": 0.0,    # sum of child rewards observed
        "alpha": smoothing,   # only used by TS variants
        "beta": smoothing,
    }


def _select_arm(strategy_name, arms_state, arms_meta, t, rng,
                smoothing=1.0, prior_strength=5.0, epsilon=0.2):
    """Return arm index to refine.

    Args:
        strategy_name: one of greedy/eps_greedy/ucb1/ts_binary/ts_continuous
        arms_state: list of state dicts (per arm)
        arms_meta: list of {"index", "name", "heuristic_reward"}
        t: current step (1-indexed)
        rng: numpy random Generator
        smoothing: TS Beta smoothing
        prior_strength: TS reward-informed prior strength
        epsilon: ε-greedy exploration prob
    """
    n = len(arms_meta)
    if strategy_name == "greedy":
        return n - 1  # latest arm

    elif strategy_name == "eps_greedy":
        if rng.random() < epsilon:
            return rng.integers(0, n)
        return max(range(n), key=lambda i: arms_meta[i]["heuristic_reward"])

    elif strategy_name == "ucb1":
        c = math.sqrt(2)
        # Always pull unpulled arm first
        for i, st in enumerate(arms_state):
            if st["n_pulls"] == 0:
                return i
        scores = []
        for i, st in enumerate(arms_state):
            mean = st["cum_reward"] / max(st["n_pulls"], 1)
            ucb = mean + c * math.sqrt(math.log(t) / st["n_pulls"])
            scores.append(ucb)
        return int(np.argmax(scores))

    elif strategy_name == "ts_binary":
        # Initialize Beta(1,1) priors lazily; ignore heuristic_reward
        samples = []
        for st in arms_state:
            samples.append(rng.beta(st["alpha"], st["beta"]))
        return int(np.argmax(samples))

    elif strategy_name == "ts_continuous":
        # Reward-informed prior; TS sampling on Beta posterior
        # Initialization done at arm creation time (below)
        samples = []
        for st in arms_state:
            samples.append(rng.beta(st["alpha"], st["beta"]))
        return int(np.argmax(samples))

    elif strategy_name == "dm":
        samples = []
        for st in arms_state:
            theta = rng.dirichlet(st["dm_alpha"])
            samples.append(sum(t * c for t, c in zip(theta, DM_CENTERS)))
        return int(np.argmax(samples))

    else:
        raise ValueError(f"Unknown strategy: {strategy_name}")


def _update_arm(strategy_name, state, child_reward,
                smoothing=1.0, prior_strength=5.0):
    """Update parent arm's state after observing child reward."""
    state["n_pulls"] += 1
    state["cum_reward"] += child_reward

    if strategy_name in ("greedy", "eps_greedy", "ucb1"):
        return  # alpha/beta unused

    if strategy_name == "ts_binary":
        success = 1.0 if child_reward >= 1.0 else 0.0
        state["alpha"] += success
        state["beta"] += (1 - success)
        return

    if strategy_name == "ts_continuous":
        # Continuous reward update
        state["alpha"] += child_reward
        state["beta"] += (1 - child_reward)
        return

    if strategy_name == "dm":
        state["dm_alpha"][_dm_bin(child_reward)] += 1.0
        return


def _make_arm_state(strategy_name, heuristic_reward,
                    smoothing=1.0, prior_strength=5.0):
    """Make initial state for a new arm.

    For ts_continuous: reward-informed prior alpha = s + c*r, beta = s + c*(1-r)
    For ts_binary: flat Beta(1,1)
    For others: counters initialized to zero.
    """
    state = _arm_state_init(strategy_name, smoothing, prior_strength)

    if strategy_name == "dm":
        return _dm_make_state(heuristic_reward, prior_strength)

    if strategy_name == "ts_continuous":
        r = max(0.0, min(1.0, heuristic_reward))
        state["alpha"] = smoothing + prior_strength * r
        state["beta"] = smoothing + prior_strength * (1 - r)
    elif strategy_name == "ts_binary":
        state["alpha"] = smoothing
        state["beta"] = smoothing

    return state




# --- Dirichlet-Multinomial over K reward bins (reviewer-suggested alternative) ---
DM_K = 5
DM_CENTERS = [0.1, 0.3, 0.5, 0.7, 0.9]

def _dm_bin(r):
    return min(DM_K - 1, max(0, int(r * DM_K)))

def _dm_make_state(heuristic_reward, prior_strength=5.0):
    alpha = [1.0] * DM_K
    alpha[_dm_bin(max(0.0, min(1.0, heuristic_reward)))] += prior_strength
    return {"n_pulls": 0, "cum_reward": 0.0, "dm_alpha": alpha, "alpha": 1.0, "beta": 1.0}

def schedule_pass_at_n(domain, seed=0, n=4):
    """Pass@N baseline: N independent samples with NO refinement, take best.

    Each sample uses the original initial_messages (no feedback chain),
    different temperature for diversity. This is the "stateless parallel
    sampling" upper-bound baseline that proves whether refinement helps.

    Args:
        domain: PCBDomain instance
        seed: random seed for sampling diversity
        n: number of independent samples (default 4 to match T=4 budget)

    Returns:
        dict {passed, best_reward, metrics, total_steps, trajectory, strategy}
    """
    rng = np.random.default_rng(seed)

    # Sample 1 = domain.reset() (initial gen at base temperature)
    initial_arms = domain.reset()
    trajectory = [initial_arms[0][2]] if initial_arms else [0.0]
    best_reward = max(trajectory) if trajectory else 0.0
    metrics = [{"step": 0, "selected": "initial", "reward": trajectory[0],
                "done": trajectory[0] >= 1.0, "n_arms": 1}]

    if best_reward >= 1.0:
        return {"passed": True, "best_reward": 1.0, "metrics": metrics,
                "total_steps": 0, "trajectory": trajectory,
                "strategy": "pass_at_4"}

    # Samples 2..n: ALWAYS use original initial_messages (NO feedback)
    diverse_temps = [0.7, 0.85, 1.0]  # n-1 = 3 temps for samples 2,3,4
    for i in range(1, n):
        temp = diverse_temps[(i - 1) % len(diverse_temps)]
        attempt_num = i + 1

        response, p_tok, c_tok, latency = domain._call_llm(
            domain.initial_messages, temperature=temp)
        code = domain._extract_code(response)

        if not code:
            domain.attempt_rewards.append(0.0)
            domain.error_history.append([])
            domain._record_attempt(
                attempt_idx=attempt_num, arm_index=i, parent_arm=None,
                temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
                latency_s=latency, has_code=False, reward=0.0,
                error_type="code_block", errors=[], v2_layer_info=None,
            )
            trajectory.append(0.0)
            metrics.append({"step": i, "selected": f"sample_{i+1}",
                            "reward": 0.0, "done": False, "n_arms": i + 1})
            continue

        if domain.save_code_fn and domain.results_dir:
            domain.save_code_fn(domain.results_dir, attempt_num, code)

        passed, reward, errors, error_type, v2_info = domain.verify_fn(
            code, domain.task_id, attempt_num)

        domain.attempt_rewards.append(reward)
        domain.error_history.append(errors)
        domain._record_attempt(
            attempt_idx=attempt_num, arm_index=i, parent_arm=None,
            temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
            latency_s=latency, has_code=True, reward=reward,
            error_type="none" if passed else error_type,
            errors=errors, v2_layer_info=v2_info,
        )

        if reward > domain.best_reward:
            domain.best_reward = reward
            domain.best_code = code

        trajectory.append(reward)
        best_reward = max(best_reward, reward)
        metrics.append({"step": i, "selected": f"sample_{i+1}",
                        "reward": reward, "done": passed, "n_arms": i + 1})

        if passed:
            return {"passed": True, "best_reward": 1.0, "metrics": metrics,
                    "total_steps": i, "trajectory": trajectory,
                    "strategy": "pass_at_4"}

    return {"passed": best_reward >= 1.0, "best_reward": best_reward,
            "metrics": metrics, "total_steps": n - 1,
            "trajectory": trajectory, "strategy": "pass_at_4"}


def schedule_5strategy(domain, strategy_name, seed=0,
                       smoothing=1.0, prior_strength=5.0,
                       epsilon=0.2, max_steps=3):
    """Run the chosen refinement strategy on the domain.

    Args:
        domain: PCBDomain (or compatible) instance
        strategy_name: greedy / eps_greedy / ucb1 / ts_binary / ts_continuous / pass_at_4
        seed: int random seed (reproducibility)
        smoothing: TS Beta smoothing (default 1.0 like REx)
        prior_strength: TS reward-informed prior strength (default 5.0)
        epsilon: ε-greedy exploration prob (default 0.2)
        max_steps: refinement steps after initial generation (default 3)

    Returns:
        dict {passed, best_reward, metrics, total_steps, trajectory}
    """
    if strategy_name == "pass_at_4":
        return schedule_pass_at_n(domain, seed=seed, n=4)

    random.seed(seed)
    rng = np.random.default_rng(seed)

    # Initial generation
    initial_arms = domain.reset()
    arms_meta = [{"index": a[0], "name": a[1], "heuristic_reward": a[2]}
                 for a in initial_arms]
    arms_state = [_make_arm_state(strategy_name, a[2], smoothing, prior_strength)
                  for a in initial_arms]

    trajectory = [a[2] for a in initial_arms]
    best_reward = max(trajectory) if trajectory else 0.0
    metrics = []

    # Early exit: initial passed
    if any(r >= 1.0 for r in trajectory):
        return {
            "passed": True, "best_reward": 1.0,
            "metrics": [{"step": 0, "selected": "initial", "reward": 1.0,
                         "done": True, "n_arms": 1}],
            "total_steps": 0, "trajectory": trajectory,
            "strategy": strategy_name,
        }

    # Refinement loop
    for step in range(max_steps):
        t = step + 1  # 1-indexed for UCB
        sel_idx = _select_arm(strategy_name, arms_state, arms_meta, t, rng,
                              smoothing, prior_strength, epsilon)
        parent_arm_index = arms_meta[sel_idx]["index"]
        parent_state = arms_state[sel_idx]

        # Refine
        reward, done, new_arms = domain.step(parent_arm_index)

        # Update parent
        _update_arm(strategy_name, parent_state, reward,
                    smoothing, prior_strength)

        # Append children
        for a in new_arms:
            arms_meta.append({"index": a[0], "name": a[1],
                              "heuristic_reward": a[2]})
            arms_state.append(_make_arm_state(strategy_name, a[2],
                                              smoothing, prior_strength))

        trajectory.append(reward)
        best_reward = max(best_reward, reward)
        metrics.append({"step": step, "selected": arms_meta[sel_idx]["name"],
                        "reward": reward, "done": done, "n_arms": len(arms_meta)})

        if done:
            break

    return {
        "passed": any(m["done"] for m in metrics),
        "best_reward": best_reward,
        "metrics": metrics,
        "total_steps": len(metrics),
        "trajectory": trajectory,
        "strategy": strategy_name,
    }
