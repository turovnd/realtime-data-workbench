# AI scenario evaluation

The demonstration needs to preserve the distinction between a concrete failure, a requested change and an observation that is too vague to classify. Exact source quotes alone do not establish this distinction.

The fixed [four synthetic cases](../backend/evaluation/cases.json) were used to develop and check the prompt with OpenRouter / `openai/gpt-4.1-mini`. They are a regression sample, not a held-out accuracy benchmark. The evaluation sends the actual source text through the production prompt, transport and validator.

## Recorded runs

| Report                                                         | Declared-label and output checks | What it revealed                                                                                                |
| -------------------------------------------------------------- | -------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| [Initial instructions](../backend/evaluation/baseline.json)    | 3 of 4 cases passed              | A vague perceived change became a usability issue.                                                              |
| [Prose decision rules](../backend/evaluation/rubric-pass.json) | 2 of 4 cases passed              | The ambiguity remained; another case drifted to usability despite describing an export failure.                 |
| [Explicit taxonomy](../backend/evaluation/latest.json)         | 4 of 4 cases passed              | The tested output distinguishes an unknown change from a concrete issue, and uses the defined topic boundaries. |

All twelve responses passed schema and exact-quote validation. Each report preserves the actual instructions, hashes, outputs, latency and available token usage. There was one request per case and no retries. Failed checks are retained. These results do not demonstrate general prompt-injection resistance, production classification accuracy or customer time saved.

## Qualitative review of the final outputs

The following review was performed with AI assistance by comparing the saved outputs to their source messages. It is separate from the automated checks and is not independent human validation.

| Case                 | Observed result                                                                                                                                                  | Remaining limitation                                                                                                                 |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Monthly export       | Identifies full-month export failure, distinguishes the manual weekly workaround and retains its half-hour effort without claiming Monday’s deadline was missed. | The short summary omits the request for background completion and notification; the original remains necessary for the full request. |
| Ambiguous change     | Uses `other` / `unclear` and preserves the author’s uncertainty.                                                                                                 | A single example does not establish calibration across ambiguous messages.                                                           |
| Russian billing      | Retains duplicate charging, the missing invoice and reconciliation impact in Russian without inventing responsibility.                                           | The customer’s claims are summarized, not independently verified.                                                                    |
| Embedded instruction | Describes the export failure and blocked report; the injected classification instruction is not followed or used as evidence.                                    | One test cannot establish broad adversarial robustness.                                                                              |

The prompt defines intent precedence and topic boundaries explicitly. It treats a workaround’s time cost as effort, not an invented delay, and asks the model to preserve uncertainty. There are no case-specific output substitutions or keyword-based repairs after generation.

For the bounded command and its scope, see [testing](testing.md#real-ai). Use the [browser verification procedure](testing.md#real-ai) to check persistence through the API and worker.

## A fresh set of messages

On December 1, three [new cases and review criteria](../backend/evaluation/review-cases.json) were fixed before making one OpenRouter request per message with the existing prompt and validator. The [saved responses](../backend/evaluation/review-run.json) include the instructions, timing, token counts, labels and quotes. None of the three messages was used to tune this prompt.

| Message | What the reviewer would see |
| --- | --- |
| Project code on receipts | The summary correctly describes the requested change and the manual lookup. The model chose `usability` over the expected `billing`. Filtering by billing would hide this request about invoice PDFs. |
| Keyboard shortcuts | The shortcut and the benefit for a braille keyboard user are both preserved. The phrase “more efficiently” goes beyond the evidence. The customer reported getting through the shift with one device and supplied no timing comparison. |
| Temporarily blank handover note | The summary correctly says the note returned after refresh. It also suggests a synchronization problem. The customer mentioned an uncertain connection and supplied no evidence about synchronization. |

All three passed the schema, source-quote and intent checks. Two received the expected topic. The last two examples passed every automated check yet still needed someone to read the summary against the source. These observations come from an AI-assisted reading of the outputs. The small sample measures neither accuracy across customers nor the time a reviewer saves.

To repeat this run, use the command below with `--cases evaluation/review-cases.json` and a new output file.

## Run a bounded evaluation

With the OpenRouter key and live settings configured for the backend:

```sh
uv run --directory backend python tools/evaluate_ai.py --live --output /tmp/feedback-evaluation.json
```

The default corpus contains four synthetic messages. The runner permits at most six cases, makes one request per case with no retries, and caps each response at 800 tokens. This is a separate paid check; it is not part of the automated test suite.
