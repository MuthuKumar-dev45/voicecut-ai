# Voicecut AI

Clean up spoken audio, shorten pauses and review every cut before you export. Voicecut runs a Python audio engine on your computer and opens the editor in your browser.

![Waveform editor with noise reduction and Auto Join controls](docs/editor.png)

## Hear the difference

Compare the same synthetic narration with added background noise before and after processing.

[Download the original MP3](docs/before.mp3) · [Download the cleaned, joined MP3](docs/after.mp3)

The demo goes from **21.34 seconds to 15.00 seconds** with noise reduction at 85% and Auto Join. The files below show the upload, editing, review and export screens.

![Bulk upload, waveform editing, playback review and export](docs/demo.gif)

## Run locally

Install Python 3.13 and [FFmpeg](https://ffmpeg.org/download.html). Confirm that `ffmpeg -version` works in your terminal. On Windows, run these commands in PowerShell.

```powershell
git clone https://github.com/MuthuKumar-dev45/voicecut-ai.git
cd voicecut-ai
git switch development
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python setup_models.py
python server.py
```

On macOS or Linux, create the environment with `python3.13 -m venv .venv` and activate it with `source .venv/bin/activate`. After the PR merges, you can use main instead of switching branches.

Open [Voicecut on this computer](http://127.0.0.1:5182/). Keep the terminal running. Press Ctrl+C to stop. Windows users can also run **Start Voicecut.cmd** after setup.

Model setup downloads [DPDFNet2 48 kHz HR](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speech-enhancement-models) and [Silero VAD](https://github.com/snakers4/silero-vad) and checks their SHA-256 hashes. The editor runs offline after installation. Check the upstream terms before redistributing models.

## Edit your first recording

1. **Try the sample** or click **Bulk Upload**. Choose multiple audio or video files, add more in another pass, then confirm the list. The first upload replaces the sample. Switch tracks in the top menu.
2. **Compare Original and Enhanced** at the same point. Start at 85% strength. Reduce it if speech sounds processed. Original changes monitoring only. Turn off noise reduction for an unprocessed export.
3. **Cut manually.** Drag across the waveform and press Delete to remove the selection. Trim keeps only the selection. Split creates boundaries. Double-click a clip to select it. Use Space for playback and Ctrl+Z or Ctrl+Y for undo and redo.
4. **Set Auto Join.** The default shortens pauses over 0.8 seconds to 0.04 seconds. Try 0.15–0.25 seconds for relaxed narration. Click a pause’s Shorten button to mark it Keep. Disable edge trimming if you want leading and trailing room tone.
5. **Review retakes.** Listen with Check retake before enabling Skip likely retakes. It compares nearby short and long phrases acoustically. Intentional repetitions can sound similar. Leave it off if unsure.
6. **Apply Auto Join** to the current track or use **Process all files** to apply the selected batch settings while preserving manual cuts. Preview each result, then choose **Continue Editing** or **Export**.
7. **Save your work** as WAV or MP3. Current exports one track. All files puts multiple tracks in a ZIP. Combine in order produces one continuous track.

![Listen to a processed track and choose whether to edit or export](docs/review.png)

## Limits and testing

- Export is 48 kHz mono audio. Video inputs contribute only their audio track.
- Export before refreshing or closing. Edits live in memory. Large batches need more RAM, so start with short recordings.
- Uploaded recordings are decoded locally in temporary files. The app is designed for a single user at 127.0.0.1. Keep it off the public internet.
- Run `python smoke_test.py` from the project root after setup. It checks demo speech detection, WAV export and a ZIP with two MP3 files.

## Hosting

Static hosting alone cannot run Flask, FFmpeg and ONNX inference. A [Render free web service](https://render.com/docs/free) is a possible experiment for short demos. It sleeps after inactivity. Before deploying, add a production server, explicit trusted hosts, authentication, upload and duration limits, and bounded processing. A hosted version would send recordings to the server.
