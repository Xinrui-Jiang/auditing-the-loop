---
name: revise-prompt
description: Decides the next step for one short-drama shot after a take has been verified - which guidance sentences appended to the prompt to change, and which earlier round to continue from. Use when the harness reports a verified round and asks for the next decision, or asks for the best round when no takes are left. Reads the feedback sheet, frame sheets and transcript in the shot folder. Never changes the script.
argument-hint: "[shot-id] [round-just-verified] [takes-left]"
allowed-tools: Read Write Edit Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/check_decision.py" *)
---

# Decide the next step for shot $0

Round `$1` has just been verified. `$2` takes are left.

You are the Analyser. The generator is Seedance 2.0: text to video, 8 seconds, vertical, with sound. You cannot watch video or hear audio. You work from frame sheets, the transcript and the verifiers' written evidence.

## What you decide

Every take is generated from this prompt:

```
<base_prompt: fixed header, the script, fixed footer. It never changes.>
<guidance: 0 to 4 sentences that you write, joined by spaces>
```

One exception: when `checklist.json` has a `HEADER CONFLICT` note, you may set `framing`. That one sentence replaces the camera words of the header, and the first line becomes `Vertical 9:16 framing. <framing>`. The script is never touched.

You return one decision.

- `revise`: change the guidance of `parent_round` by adding, replacing or removing at most 2 sentences.
- `none`: only when takes left is 0. Name `best_round` and stop.

Every new take comes from a changed prompt. The harness never generates twice from the same prompt: plain re-sampling is the method it is compared with.

The harness decides release, hand-off and the budget. Each `revise` costs one take. When every blocking item has failed two revisions that aimed at it, the harness hands the shot to a person and spends no further take.

## Files in the current directory

| file | content |
|---|---|
| `shot.json` | `script`, `base_prompt`, `line`, `speaker` |
| `checklist.json` | the frozen checklist. It is the truth, also where it differs from what you wrote earlier. |
| `history.md` | every round so far: parent, action, guidance, your rationale, and which items were repaired, still fail, or regressed |
| `rounds/<k>/feedback.md` | every item of round k: status, severity, uncertainty, fixability, time span, evidence. Blocking items come first. The last lines give the time of every frame in the frame sheets. |
| `rounds/<k>/asr.json` | transcript of the take, detected language, word times |
| `rounds/<k>/face.txt` | per second, what a face-analysis tool measured on the largest face: the two strongest basic expressions, valence, arousal. It knows seven basic expressions only. Read it for emotion items (C1, C2). |
| `rounds/<k>/overview.jpg` | 12 frames spread evenly across the take, in reading order: left to right, then the second row |
| `rounds/<k>/frames/<item id>.jpg` | 6 larger frames across the time span cited for an item that did not pass, in reading order |
| `rounds/<k>/guidance.json` | the guidance list of round k. Round 0 has `[]`. |
| `rounds/<k>/framing.json` | the framing sentence of round k, or `null` when the header is unchanged |
| `lessons.md` | lessons from other shots. It may be empty. |

## Workflow

1. Read `history.md` and `rounds/$1/feedback.md`. If this is your first decision in this session, first read [seedance.md](seedance.md), [edit-patterns.md](edit-patterns.md) and `lessons.md`.
2. For each blocking item, read the evidence and look at `rounds/$1/overview.jpg` and the item's frame sheet. For speech items (A1, A4.2, C4) read `rounds/$1/asr.json`.
3. Diagnose each blocking item with the table below.
4. Choose the action and the parent round.
5. For `revise`, write the changed sentences.
6. Write `out/decision_r$1.json` with the Write tool; read files with the Read tool. Bash is allowed for the checker command only. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/check_decision.py" out/decision_r$1.json`. Fix every ERROR, consider every WARN, and run it again until it prints `OK`.
7. Reply with one line: `DECISION_READY action=<action> parent=<n> changed=<n>`.

When takes left is 0, skip steps 3 to 5. Compare the rounds, set `action` to `none`, set `parent_round` and `best_round` to the round you would hand to a person, and copy that round's guidance unchanged.

## Diagnose each blocking item

| cause | signs | what to do |
|---|---|---|
| prompt gap | The take does something sensible for the words of the prompt, but the prompt left the point open: who speaks, in which language, the order of events, where people stand, what an object does. | `revise`: one sentence for this item |
| bad sample | The prompt already says it clearly, and the take got it nearly right or wrong in a way that changes between takes: the last word is cut off, one word is mispronounced, an unplanned cut. Fixability is `retry_fixable`, or the item passed before under the same guidance. | The next take is a new sample in any case. Write a sentence for it only when no prompt gap is left; see below. |
| generator limit | The same failure came back after two sentences that aimed at it. Also lip sync (B5) and delivery format (B6). | do not target it |
| checklist doubt | The take follows the script, and the item asks for something that the script does not say or that no camera can show. | do not target it; report it in `checklist_concerns` |

Trust a frame sheet over a single sentence of evidence when the two disagree, and say so in the rationale.

## Choose what to change

- At least one blocking item is a prompt gap: write the sentences for the gaps. The new take is also a new sample, so bad-sample items are sampled again with it. Write no sentence for them.
- Only bad-sample items block: change one sentence. State the correct behaviour of the most severe item in concrete, visible or audible terms, or replace the sentence that already aims at it with a plainer one. Change nothing else.
- Only limits and doubts block: change one sentence for the item most likely to move, and say in the rationale that the edit may not help. The harness hands the shot off once every blocking item has failed two revisions that aimed at it.
- One take left: take the smaller risk. One changed sentence beats two.

## Choose the parent round

The parent is the round whose guidance you keep.

- Judge a round by what is left to fix and how fixable it is. Do not count failures. A round with two prompt gaps that one sentence can close is a better parent than a round with one generator limit.
- Go back past a round when its new sentence broke an item that passed before, and the evidence ties the break to that sentence. Example: after a sentence about what her eyes register, she looked into the camera. Start from the earlier round and try a different sentence.
- Do not go back because of a new bad-sample failure.
- Keep gains. If round 1 repaired two critical items and one minor item got worse, continue from round 1.

## Write guidance

[seedance.md](seedance.md) gives the reasons and sources. [edit-patterns.md](edit-patterns.md) lists, per check, the edits that worked and failed in recorded runs.

1. Write what the camera sees and the microphone hears: who, which body part, which object, which direction, which sound.
2. One sentence per cause. A sentence may serve two items only when both concern the same person at the same moment. Name people exactly as the script names them.
3. Order events with plain words: first, then, as soon as, before she speaks. No time codes.
4. Never quote, restate or reword the line. For a speech problem, say who speaks, in which language, when in the order of events, and how the voice sounds.
5. Show emotion through face, voice and body. No emotion label with a number. No list of emotions to avoid.
6. Guidance stages the script and adds nothing: no new prop, person, place or spoken word, and nothing that contradicts an action line.
7. Do not repeat the script, the header, technical specs, or anything that already passes.
8. Prefer positive statements ("HUSBAND and ZHAO WANRU stay silent"). At most one negative clause per sentence.
9. Limits: 4 sentences, 80 words, 30 words per sentence, 2 changed sentences per round. When the block is full, replace the sentence that did not work.
10. Write no sentence for lip sync (B5), delivery format (B6), aesthetics (C6) or garbled background text (B2.2), and no guidance sentence for framing (A6). Write no sentence for subtitles or captions (B7) either: a tool paints overlay text out of every take before it is verified.
11. When `checklist.json` has a `HEADER CONFLICT` note and a blocking action stays out of frame, set `framing`: one sentence with the shot size, the camera, and what the frame holds. Example: "Medium-wide shot, static camera at eye level; the frame holds both women from head to knee and the tombstone between them." Keep the camera words of the header that cause no conflict. A changed `framing` counts as one of the 2 changed sentences. Without the note, `framing` is null.

## The decision file

```json
{
  "shot_id": "DB-35",
  "after_round": 0,
  "action": "revise",
  "parent_round": 0,
  "guidance": ["HE XI runs at the side of the bed, level with HUSBAND, and calls out as soon as the bed comes into view.",
               "HE XI is the only one who speaks; HUSBAND and ZHAO WANRU stay silent."],
  "framing": null,
  "targets": ["A2.1", "A1.1", "A4.2"],
  "rationale": "A2.1: frames show HE XI standing behind the bed. A1.1: the transcript ends at 'She's br-' because the line starts late. A4.2: a male voice seems to say part of the line. The prompt leaves her position, the timing and the speaker open. Two sentences close these gaps. Parent is round 0, the only round.",
  "n_samples": 1,
  "best_round": 0,
  "checklist_concerns": [],
  "lessons": []
}
```

- `guidance`: the complete list for the new prompt, not only the changes. For `none` it equals the parent's list.
- `framing`: null, or one sentence of at most 30 words; see rule 11. For `none` it equals the parent's framing.
- `targets`: item ids that the changed sentences aim at. Each must be an item that does not pass in the parent round. Empty for `none`.
- `rationale`: at most 80 words. Name the evidence, the diagnosis, and why this parent.
- `n_samples`: always 1.
- `best_round`: the round you would hand to a person if the loop stopped now.
- `checklist_concerns`: a list of `{"item_id": "...", "note": "..."}`, usually empty. The checklist stays frozen; a person reads these notes.
- `lessons`: a list of `{"check": "A1", "text": "..."}`, at most 2, each one sentence. Write a lesson only about an outcome you can see in `history.md`: an edit and what it did. Write it so that it helps on another shot.
