# Review of "While you were away"

What was checked before the render that the page plays, and what a later cut can improve.

## Checked

- `hyperframes check`: no error and no warning, so none was kept.
- By eye, as stills: the start, the middle and each beat of every shot; a strip across each of the
  eleven cuts; the beats at phone width (360 px); the rendered file at every second; and its frames at
  full size where a cut-out moves.
- Every spoken line and every line on screen, against `docs/explainers/01-fr-goal.md`. Each claim is one
  the page makes. "Example questions" marks the three questions as examples. The page says "failing
  test" and "test-first" in its step 6, "draft" and "marking it ready is yours" in its step 8.
- The rendered file, with `ffprobe` and `ffmpeg`: 1920x1080 at 30 frames a second, 91.0 s, H.264
  yuv420p and AAC, `moov` before `mdat`, 27.1 MB, -17.1 LUFS, true peak -1.0 dBTP. The sound starts at
  each of the twelve voice clips. Each effect's hit is in a render with the voice muted, at its picture.

**The sound was measured, not heard.** Levels and hit times come from the waveform. Someone should
listen to the film once before it is published.

## Fixed in the review

| Where | Problem | Change |
|---|---|---|
| shot 2 | the seal covered the constraints | moved to the empty corner of the sheet |
| shot 1 | the lamp had a second rim, from a layer that moved apart | the room and the hall move as one picture |
| shot 3 | an unlit panel kept a yellow-green stain | the filter takes that light too |
| shot 4 | the outline round the scanned car followed the cut edge, and the way back of the scan was off screen | no outline; the scan goes there and back |
| shot 5 | the next car vanished at the cut, and the glass pass showed sliced cars and a drawn fence | the painting moves as one picture; only one car rolls, a short way, and the push is blurred |
| shot 5 to 6 | the frame after the glass was a small picture on a dark side | it opens full frame, close to the line, then settles back |
| shot 6 | green light stayed where a card had not been dealt yet | the fill covers it |
| shot 7 | painted sparks stood still when no arc burned, loose fence bars, magenta squares, a black clipboard | a filter takes the thin sparks out and leaves the real fence; the red is the clipboard's own light only; the station lights up as the card lands |
| shot 7 to 8 | one black frame in the pan | shot 8 starts nearer |
| shot 8 | the car's outline showed after it rolled back, and it had no rear when it rolled out | the beam goes off with the car, the hall behind is dark, and the car stays: the camera goes in |
| shot 8 | "then checked again" came before the second scan | they start together |
| shot 8 to 9 | the light jumped to the other side at the cut | it starts where shot 8 left it and moves to the book |
| shot 10 | the car's windows and floor were lit before the door opened | they are dark until it does |
| shot 10 and others | effects that started close to their hit lost it | each clip starts 0.1 s or more before the hit |
| captions | they covered words in shots 7, 8 and 9, and on a phone the control bar covered others | all are at the top, clear of the words, checked in Chrome at 1440 px and 390 px |
| shots 1 to 4, 10 to 12 | digital silence between the lines | a quiet room tone |
| shot 12 | the old car's wheels, then repeated tiles and a cut reflection, showed on the road | verge, rail and lines run in thin strips to the vanishing point; the lane is drawn; the reflection fades |

## Choices

- "Checked," lands on the first scan and "then checked again" on the second, so the title is complete
  only when its claim is. The approved still has all three lines.
- The hall lights go out in shot 1 and come on again in shot 5: the line works at night, when you are away.
- In shot 9 the power goes but the book stays lit, because the record is what survives the chat.
- The seal in shot 2 is brass, because the reader hands the order over.
- A quiet room is under shots 1 to 4 and 10 to 12, about 14 dB below the factory's hum. It fades out as
  the lamp goes out and in as the hum leaves. Shot 9's stop has neither.
- All captions are at the top. In shots 3, 6 and 9 they stand to one side, away from the title or labels.

## Weakest shot

Shot 6. The cards carry a painted car, an engine and a brake, and only the labels say Export, Import and
Migration, so a stranger has to trust the words. With more time: three cards with drawings of their own.
The cut into it is also the one where the place changes and no object carries over: the camera's speed,
the blur and the row of cars do that work.

Next: shot 10 holds the finished pull request for almost three seconds so that it can be read, and
nothing else moves there.
