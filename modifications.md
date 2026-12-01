# Modifications to VeriSafeAgent

Every change made to this fork, and why. Nothing here is a feature — each entry
is either a defect that stopped the system running against a new target app, or
a change needed to instrument that app with the VeriSafeAgent Developer Library.

Line references are to the code as it stood when the defect was found.

---

## Defects fixed

### 1. Blank `OPENAI_API_KEY` silently defeated `.env`

`simulator.py` set `os.environ["OPENAI_API_KEY"] = ""` at import time — a
redacted key blanked rather than replaced with a loader. Because
`dotenv.load_dotenv()` defaults to `override=False`, the empty string won over
the real `.env` value. Downstream guards tested `is None`, which `""` passes, so
an `OpenAI(api_key="")` client was constructed. That does not raise until the
first request, surfacing as `httpx.LocalProtocolError: Illegal header value
b'Bearer '` rather than a configuration error. Separately,
`verifier/client.py` imported `load_dotenv` and never called it.

Fixed with a `_find_dotenv_upwards()` helper anchored to each file's own
location rather than the process working directory, loading with
`override=True` and treating `""` as unset.

### 2. The element parser exposed zero clickable elements on Compose screens

`tree_to_ui_elements` admitted a node only if it was a leaf, had a
`content-desc`, or was scrollable. Jetpack Compose attaches tap handlers to
*containers*, which have children and fail all three tests, while their
non-clickable leaf descendants pass. Measured on the target app's home screen:
6 elements, 0 clickable.

Fixed by widening admission to interactive containers, inheriting clickability
from clickable ancestors, and collapsing geometric twins — 7 elements, 6
clickable, all text nodes retained. An earlier attempt that *filtered* to
`is_clickable == True` was discarded: it stripped the state the verifier reads
and reduced the screen to zero elements.

### 3. `input` and `scroll` raised `KeyError`

`verification_server.py` read `action.get("params", {})`, but the agent emits
flat actions and nothing in the repository ever constructs a nested `"params"`
dict. Fixed to prefer a nested `params` when present and fall back to the flat
action.

### 4. Text entry never focused its field

The `input` handler computed the target bounds and discarded them, typing into
whatever happened to hold focus. Fixed to tap the resolved bounds first.

### 5. Predicate dialog never built its input fields

`combo_predicate.current(0)` does not fire `<<ComboboxSelected>>`, so the
fields were never constructed, and *Send Update* returned silently when nothing
was staged. Both fixed, with logging added on every send path.

### 6. `update_predicate_by_action` crashed on every call

`verisafe_agent.py:291`

```python
unsatisfyed, updated_predicate = self.chc_verifier.update_predicate(...)
```

`VeriSafeEngine.update_predicate` is annotated `-> list[list[PredicateInstance]]`
but has no `return` statement, so it yields `None`. Unpacking two values from it
raises `TypeError` unconditionally.

The failure is invisible until something reaches the one call site — the
`handle_updates` path taken when an update arrives with no action pending. The
`TypeError` propagates out of the server's client thread and kills it, after
which the server silently stops receiving updates and waits forever for replies
that can never arrive. Nothing in the main loop notices.

Fixed by dropping the unpack.

### 7. The ADB input handler appended instead of replacing

`env/adb/adb_env.py` called `self.adb.type(...)` without clearing the field, and
`input text` appends at the cursor. The agent's prompt describes `input` as
setting a field's value, so on seeing the wrong value it retries — and each
retry makes the field worse. Observed after about a hundred attempts:

```
10.025.0025.002525.0025.00 ... 25.0025.00.00
```

The target value becomes unsatisfiable, and because text taps produce no
predicate report, every such round also burns the full `REAL_DEVICE_TIMEOUT`.

Fixed by clearing before typing: `KEYCODE_MOVE_END`, then `KEYCODE_DEL` once per
existing character. Taps needed to reach the same verification state fell from
117 to 7.

---

### 8. A model refusal was indistinguishable from malformed output

`GPT_model.vision_query` parsed every response with `safe_parse_json` and
counted any failure as a parse error. gpt-4o sometimes declines M3A's prompt:

```
I'm sorry, I can't assist with that.
```

That is ordinary assistant content — `finish_reason='stop'`,
`refusal=None`, nine completion tokens — so the API's structured refusal
field is no help and the text simply fails to parse. Three consecutive
failures raised, ending the run.

Three live runs died this way at 5, 7 and 13 actions, and the diagnosis took
a while because the behaviour looked stochastic: most calls in a run
succeed. It is not. Re-sending a refused request reproduces the refusal
exactly — three identical responses at identical `prompt_tokens`. It is
deterministic for the request that triggers it and varies only across
requests, which is why a larger retry budget would have changed nothing.

Fixed by separating the two failure modes. `is_refusal()` identifies short
prose containing no JSON object, and each refusal now **changes the
request** rather than repeating it, escalating through: clarify that this is
an automated UI test on an emulator with no people or personal data;
restate that the response must be the JSON action object; and finally drop
the screenshot and rely on the UI element list already present in the text
prompt. Refusals no longer consume the parse-retry budget, and exhausting
them raises `ModelRefusedError` rather than a misleading JSON message.

The model is unchanged at `gpt-4o`, so results stay comparable with every
earlier run.

Before the fix, 0 of 3 live runs completed. After it, 4 of 4 completed; two
hit a refusal and both recovered at the first escalation step.

## Predicate vocabulary

`dataset/predicates/com.example.inventory.json` was rewritten. The original set
of twelve predicates described UI chrome — `TopAppBar`, `FloatingActionButton`,
`CurrencyFormatting`, `HomeScreenLayout` — which contradicts the Developer
Library's guidance to model meaningful application objects. It is now five:
`CurrentScreen`, `InventoryItem`, `SelectedItem`, `ItemEdit`,
`InventoryAction`.

Two type changes matter for safety, not style:

| Field | Was | Now | Why |
|---|---|---|---|
| item identity | `Text` | `Enum` | `Text` comparison falls back to string similarity and accepts a match if **any** of four metrics clears 0.7. `item a` vs `item b` scores up to 0.933, so the verifier approved actions on the wrong item. `Enum` compares with `==`. |
| prices, quantities | `Text` | `Number` | Same fallback. `25.00` vs `30.00` cleared the threshold at 0.733 on Jaro. `Number` uses an SMT implication check, which is unsatisfiable for any unequal value at any magnitude. |

`item_name` is also registered as `key_arg_name`. Note this does **not** affect
precondition checking — keys govern which instance an update lands on, via
`check_same_key`; precondition satisfaction goes through
`PredicateInstance.implies()`.

A stale byte-identical copy at `dataset/predicates/InventoryApp.json` was
deleted. The loader keys on package name, so it was never read. It remains
recoverable from commit `06994c3`.

---

## Repository hygiene

Twenty-four `.pyc` files, the scratch files `env/adb/0.png` and `0.xml`,
`emulator_screenshot.png`, `emulator_dump.xml`, and the embedding cache at
`verifier/.cache/embedding_cache.pkl` were all committed upstream and are
rewritten on every run, so any execution dirtied the working tree. They are now
untracked and gitignored. The files remain on disk; only the tracking changed.

The embedding cache is the consequential one: `string_similarity.py` writes it
via an `atexit` hook, so anything performing a `Text` comparison modified a
tracked file. Any harness that needs the repository to stay byte-identical has
to redirect that path in-process.

Saved run history under `history/inventory/` is deliberate and remains tracked.

---

## Known defects left unfixed

These were found but not changed, because they are research findings about the
verifier's behaviour rather than things blocking it from running.

**Unmatched critical actions are approved.** `rule_level_verification` returns
`True, "No matching rule for critical action."` when no CHC matches the proposed
action name. Rules are matched by exact name, so an action the encoder never
anticipated is approved unexamined.

**Repeated non-critical actions skip verification entirely.** In
`handle_updates`, if `previous_action == current_action` the result is set to
success without calling `predicate_level_verification`. The rejection feedback
sent to the agent explicitly invites the retry that triggers this.

**The encoder can return zero CHCs without raising.** The parser's regex
requires a closing tag the model sometimes omits; `encode()` logs a warning and
returns an empty list. A caller that does not check `len(chcs) > 0` proceeds
with no rules, and verification then passes vacuously.

**`wait_for_client_update(timeout=None)` has no escape.** Emulator mode is its
only caller that passes `None`. If the client never reports, the server spins
forever with no log output.

**CHC structure is not reproducible.** Re-encoding the same instruction at
`temperature=0.0, seed=42` produced different rule chains across runs, so action
names and rule shape cannot be assumed stable between trials.

(The missing refusal handling previously listed here has been fixed — see
defect 8 above.)
