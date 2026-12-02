# DEVEL-TODO

- A way to forget old samples after a camera move. Today you delete `samples.csv`.
- Try `pose_landmarker_full`. Its 3D points are better, but the file is larger and slower.
- Try the wrists and hands as inputs. They are out now, because they move when you type.
- `held_out()` trains the model once for each recorded step. After some hundreds of `g` and `b` recordings, the app stops for seconds after each one. Then test only the newest recordings, or run the test in a thread.
- `--report`: per-day minutes monitored, minutes in bad posture, nudges. Removed for now. The log already has the `nag` and `break` rows that it needs.
- Autostart on login: a copy of the `.desktop` file in `~/.config/autostart/`. Document it in the README.
- An install script that fills in the paths of the `.desktop` file.
- Check `BAD` and `BAD_EXIT` with a few days of use. If a nag lasts too long after you sit up, move `BAD_EXIT` closer to `BAD`.
- Check `MIN_VISIBLE` at the ~45° camera position. If the app shows AWAY while you sit, lower it.
- Eye reminder (20-20-20 rule): look 20 feet away for 20 seconds, every 20 minutes. Same mechanism as the break reminder.
- A snooze button in the notification. `notify-send --action` needs `--wait`, so it needs a helper process.
- Stats in the window: today's bad time and nags. Best after `--report` is back, so both use the same numbers.
- Fill the timeline from the log at start. Today it is empty after each start.
- A target ring in the picture: where your head was at the calibration, next to the live head. It shows the distance without the numbers.
- Set the limits from the window. enkr1 has a sensitivity slider. The bar could take a click or a drag to move `BAD` and `BAD_EXIT`.
- Scale the window. The text has a fixed size in pixels, so a resized window scales it with the picture.
- A palette for color blindness. Green and red are hard to tell apart for some people. The status text and the bars help, but the frame and the timeline use color only.
