"""PCBSchemaGen domain adapter for REx bandit-based refinement.

Bridges the existing run.py verification pipeline with the REx scheduler.
Each 'arm' is a candidate circuit design (code + messages + reward).
"""

import os
import sys
import time
from collections import Counter

from openai import OpenAI


def _empty_layer_counts():
    return {
        "layer1_electrical": 0,
        "layer1b_role_matching": 0,
        "layer2_subcat_templates": 0,
        "layer3_topology_sigs": 0,
        "layer4_power_invariants": 0,
        "layer5_structural_kcl": 0,
    }


def _error_histogram(errors):
    """Counter of error category -> count. Unknown/missing category is skipped."""
    h = Counter()
    for e in errors or []:
        cat = getattr(e, "category", None)
        if cat:
            h[cat] += 1
    return dict(h)


def _first_error_fields(errors):
    if not errors:
        return None, None, None
    e = errors[0]
    return (
        getattr(e, "message", str(e)),
        getattr(e, "component", None),
        getattr(e, "pin", None),
    )


class PCBDomain:
    """REx domain for PCB schematic generation.

    Implements reset() and step() to interface with rex_scheduler.rex_schedule().
    """

    def __init__(
        self,
        task_id,
        model,
        client,
        initial_messages,
        verify_fn,
        feedback_fn,
        temperature=0.5,
        save_code_fn=None,
        results_dir=None,
        refine_style="plain",
    ):
        """
        Args:
            task_id: int, the task ID
            model: str, model name for API
            client: OpenAI client instance
            initial_messages: list, the initial prompt messages
            verify_fn: callable(code, task_id, attempt_idx) -> (passed, reward, error_msg)
            feedback_fn: callable(error_type, detail) -> str
            temperature: float, base temperature
            save_code_fn: callable(results_dir, attempt_idx, code) -> None
            results_dir: str, path to save attempt code
        """
        self.task_id = task_id
        self.model = model
        self.client = client
        self.initial_messages = initial_messages
        self.verify_fn = verify_fn
        self.feedback_fn = feedback_fn
        self.refine_style = refine_style  # plain | self_critique | reflexion
        self.reflections = []  # Reflexion episodic memory
        self.base_temperature = temperature
        self.save_code_fn = save_code_fn
        self.results_dir = results_dir

        self.candidates = {}  # index -> {code, messages, reward, error_type, errors}
        self.next_index = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.best_code = None
        self.best_reward = 0.0
        self.attempt_rewards = []
        self.error_history = []  # List[List[VerificationError]] for recurrence tracking
        self.stage_times = {"t_llm_request": 0.0}
        # Per-attempt detailed log — one dict per attempt, appended in order.
        self.attempts_detail = []
        # Bookkeeping for the parent arm of each new arm (arm_index -> parent_arm_index or None).
        self.parent_of = {}
        # First attempt_idx that reached reward == 1.0, or None if never.
        self.first_pass_attempt = None

    def _call_llm(self, messages, temperature=None):
        """Call LLM and track tokens.

        Returns: (content, prompt_tokens, completion_tokens, latency_s)
        """
        temp = temperature or self.base_temperature
        try:
            t0 = time.monotonic()
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temp,
                max_tokens=8192,
            )
            dt = time.monotonic() - t0
            self.stage_times["t_llm_request"] += dt
            content = completion.choices[0].message.content
            p_tok = c_tok = 0
            if completion.usage:
                p_tok = completion.usage.prompt_tokens or 0
                c_tok = completion.usage.completion_tokens or 0
                self.total_prompt_tokens += p_tok
                self.total_completion_tokens += c_tok
            return content or "", p_tok, c_tok, dt
        except Exception as e:
            print(f"API Error: {e}")
            return "", 0, 0, 0.0

    def _count_recurrent(self, errors):
        """How many of these errors were already seen in any prior attempt."""
        if not errors:
            return 0
        prev_fps = set()
        for prev_errors in self.error_history:
            for pe in prev_errors:
                if hasattr(pe, "fingerprint"):
                    prev_fps.add(pe.fingerprint())
        return sum(
            1 for e in errors
            if hasattr(e, "fingerprint") and e.fingerprint() in prev_fps
        )

    def _record_attempt(
        self,
        attempt_idx,
        arm_index,
        parent_arm,
        temperature,
        prompt_tokens,
        completion_tokens,
        latency_s,
        has_code,
        reward,
        error_type,
        errors,
        v2_layer_info,
    ):
        """Append a detailed per-attempt record."""
        first_msg, first_comp, first_pin = _first_error_fields(errors)
        info = v2_layer_info or {}
        failing_layer = info.get("failing_layer")
        if failing_layer is None:
            if not has_code:
                failing_layer = "no_code_block"
            elif error_type == "syntax":
                failing_layer = "syntax_phase"
            elif error_type == "erc":
                failing_layer = "erc_subprocess"
            elif error_type == "none":
                failing_layer = None
        self.attempts_detail.append({
            "attempt_idx": attempt_idx,
            "arm_index": arm_index,
            "parent_arm": parent_arm,
            "temperature": round(temperature, 3),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "latency_s": round(latency_s, 3),
            "has_code": has_code,
            "reward": round(reward, 3),
            "error_type": error_type,
            "failing_layer": failing_layer,
            "error_count": len(errors or []),
            "recurrent_error_count": self._count_recurrent(errors),
            "error_category_histogram": _error_histogram(errors),
            "layer_error_counts": info.get("layer_error_counts") or _empty_layer_counts(),
            "detected_topologies": list(info.get("detected_topologies") or []),
            "first_error_message": first_msg,
            "first_error_component": first_comp,
            "first_error_pin": first_pin,
        })
        if reward >= 1.0 and self.first_pass_attempt is None:
            self.first_pass_attempt = attempt_idx

    def _extract_code(self, response):
        """Extract Python code block from LLM response."""
        import re
        match = re.search(r"```python\s+(.*?)```", response, re.DOTALL)
        if not match:
            match = re.search(r"```\s+(.*?)```", response, re.DOTALL)
        return match.group(1) if match else None

    def _adaptive_temperature(self, error_type, reward):
        """Adjust temperature relative to base_temperature.

        PCBSG_FIXED_TEMPERATURE=1 keeps every refinement call at base_temperature.
        """
        base = self.base_temperature
        if os.environ.get("PCBSG_FIXED_TEMPERATURE") == "1":
            return base
        if error_type == "syntax":
            return max(0.1, base * 0.6)   # Small fix, conservative
        elif error_type == "erc":
            return base                    # Moderate fix
        elif error_type == "topology" and reward >= 0.5:
            return max(0.1, base * 0.8)   # Close to passing, exploit
        elif error_type == "topology" and reward < 0.5:
            return min(1.0, base * 1.6)   # Far from passing, explore
        elif error_type == "code_block":
            return min(1.0, base * 1.4)   # Need different approach
        return base

    def reset(self):
        """Generate initial candidate. Returns list of (index, name, heuristic_reward)."""
        self.reflections = []
        print(f"\n--- REx: Initial generation ---")
        temp = self.base_temperature
        response, p_tok, c_tok, latency = self._call_llm(self.initial_messages, temperature=temp)
        code = self._extract_code(response)
        attempt_idx = 1

        if not code:
            self.candidates[0] = {
                "code": None,
                "messages": self.initial_messages + [
                    {"role": "assistant", "content": response},
                ],
                "reward": 0.0,
                "error_type": "code_block",
                "errors": [],
                "response": response,
            }
            self.parent_of[0] = None
            self.attempt_rewards.append(0.0)
            self.error_history.append([])
            self._record_attempt(
                attempt_idx=attempt_idx, arm_index=0, parent_arm=None,
                temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
                latency_s=latency, has_code=False, reward=0.0,
                error_type="code_block", errors=[], v2_layer_info=None,
            )
            self.next_index = 1
            return [(0, "initial", 0.0)]

        # Save code
        if self.save_code_fn and self.results_dir:
            self.save_code_fn(self.results_dir, attempt_idx, code)

        passed, reward, errors, error_type, v2_layer_info = self.verify_fn(
            code, self.task_id, attempt_idx
        )

        self.candidates[0] = {
            "code": code,
            "messages": self.initial_messages + [
                {"role": "assistant", "content": response},
            ],
            "reward": reward,
            "error_type": error_type if not passed else None,
            "errors": errors,
            "response": response,
        }
        self.parent_of[0] = None
        self.attempt_rewards.append(reward)
        self.error_history.append(errors)
        self._record_attempt(
            attempt_idx=attempt_idx, arm_index=0, parent_arm=None,
            temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
            latency_s=latency, has_code=True, reward=reward,
            error_type="none" if passed else error_type,
            errors=errors, v2_layer_info=v2_layer_info,
        )
        if reward > self.best_reward:
            self.best_reward = reward
            self.best_code = code
        self.next_index = 1

        if passed:
            return [(0, "initial", 1.0)]
        return [(0, "initial", reward)]

    def step(self, arm_index):
        """Refine selected candidate. Returns (reward, done, new_arms)."""
        candidate = self.candidates[arm_index]
        error_type = candidate.get("error_type", "topology")
        prev_reward = candidate.get("reward", 0.0)
        prev_errors = candidate.get("errors", [])

        # Adaptive temperature
        temp = self._adaptive_temperature(error_type, prev_reward)
        attempt_num = self.next_index + 1

        print(f"\n--- REx: Refining arm {arm_index} (prev_reward={prev_reward:.2f}, temp={temp:.1f}) ---")

        # Build structured feedback with error history for recurrence tracking
        if candidate["code"] is None:
            feedback = self.feedback_fn("code_block", [], error_history=self.error_history)
        else:
            feedback = self.feedback_fn(error_type, prev_errors, error_history=self.error_history)

        _refl_p = _refl_c = 0
        if self.refine_style == "self_critique":
            # Self-Refine (Madaan et al.): self-critique before the corrected code.
            feedback = feedback + "\n\nBefore writing the corrected code, first write a brief critique of your previous design (2-3 bullet points) analyzing why it failed in light of the feedback above; then output the FULL corrected code."
        elif self.refine_style == "reflexion":
            # Reflexion (Shinn et al.): separate self-reflection call, stored in
            # episodic memory and prepended to every subsequent refinement attempt.
            _refl_msgs = candidate["messages"] + [
                {"role": "user", "content": feedback + "\n\nDo NOT write code in this reply. In 2-3 sentences, reflect on why the previous attempt failed and state concretely what you will do differently in the next attempt."},
            ]
            _refl_text, _refl_p, _refl_c, _refl_lat = self._call_llm(_refl_msgs, temperature=0.7)
            if _refl_text and _refl_text.strip():
                self.reflections.append(_refl_text.strip()[:800])
                print(f"--- Reflexion: stored reflection #{len(self.reflections)} ---")
            if self.reflections:
                feedback = feedback + "\n\nLessons from your earlier attempts on this task:\n" + "\n".join(
                    "- " + r for r in self.reflections[-3:]
                )
        messages = candidate["messages"] + [
            {"role": "user", "content": feedback},
        ]

        response, p_tok, c_tok, latency = self._call_llm(messages, temperature=temp)
        p_tok += _refl_p
        c_tok += _refl_c
        code = self._extract_code(response)

        if not code:
            new_idx = self.next_index
            self.next_index += 1
            self.candidates[new_idx] = {
                "code": None,
                "messages": messages + [{"role": "assistant", "content": response}],
                "reward": 0.0,
                "error_type": "code_block",
                "errors": [],
                "response": response,
            }
            self.parent_of[new_idx] = arm_index
            self.attempt_rewards.append(0.0)
            self.error_history.append([])
            self._record_attempt(
                attempt_idx=attempt_num, arm_index=new_idx, parent_arm=arm_index,
                temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
                latency_s=latency, has_code=False, reward=0.0,
                error_type="code_block", errors=[], v2_layer_info=None,
            )
            return 0.0, False, [(new_idx, f"attempt_{attempt_num}", 0.0)]

        # Save code
        if self.save_code_fn and self.results_dir:
            self.save_code_fn(self.results_dir, attempt_num, code)

        passed, reward, errors, error_type_new, v2_layer_info = self.verify_fn(
            code, self.task_id, attempt_num
        )

        new_idx = self.next_index
        self.next_index += 1
        self.candidates[new_idx] = {
            "code": code,
            "messages": messages + [{"role": "assistant", "content": response}],
            "reward": reward,
            "error_type": error_type_new if not passed else None,
            "errors": errors,
            "response": response,
        }
        self.parent_of[new_idx] = arm_index
        self.attempt_rewards.append(reward)
        self.error_history.append(errors)
        self._record_attempt(
            attempt_idx=attempt_num, arm_index=new_idx, parent_arm=arm_index,
            temperature=temp, prompt_tokens=p_tok, completion_tokens=c_tok,
            latency_s=latency, has_code=True, reward=reward,
            error_type="none" if passed else error_type_new,
            errors=errors, v2_layer_info=v2_layer_info,
        )
        if reward > self.best_reward:
            self.best_reward = reward
            self.best_code = code

        return reward, passed, [(new_idx, f"attempt_{attempt_num}", reward)]
