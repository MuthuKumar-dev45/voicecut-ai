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
- Uploaded recordings are decoded locally in temporary files. The default Python launcher binds to loopback. Use Docker for a password-protected hosted instance.
- Run `python smoke_test.py` from the project root after setup. It checks demo speech detection, WAV export and a ZIP with two MP3 files.

## Instabox deployment

Use a dedicated sandbox with Docker Compose and a free port 10000. Run the following from the repository root on the sandbox. Keep the generated password in a password manager. Never commit .env or share it in an issue.

```sh
umask 077
test -e .env || python3 -c 'import secrets; print("VOICECUT_PASSWORD="+secrets.token_urlsafe(32))' > .env
docker compose up -d --build --wait
curl -f http://localhost:10000/healthz
instabox-port publish 10000 --public
```

Open the returned HTTPS URL and sign in using **voicecut** and the value from .env. Use HTTPS only and prevent direct external access to the unencrypted container port. The health endpoint returns only a status. Browser Basic authentication is shared by all tabs. Use a private window and close it after editing on a shared computer.

Hosted mode sends media to the server. Only upload files you trust. The editor limits uploads to 512 MiB and 30 minutes each, with up to 20 tracks and 60 minutes per export. Use up to 60 minutes of source audio in one browser session. Large sessions need a desktop browser with spare memory. Video inputs export only their audio. One job runs at a time. More jobs receive HTTP 429. The editor sends 1 MiB parts with retry support and processes overlapping 30-second windows. Single and combined WAV downloads are built directly in the browser. Keep the tab open. Temporary files are removed when the transfer closes or after about 15 minutes of inactivity. No project history is saved. The original single-request endpoints remain limited for compatibility with older clients. The server must be awake for processing. A restart policy cannot wake a suspended sandbox.

For updates, fetch and check out the reviewed commit, then run `docker compose up -d --build --wait`. To rotate access, replace the password in .env with a fresh random value (at least 20 printable ASCII characters) and recreate the container. To take the site down, run `instabox-port unpublish 10000` and `docker compose down`.

For local testing without Docker, run `python hosted_test.py`. Local mode keeps its original limits and needs no password.
