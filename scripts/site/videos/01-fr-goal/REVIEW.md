# Review of "While you were away"

What was checked before the render that the page plays, and what a later cut can improve.

## Checked

- `hyperframes check`: no error and no warning, so none was kept.
- By eye, as stills: the start, the middle and each beat of every shot; a strip across each of the
  eleven cuts; the beats at phone width (360 px); and the rendered file at every second.
- Every spoken line and every line on screen, against `docs/explainers/01-fr-goal.md`. Each claim is one
  the page makes. "Example questions" marks the three questions as examples. The page says "failing
  test" and "test-first" in its step 6, "draft" and "marking it ready is yours" in its step 8.
- The rendered file, with `ffprobe` and `ffmpeg`: 1920x1080 at 30 frames a second, 91.0 s, H.264
  yuv420p and AAC, `moov` before `mdat`, 27.4 MB, -16.1 LUFS, true peak -1.0 dBTP. The sound starts at
  each of the twelve voice clips.

**The sound was measured, not heard.** Levels and hit times come from the waveform. Someone should
listen to the film once before it is published.

## Fixed in the review

| Where | Problem | Change |
|---|---|---|
| shot 2 | the seal covered the constraints | moved to the empty corner of the sheet |
| shot 4 | the outline round the scanned car followed the cut edge | removed; the scan goes there and back |
| shot 5 | the glass pass showed the painted wall and a black gap between the cars | the room moves faster; the gap holds the fence |
| shot 5 to 6 | the frame after the glass was a small picture on a dark side | it opens full frame, close to the line, then settles back |
| shot 7 | painted sparks stood still when no arc burned | they are filled with the fence behind them |
| shot 7 to 8 | one black frame in the pan | shot 8 starts nearer |
| shot 8 | the car's outline showed on the plate after it rolled back | the plate has the colours round the hole, and the post is rebuilt |
| shot 8 to 9 | the light jumped to the other side at the cut | it starts where shot 8 left it and moves to the book |
| captions | they covered the finding in shot 8, the test lines in shot 7 and the last lines in shot 9 | each shot has a caption place, checked in Chrome with the control bar showing |
| shots 1 to 4, 10 to 12 | digital silence between the lines | a quiet room tone |
| shot 12 | the old car's wheels showed on the road | the whole road under it is rebuilt |

## Choices

- "Checked," lands on the first scan and "then checked again" on the second, so the title is complete
  only when its claim is. The approved still has all three lines.
- The hall lights go out in shot 1 and come on again in shot 5: the line works at night, when you are away.
- In shot 9 the power goes but the book stays lit, because the record is what survives the chat.
- The seal in shot 2 is brass, because the reader hands the order over.
- A quiet room is under shots 1 to 4 and 10 to 12, about 14 dB below the factory's hum. It fades out as
  the lamp goes out and in as the hum leaves. Shot 9's stop has neither.
- Every line has a caption place. At the top the captions stand clear of the sheet, the cards, the test
  lines and the record; elsewhere they stand above the control bar.

## Weakest shot

Shot 6. The cards carry a painted car, an engine and a brake, and only the labels say Export, Import and
Migration, so a stranger has to trust the words. With more time: three cards with drawings of their own.
The cut into it is also the one where the place changes and no object carries over: the camera's speed,
the blur and the row of cars do that work.

Next: shot 10 holds the finished pull request for almost three seconds so that it can be read, and
nothing else moves there.
