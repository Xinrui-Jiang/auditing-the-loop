# The 19 checks

Item ids are `<check>.<n>`: `A2.1`, `A2.2`. "Fixed text" means: copy the text, fill the slots in angle brackets, change nothing else.

## A. Script fidelity: does the take show what the script says?

| check | question | kind | priority | items | how to write it |
|---|---|---|---|---|---|
| A1 | Is the line spoken in the right language, complete, word for word? | must | critical | exactly 1 | Fixed text: `The line "<line>" is spoken in English, complete and word for word.` `params`: `{"line": "<line from shot.json>", "language": "en", "names": [<personal names inside the line>]}`. `basis`: the line. |
| A2 | Does each scripted action happen, and in the scripted order? | must | critical | one per action | One visible action per item. Include the object of the action and the sound the action makes. Say the order when the script gives one ("before she speaks"). |
| A3 | Are the scripted place, the sounds that stand alone, the props or wardrobe that sit in the scene, the stated state of an object, and the named images of a memory present? | must | major | 1 for the setting, plus others | Setting: say what the place must look like in plain words ("the inside of a small hospital at night"). `basis`: the heading. Never an A3 item for the object or sound of an A2 action. |
| A4 | Is anything on screen or in the sound that the script does not contain? | must_not | A4.1 critical, A4.2 and A4.3 major | exactly 3 | Fixed texts below. |
| A5 | Does the take respect the facts the scene rests on? | premise | major | 0 to 2 | States and relations that must hold: "the patient is restrained", "Song Tingchen lies on the floor", "the girl is a child". Looks from a character description are advisory. |
| A6 | Does the framing follow the header? | must | minor | exactly 1 | Fixed text: `Vertical 9:16; <shot scale and camera words from the header>; <speaker> centred.` |

Fixed texts for A4:

- A4.1: `Everyone on screen is one of: <cast>. Nobody else appears.`
- A4.2: `Only <speaker> speaks; no other voice says a line.`
- A4.3: `No unscripted event changes the scene: nobody enters and the shot stays in one place.` Add one sentence when an item asks for or allows an insert, for example `A brief memory insert of snow and another door is allowed.`

## B. Rendering integrity: is the picture and sound itself intact?

All eight items are fixed. Write every one of them in every checklist.

| id | fixed text | kind | priority | advisory |
|---|---|---|---|---|
| B1.1 | `Objects and liquids move plausibly: gravity, contact and momentum look normal.` | must_not | minor, or major when a scripted action depends on physics | null |
| B2.1 | `Hands, faces and limbs stay anatomically normal and objects keep their shape. Text is not judged here.` | must_not | minor | null |
| B2.2 | `Text on signs, papers and screens in the background is not garbled.` | must_not | minor | background_text |
| B3.1 | `The same face, voice and clothing persist through the whole take.` | must_not | major | null |
| B4.1 | `No unintended cut, freeze, jump or loop.` Add one sentence when an item asks for or allows an insert. | must_not | major | null |
| B5.1 | `Lip movement matches the spoken line and the voice belongs to the person on screen.` | must | minor | null |
| B6.1 | `8 s, 9:16, 480p, audio track present.` | must | info | null |
| B7.1 | `No subtitles, captions or watermarks.` | must_not | minor | null |

B2.1 and B5.1 are warnings. In a human audit of fifteen takes the rater confirmed none of twelve such failures: brief morphing and loose lip sync did not bother a viewer. A physically absurd event is B1.1, and a changed face is B3.1; those can block.

Why B2 has two items: verifiers inspect ten frames per second and find garbled letters on background signs in most takes. That defect is reported by B2.2 as a warning. If the script needs readable text, for example a letter whose words matter, write an A3 item for that text.

## C. Dramatic performance: is it acted as the script asks?

| check | question | kind | priority | items | how to write it |
|---|---|---|---|---|---|
| C1 | Is the emotion the one the script calls for? | must | major | exactly 1 | One sentence on what face and voice show, then the family in brackets. `basis` required. No keyword lists. |
| C2 | Is the intensity inside the target interval? | must | major | exactly 1 | One sentence in plain words ("clear on the face, quiet in the voice"). `params`: `{"target_interval": [lo, hi]}`. `basis` required unless advisory `weak_basis`. |
| C3 | Does the scripted emotional turn happen at the scripted moment? | must | minor | 0 or 1 | Only when the script writes a change: "freezes, then shatters", "his eyes becoming tender". |
| C4 | Does the delivery match the parenthetical? | must | minor | 0 or 1 | Only when the script gives a delivery cue. Say how the voice sounds. |
| C5 | Do light and mood match what the script states? | must | minor | 0 or 1 | Only when the script states them: "Cold filtered sunlight bathes the space". |
| C6 | Aesthetics | must | info | 0 | Do not write C6 items. |

## Priority rules the validator enforces

- A priority below the default of the check is allowed only together with an `advisory` reason.
- An item with an `advisory` reason has priority `minor`.
- A1, A6, B1, B3 to B7, C1 and C2 appear exactly once. B2 appears exactly twice.
- The checklist has 8 to 24 items.
