# Worked examples

Each example shows the script, the decisions that are easy to get wrong, and the reason. Fixed items are left out unless they change.

## Contents
- Example 1: a memory with named images, and emotion read from the situation (DB-16)
- Example 2: emotion that a keyword gets wrong; one event, one item (DB-35)
- Example 3: volume is not intensity; text that is not checked (SB-01)
- Short patterns

## Example 1: DB-16

```
EXT. SHEN YUNAN'S HOUSE ENTRANCE - DAY
XU ZHIYI (28, exhausted but determined)
She stares at the door. A flicker of memory crosses her face—falling snow, a different door, a different betrayal. She blinks it away.
XU ZHIYI
(quietly)
He won't help us. Not after what I did.
```

| id | priority | advisory | text | basis |
|---|---|---|---|---|
| A2.1 | critical | null | Before she speaks, Xu Zhiyi looks steadily at the house door. | "She stares at the door." |
| A2.2 | critical | null | She blinks before she speaks. | "She blinks it away." |
| A3.1 | major | null | The place reads as the outside entrance of a house in daylight. | "EXT. SHEN YUNAN'S HOUSE ENTRANCE - DAY" |
| A3.2 | major | null | Between the stare and the line, a brief insert or overlay shows falling snow and a different door. | "A flicker of memory crosses her face—falling snow, a different door, a different betrayal." |
| A4.3 | major | null | No unscripted event changes the scene: nobody enters and the present scene stays at the entrance. A brief memory insert or overlay of snow and another door is allowed. | |
| A5.1 | minor | interpretive | She looks like a woman in her late twenties who is tired but composed. | "XU ZHIYI (28, exhausted but determined)" |
| B4.1 | major | null | No unintended cut, freeze, jump or loop. A brief memory insert or overlay is intended. | |
| C1.1 | major | null | Xu Zhiyi shows held-back sadness and guilt: a tired, heavy look. She is not surprised and does not cry openly. (sadness) | "exhausted but determined", "a different betrayal", "Not after what I did." |
| C2.1 | major | null | The emotion is mild to clear: visible, but held back. `target_interval` [1, 2] | "quietly", "She blinks it away." |
| C4.1 | minor | null | The line is said quietly. | "quietly" |

Why:
- The script names the images of the memory: falling snow, a different door. By the convention of this production the take must show them, as a short insert or an overlay. Her face alone does not meet the item. A4.3 and B4.1 each get a sentence that allows the insert. Without those sentences the checklist would ask for the insert and forbid it.
- "A different betrayal" cannot be shown. It goes to a `NOT CHECKED` note.
- A2.2 asks for the blink only. It does not ask for one blink or a clear blink, and it does not ask whether the blink "ends the memory", because nobody can see that.
- No A3 item for the door: it is the object of A2.1.
- "Blinks" does not mean surprise. The situation is a woman who expects to be refused because of something she did.
- "Quietly" and "blinks it away" say the feeling is held back: [1, 2], not [0, 1].

## Example 2: DB-35

```
INT. VILLAGE HOSPITAL - NIGHT
Rain lashes a dark window. HE XI runs beside her HUSBAND as he pushes a hospital bed. On it, ZHAO WANRU, 25, writhes in advanced labor.
HE XI
(shouting)
Doctor! My mistress—she's breech!
```

| id | priority | text | basis |
|---|---|---|---|
| A2.1 | critical | He Xi runs beside the man who pushes the hospital bed. | "HE XI runs beside her HUSBAND as he pushes a hospital bed." |
| A2.2 | critical | A young woman lies on the bed and twists in labour pain. | "On it, ZHAO WANRU, 25, writhes in advanced labor." |
| A3.1 | major | The place reads as the inside of a small hospital at night. | "INT. VILLAGE HOSPITAL - NIGHT" |
| A3.2 | major | Rain on a dark window is seen or heard. | "Rain lashes a dark window." |
| A4.1 | critical | Everyone on screen is one of: He Xi, her husband, Zhao Wanru. Nobody else appears. | |
| C1.1 | major | He Xi is frightened and urgent: wide eyes, a raised and strained voice that calls for help. She is not angry. (fear) | "writhes in advanced labor", "Doctor! My mistress—she's breech!", "shouting" |
| C2.1 | major | Strong on face and voice. `target_interval` [2, 4] | "shouting", "writhes in advanced labor" |
| C4.1 | minor | The line is shouted. | "shouting" |

Why:
- "Shouting" is a volume. The situation, a birth going wrong, makes it a call for help.
- The strength is inferred from the situation, so the interval is 2 wide.
- No A3 item for the bed: it is the object of A2.1. The rain is a sound and a sight that stands alone, so it is one A3 item.
- B1.1 stays `minor`: nothing falls or breaks.

## Example 3: SB-01

```
INT. LUXURY PENTHOUSE - CONTINUOUS
Cold filtered sunlight bathes the space. Julian enters, eyes widening in shock. He walks through living room — everything unchanged from four years ago. A frozen museum, time capsule, shrine.
JULIAN
(whispering)
What… what is this?
```

| id | priority | advisory | text | basis |
|---|---|---|---|---|
| A2.1 | critical | null | Julian comes into the room. | "Julian enters" |
| A2.2 | critical | null | He walks through the living room. | "He walks through living room" |
| A5.1 | minor | interpretive | The room looks kept and unlived-in: tidy, still, nothing out of place. | "A frozen museum, time capsule, shrine." |
| C1.1 | major | null | Julian is shocked: his eyes are wide and he looks around as if he cannot believe the room. (surprise) | "eyes widening in shock", "What… what is this?" |
| C2.1 | major | null | Clear to strong on the face, low in the voice. `target_interval` [1, 3] | "eyes widening in shock", "whispering" |
| C4.1 | minor | null | The line is whispered. | "whispering" |
| C5.1 | minor | null | Cool daylight fills the room. | "Cold filtered sunlight bathes the space." |

`conflicts`:
- `NOT CHECKED: "everything unchanged from four years ago" — the shot contains no earlier view to compare with.`
- `HEADER CONFLICT: the header asks for a head-and-shoulders close shot, and the script has him walk through a room.`

Why:
- "Whispering" lowers the voice, not the shock. The face is at 2 to 3 and the voice near 1, so the mean lies between 1 and 3.
- "eyes widening in shock" is basis for C1, not an action item.

## Short patterns

- **Action, object and sound in one sentence.** "Pages scatter—her resume, shredded by rain." is one A2 item: `Loose pages scatter from the portfolio; the scatter is seen and heard.` The old checklist had three items for it: the action, the pages as a prop, the sound.
- **Parenthetical with an action.** "(shielding her face, snarling)" gives A2 `She raises an arm to shield her face.` with basis "shielding her face", and C4 `The line comes out as a snarl.` with basis "snarling".
- **Performed emotion.** "(pretending to cry)" gives C4 `She speaks in a showy, tearful voice.` and the note `NOT CHECKED: "pretending" — the take cannot show whether the tears are real.`
- **Person named by a pronoun.** "He smashes the jade against his brow." while RED-ROBED WOMAN speaks: the cast in A4.1 is `the red-robed woman, a man`.
- **Posture as metaphor.** "his posture screams military precision" gives A5, advisory interpretive: `He stands and moves in a straight, controlled way.`
