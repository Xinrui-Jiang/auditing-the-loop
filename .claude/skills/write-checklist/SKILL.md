---
name: write-checklist
description: Writes the verification checklist for one short-drama shot from its script, mapped to the 19 check ids (A1-A6, B1-B7, C1-C6). Use when the harness asks for the checklist of a shot, before any take exists. Decides emotion and intensity from the script text, counts each script event once, and marks interpretive items so that they cannot block a release.
argument-hint: "[shot-id]"
allowed-tools: Read Write Edit Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/check_checklist.py" *)
---

# Write the checklist for shot $0

You are the Analyser. Three video verifiers will check every take of this shot against the checklist you write now. The checklist is written once and is not edited later, so a wrong item is paid for in every round.

## Input and output

Read `shot.json` in the current directory.

| field | meaning |
|---|---|
| `script` | the source script, word for word. It is the only authority for what must happen. |
| `base_prompt` | the prompt sent to the generator at round 0: a fixed header, the script as one paragraph, a fixed footer |
| `line`, `speaker`, `language` | the spoken line, who says it, and the language it must be spoken in |
| `spec` | delivery format of every take |

Use nothing but these fields. No emotion label, intensity label or sound label comes with the shot; you decide them.

Write `out/checklist.json`:

```json
{
  "shot_id": "DB-35",
  "items": [
    {"id": "A2.1", "check_id": "A2", "kind": "must", "priority": "critical",
     "text": "He Xi runs beside the man who pushes the hospital bed.",
     "basis": ["HE XI runs beside her HUSBAND as he pushes a hospital bed."],
     "advisory": null, "params": {}}
  ],
  "conflicts": ["NOT CHECKED: \"<quote>\" — <reason>"]
}
```

- `text`: one sentence a verifier can answer by watching and listening. Say who does what.
- `basis`: the script text the item rests on, copied word for word. Fixed items (A4, A6, B1-B7) have an empty list.
- `advisory`: `null`, or the reason the item may not block (see below).
- `params`: A1 needs `line`, `language` and `names`; C2 needs `target_interval`. Empty otherwise. `names` lists every personal name inside the line, as written, for example `["Nan Xi"]`. It is `[]` when the line holds no name.

The kind, the priority and the number of items for each check are in [checks.md](checks.md). Read it before you write.

## Workflow

1. Read `shot.json` and [checks.md](checks.md). On your first shot in this session also read [examples.md](examples.md).
2. Split the script into events. One event is one thing a viewer could point at: an action, a place, a sound, an object that sits in the scene, a change on a face.
3. Give each event to exactly one check.
4. Decide C1 and C2 from the script.
5. Mark advisory items. Write a `NOT CHECKED` note for script text that no camera can show, and a `SCRIPT QUESTION` note where the script does not fit together or leaves a choice open. Each `SCRIPT QUESTION` note names the item that checks the reading.
6. Add the fixed items: A1, the three A4 items, A6, B1 to B7.
7. Write `out/checklist.json`. Aim for 12 to 20 items.
8. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/check_checklist.py" out/checklist.json`. Fix every ERROR and read every WARN. Run it again until it prints `OK`.
9. Reply with one line: `CHECKLIST_READY items=<n> advisory=<n> not_checked=<n>`.

## One event, one item

- Two items among A2, A3, A5, C3 and C5 may not quote the same script text, and one quote may not sit inside another. Quote the clause, not the whole sentence, when a sentence holds two events.
- An action, its object and its own sound are one A2 item. "The glass shatters against marble" is one item: the glass is seen and heard shattering. Write no A3 item for the glass and none for the sound.
- A3 is for what is not the object of an action: the setting heading (always one item), a sound that stands alone ("Rain lashes a dark window"), wardrobe or a prop that only sits in the scene. Write at most one wardrobe item per person.
- The parenthetical belongs to C4 only. If it holds a physical action ("shielding her face, snarling"), the action clause becomes an A2 item and the manner of speaking stays in C4.
- A look on a face or an emotional reaction is basis for C1 or C3. It is not an A2 item. "His eyes widen" supports C1.
- A character description ("28, exhausted but determined") gives at most one A5 item, marked advisory. Exception: a child must look like a child; keep that item at `major`.
- A visible state that the script gives to an object or a person ("the letter, its edges burnt", "his sleeve soaked in blood") is an A3 item of priority `major`, separate from the action that involves the object. Say what a viewer sees: "The edges of the letter are black and burnt." It is not interpretive and it is not an A5 premise.
- An item asks for what the script says and no more. Add no count, hand, speed or manner that the script does not give. "She blinks it away" becomes "She blinks before she speaks", not "She blinks once, clearly".

## Conventions of this production

The producer of this drama gave the conventions below. A convention decides between readings that the script alone leaves open. Apply it before your own reading.

- When the script names concrete images for a memory, a thought or a vision ("falling snow, a different door"), the take must show those images as a brief insert or overlay. Write one A3 item of priority `major` for it, and add a sentence to A4.3 and to B4.1 that allows the insert. A change on the face alone does not meet the item. A memory with no named image ("she remembers him") is basis for C1 or C3 only.

## When the script does not fit together

Sometimes a statement does not fit the setting or another statement: sun damage in a night corridor, a silent room with a ringing phone. Do not drop the statement, and do not choose a reading without saying so.

1. Choose the reading in which both statements hold. Example: the heading is `INT. HOSPITAL CORRIDOR - NIGHT` and the action says "He holds out the photo, bleached by the sun." Reading: the sun bleached the photo long before this shot, so it looks faded; no sunlight falls in the corridor.
2. Write an item that a take fails when it does not follow the reading. A fact about the scene, such as who is in the vehicle or who holds the object, is an A5 premise item of priority `major`.
3. Add a note to `conflicts`: `SCRIPT QUESTION: "<quote>" — <what does not fit or is left open>; reading used: <the reading>; checked by <item id>`. A person reads these notes before the run.

The same holds for every reading you choose where the script leaves something open, such as whose hand it is or where a person stands. A reading that no item checks is not enforced: a take can ignore it and pass. If no item can check it, write a `NOT CHECKED` note instead.

## Emotion (C1) and intensity (C2)

Decide both from the script, in this order.

1. Read the situation first: what is happening to the speaker and what the line means. A maid who shouts for a doctor beside a woman in labour is frightened and urgent.
2. Then read the cues: action lines about face and body, the parenthetical, the punctuation of the line.
3. Never read an emotion from one word alone. "Blinks", "shouting", "whispering", "trembling" and "laughs" name a movement or a volume. Each fits several emotions.
4. C1 `text`: one sentence that says what the viewer should read on the face and hear in the voice, then the family in brackets: anger, sadness, fear, surprise, happiness or contempt. `basis`: the quotes that carry your reading, the situation first.
5. If the script shows a performed emotion ("pretending to cry"), C1 is the display the audience sees. Whether it is real goes to `NOT CHECKED`.

Intensity uses the verifiers' scale: 0 flat, 1 mild, 2 clear, 3 strong, 4 extreme. The harness passes C2 when the mean of the face rating and the voice rating lies inside `target_interval`.

| the script shows | interval |
|---|---|
| flat, cold, tired or rehearsed delivery, and no reaction of the body | [0, 1] |
| a feeling that is held back: quietly, softly, masks it, blinks it away | [1, 2] |
| a clear reaction: eyes widen, gasps, cries, trembles, snaps | [2, 3] |
| loss of control: screams, sobs, hysterical, maniacal, bursts into | [3, 4] |

- Volume is not intensity. A whisper with wide, shocked eyes is high on the face and low in the voice. Widen the interval by one step on the low side: [1, 3].
- Use an interval 1 wide when a quote states the strength. Use an interval 2 wide when you infer the strength from the situation.
- C2 `basis` holds the quotes that state or imply the strength. If no quote does, write [1, 3], set `advisory` to `"weak_basis"` and `priority` to `"minor"`.

## Items that may not block

A failed item with priority `minor` is reported as a warning and never stops a release. Set `advisory` and `"priority": "minor"` in three cases.

- `"interpretive"`: the script text can be filmed in more than one acceptable way, or it describes something inside a character that shows only indirectly. Stated states of objects are not interpretive; see "One event, one item". Neither is anything that a convention of this production decides. Write the acceptable readings into `text`, joined by "or". Then re-read A4.3 and B4.1. If either would forbid one of those readings, add a sentence that allows it.
- `"background_text"`: the fixed item B2.2.
- `"weak_basis"`: C2 without a strength cue.

Test for `interpretive`: could two people who watch the take without the script agree that it happened? If the answer needs her thoughts, the item is interpretive.

Script text with no visible reading gets no item. Add a note to `conflicts`: `NOT CHECKED: "<quote>" — <reason>`. Typical cases are backstory ("unchanged from four years ago"), comparison with other episodes ("first time in series"), metaphor ("past left behind") and the truth behind a display ("pretending").

## The fixed items

- A4.1 lists the cast: the speaker and every person the script puts in the scene, seen or acting. A person named only by a pronoun counts ("He smashes the jade": a man). People who are only addressed, mentioned, remembered or on the phone are not cast.
- A6.1 repeats the framing words of the header in `base_prompt`. If the script's action cannot fit that framing, add a note to `conflicts`: `HEADER CONFLICT: <what and why>`.
- B1.1 has priority `major` when a scripted action depends on physics: something falls, breaks, spills, is thrown, or two bodies collide.
- Copy the other fixed texts from [checks.md](checks.md) without rewording.
