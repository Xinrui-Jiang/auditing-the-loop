# How Seedance 2.0 responds to prompts

Each statement carries its source:
- **[O]** the official ByteDance prompt guide (BytePlus ModelArk and Volcano Engine pages, same content)
- **[P]** a practitioner guide; one author's experience, not tested by us
- **[L]** this project's own logs: 16 takes on seedance-2.0 and 9 probe takes on 2.0, 2.0-fast and 2.0-mini

The loop runs `bytedance/seedance-2.0-mini`. The official guide speaks of "the Seedance 2.0 series" and names no differences between variants.

## Contents
- Where guidance sits and how long it may be
- Actions
- Emotion
- Dialogue and language
- Sound
- People
- Camera
- Subtitles and on-screen text
- Timing
- Inner states and flashbacks
- Not confirmed by any reliable source
- Sources

## Where guidance sits and how long it may be

- [O] The recommended order is: subject, action details, scene, light, camera, style, picture quality, constraints. Constraints come last. Our guidance block sits after the script, in the place the guide gives to constraints.
- [O] The guide states no length limit. It asks for prompts that are as short as possible and free of repetition.
- [P] Adherence falls when instructions pile up: the first two or three are followed, later ones are often dropped. One author recommends 60 to 100 words for the whole prompt. Our base prompts already have 49 to 107 words.
- [P] Change one thing per iteration, so that the effect can be read.
- [L] The old loop rewrote the whole prompt each round, to 222-394 words. It repaired 41% of failing items.

## Actions

- [O] Describe an action by body part, size, speed and force, and say how one action leads into the next.
- [O] Slow, gentle, continuous motion is stable. Sprinting, big jumps and violent rolls are unstable.
- [P] For a physical event, state the visible result: pages scatter, a cup tips over.
- [L] Failing actions that a camera can show were repaired in 10 of 12 cases once guidance described them as a visible sequence. Example: DB-38, "portfolio slips completely from her grasp and falls naturally ... Pages visibly scatter across the frame".
- [L] An action that moves a person through space (runs, walks through, rushes in) makes the camera pull wide or follow, whatever the header says: DB-35, SB-01, DB-60. Accept this. Framing is a minor item.

## Emotion

- [O] Replace abstract emotion words with visible body detail. The guide's example replaces "very sad" with a lowered head and slightly trembling shoulders.
- [L] An emotion label with a number had no effect: "intensity around 0.5 on a 0-4 scale" (DB-16), "within 0 to 1 on the 0-4 scale" (SB-01).
- [L] A list of emotions to avoid had no effect in four rounds: "not sadness, worry, resignation, anxiety" (DB-16).
- [L] The script text carries the emotion. DB-35's script, a birth going wrong, produced panic in every take, also when guidance demanded anger.
- [L] Visible cues worked once: "visible fake tears and crying cues" repaired C1 and C4 in DB-60.

## Dialogue and language

- [O] The guide's notation for a spoken line is curly braces, and one of its own examples uses double quotes. Our base prompt uses `NAME says: "line"` and cannot change.
- [O] Keep all dialogue in one language. A line in a language other than Chinese or English needs a language label before it.
- [O] The guide's examples name the speaker and the tone of voice next to the line. The guide states no separate rule for it.
- [O] Rare or ambiguous words are mispronounced. The guide's fix is to swap in a homophone. We cannot use that fix, because the line is fixed.
- [P] Put a language tag before the line. Keep a line to 5-10 words. Lip sync is best with a front-facing face, a medium close-up and a still camera.
- [L] Pinyin character names pulled the speech toward Chinese on an earlier model. In DB-60 the speech recogniser detected Turkish, then Hindi. After guidance said "in English" and "not in Chinese or any other language", it detected English. Use: `<SPEAKER> speaks the line in clear English.`
- [L] Stressing exact wording ("exactly", "verbatim", "including the final word") repaired 0 of 4 dialogue failures. Slips on single words differ between takes: "breech" came out as "breached", "brieche" and "breathing"; "Chen" was dropped once. These are bad samples: the next take samples the line again; do not add wording about exactness.
- [L] A line that starts after the fifth second is cut off by the end of the clip (DB-35 round 0: "She's br-"). Fix it through the order of events: the speaker speaks as soon as the shot starts, or before the long action.
- [L] With several people on screen, the line can go to the wrong mouth (DB-35: the husband, then the woman on the bed). This sentence repaired it: "HE XI is the only person who speaks ... HUSBAND remains completely silent".

## Sound

- [O] The guide marks sound effects with angle brackets and music with round brackets.
- [P] When the prompt says nothing about sound, the model may add a music score. Name the sounds you want and write "no music".
- [P] The model derives sounds from what is visible: a rainy scene gets rain.
- [L] Naming a sound together with its source repaired the sound item with the action: "a distinct, audible sound of pages scattering" (DB-38).

## People

- [O] Give each person a stable label, use the same label every time, and refer to each person explicitly. Otherwise people are left out.
- [O] Above four people, stability drops: extra or duplicated people appear.
- [L] People whom the script only mentions in passing were left out (DB-60 round 0: the assistant and Jiang Yao). Saying where they are repaired it: "keeping the two people she sees visibly present in the corridor background".

## Camera

- [O] Standard terms work: medium shot, close-up, wide shot, slow push-in, fixed shot. Ask for one camera movement per shot.
- [O] Write several shots as "Shot 1 / Shot 2" or "cut to". Do not give each shot a duration.
- [L] "Static camera; do not track, pan, tilt or zoom" failed 3 of 3 times when a person runs through the scene.

## Subtitles and on-screen text

- [O] Recommended phrases: "keep it subtitle-free", "avoid generating any text or subtitles", "do not generate a watermark". The guide says subtitles cannot be fully prevented; the phrases lower the probability. Vertical video shows subtitles clearly more often than landscape, and our takes are vertical.
- [L] Burned-in subtitles in pseudo-Chinese appeared in DB-60 round 0 and in a mini probe of DB-35. After "No subtitles, captions, watermarks" DB-60 round 1 had none. That is one sample.
- [L] Garbled letters on background signs and papers appear in most takes. The checklist reports them as a warning. Write no guidance for them.
- Use once, when B7 fails: `Keep the picture free of subtitles and on-screen text.` The harness now removes overlay text with a tool before verification, so write no sentence for it.

## Timing

- [O] Exact time ranges such as "0-3 seconds" are unstable and can produce broken output. Let the model pace the events.
- [L] Time codes moved a blink but not to the asked second (DB-16 round 4: asked at 00:03, seen at 00:04).
- [O] Noise at the end of a clip: generate again.

## Inner states and flashbacks

- [L] "Her face registers falling snow, a different door, a different betrayal" failed in 4 of 4 rounds. No wording made a face show the content of a memory.
- [L] With no guidance, mini showed the same memory as a one-second overlay of snow and a doorway. The generator can show an insert; it cannot show a thought.

## Not confirmed by any reliable source

- Text-to-video without reference images. The official guide is mostly about reference inputs.
- Differences between 2.0, 2.0-fast and 2.0-mini in how they follow prompts.
- Whether the position of a sentence changes how well it is followed. Only one practitioner reports it.
- A negative-prompt field. The OpenRouter API for this model documents none, so constraints go into the prompt text.
- How many words of dialogue fit in a second.
- Whether a guidance sentence is ever spoken aloud or drawn as text. We have not tested it. Keep guidance free of quoted words.

## Sources

- Official guide, BytePlus ModelArk: https://docs.byteplus.com/docs/en/modelark/seedance-2-0-prompt-guide.md
- Official guide, Volcano Engine (Chinese): https://docs.volcengine.com/docs/82379/2222480
- OpenRouter API page for the model: https://openrouter.ai/bytedance/seedance-2.0-mini/api
- [P] fal.ai prompting guide: https://fal.ai/learn/tools/seedance-2-0-prompting-guide
- [P] heyuan110 best practices (Chinese): https://www.heyuan110.com/zh/posts/ai/2026-07-11-seedance-2-prompt-guide/
- [P] cutout.pro audio guide: https://www.cutout.pro/learn/blog-seedance-2-0-audio-guide/
- [L] `runs/loop/{DB-16,DB-35,DB-38,DB-60,SB-01}/` and `runs/probe_{mini,fast}/` in the project repository
