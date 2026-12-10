# Edit patterns from recorded revisions

Basis: 11 recorded revisions on 5 shots (DB-16, DB-35, DB-38, DB-60, SB-01). The old loop rewrote the whole prompt each round. Of 46 failing items, 19 were repaired (41%). Of 170 passing items, 5 regressed (2.9%).

## Contents
- Five questions before you write a sentence
- What worked and what did not, per check
- The same repairs in the new format
- What the old revisions did wrong
- Prior work

## Five questions before you write a sentence

1. Which item failed, and what does the evidence say happened, literally?
2. What would a passing take show at that moment?
3. Does the prompt already say that clearly? If yes, the cause is a bad sample or a generator limit, not a prompt gap.
4. Does anything in the prompt work against it: a conflict, a vague word, an instruction that no camera can film?
5. After writing: does every changed sentence serve a target, and can it break an item that passes now?

## What worked and what did not, per check

"Repaired" counts items that failed in the parent round and passed in the next round.

| check | repaired / failing | what worked | what did not work | usual diagnosis |
|---|---|---|---|---|
| A1 line | 0 / 4 | A language sentence changed the detected language to English (DB-60 round 2). | "exactly", "verbatim", "including the final word"; quoting the line a second time | wrong language, or line cut off at the end: prompt gap. One wrong word: bad sample. |
| A2 actions | 10 / 16, and 10 / 12 without the inner event of DB-16 | the action as a visible sequence, with its object and its result | sentences about what a face "registers" (0 / 4) | prompt gap |
| A3 elements | 2 / 2 | naming the element inside the action sentence | | prompt gap |
| A4 extra content | 1 / 1 | saying who speaks and who stays silent | | prompt gap |
| A5 premise | 0 / 4 | | all four were one premise about an inner event (DB-16) | checklist doubt when no camera can show it |
| A6 framing | 0 / 3 | | "static camera, do not track, pan, tilt, zoom" | do not target |
| B2 anatomy | 1 / 1 | passed on the next sample without any sentence aimed at it | "keep anatomy normal" lists | bad sample |
| B7 subtitles | 1 / 1 | one sentence asking for no subtitles | | prompt gap once; if it returns, bad sample |
| C1 emotion | 1 / 7 | visible cues: tears, a tearful voice (DB-60) | lists of emotions to avoid; a label that disagrees with the script | compare the item with the script first |
| C2 intensity | 2 / 6 | | numbers on the 0-4 scale | describe face and voice; otherwise checklist doubt |
| C4 delivery | 1 / 1 | a cue that can be heard | | prompt gap |

Regressions: A2 twice (DB-16: after sentences about her eyes, her gaze left the door), A6 twice (SB-01, DB-60: the frame widened after movement was added), C2 once.

## The same repairs in the new format

**DB-38, after round 0.** Blocking: the portfolio never slips, no page scatters, no page sound. The prompt gives the event four words. Diagnosis: prompt gap. The old revision had 225 words and repaired all four items. The same content as guidance, 27 words:

```
First the portfolio slides out of Haitong's hands and drops; loose pages spill from it and scatter across the steps with a papery rustle. Then she speaks.
```

**DB-35, after round 0.** Blocking: He Xi stands still in the background (A2.1); the transcript ends at "She's br-" (A1.1); the husband seems to speak (A4.2). The old revision had 222 words and 9 targets. New guidance, 2 sentences:

```
HE XI runs at the side of the bed, level with HUSBAND, and calls out as soon as the bed comes into view. HE XI is the only one who speaks; HUSBAND and ZHAO WANRU stay silent.
```

The first sentence serves A2.1 and A1.1 together, because both concern He Xi at the same moment.

**DB-60, after round 0.** Blocking: the speech is not recognised as English (A1.1); the assistant and Jiang Yao are missing (A2.2); she does not cry (C1.1). Two changes are allowed, so the two critical items come first:

```
FU LINCHENG'S ASSISTANT and JIANG YAO stand together further down the corridor, facing her. RUAN NINGXIA speaks the line in clear English, in a loud, tearful voice.
```

The second sentence covers language and voice, because both describe how she says the line.

**DB-60, after round 2.** Blocking: the transcript reads "A-sistant! My husband?" (A1.1); the name is missing. In round 1 the verifier heard the full line under nearly the same guidance. The prompt is clear and the slip changes between takes. Diagnosis: bad sample. Decision: keep round 2 as parent and replace the speech sentence with a plainer one that names who speaks and when; the new take samples the line again.

**DB-16, rounds 1 to 4.** Blocking under the old checklist: the memory on her face, the emotion "surprise", the intensity "calm". Four revisions added up to 317 words. The memory item and the emotion item were repaired in no round; the intensity item passed once and failed again. The script contains no surprise, and no camera can show the content of a memory. Diagnosis: checklist doubt. Decision: no sentence for these items, and a note in `checklist_concerns`.

**SB-01, after round 1.** Round 1 repaired the two action items. The intensity item still failed against a "calm" target that the script does not support, and the frame was wider (minor). The old loop went back to round 0 and rewrote everything. Decision in the new format: parent stays round 1; no sentence for framing; the intensity item goes to `checklist_concerns`.

## What the old revisions did wrong

- They restated every checklist item, also the passing ones: 60 to 100 words such as "Preserve the same face, voice, clothing, anatomy" in each prompt.
- They copied internal terms into the prompt: "within 0 to 1 on the 0-4 scale", "480p", a "SCRIPT SPANS:" heading.
- They pasted the script as loose fragments, so that the words "quietly" or "shouting" stood alone on a line.
- They changed up to 9 things in one round, so that no effect could be traced to its cause.
- They asked for things no camera can show, four rounds in a row.
- They added more words when one word of a clear line was off, although the next take samples the line again in any case.

## Prior work

- VISTA (Long et al., arXiv 2510.15831) revises video prompts from critiques with a six-step reasoning chain: find the failed criteria, define success, check the prompt's context, decide between model limit and prompt problem, find conflicts or vague wording, review the changes. The paper notes that direct rewriting "often overcomplicates prompts". It keeps the best video and prompt in the candidate pool, so a worse rewrite cannot replace it. The five questions above follow that chain; `parent_round` and `best_round` play the role of the kept candidate.
- OPRO (Yang et al., arXiv 2309.03409) gives the optimiser earlier solutions with their scores. `history.md` does the same with earlier guidance and its outcome per item.
- Idea2Img (Yang et al., arXiv 2310.08541) keeps a memory of how the target generator behaves and conditions revisions on it. `seedance.md` and `lessons.md` are that memory here.
