# YouTube Mix to Spotify

A lightweight, zero-cost web app that converts multi song YouTube compilations (lo-fi mixes, DJ sets, indie playlists, study streams) into ready to play Spotify playlists without using LLMs or paid audio recognition APIs.

## Why I Built This

YouTube is great for finding new songs and is full of great music compilations where dozens of tracks are stitched into a single video. Getting those songs into a daily Spotify rotation is usually a tedious manual process especially when the uploader didn't include timestamps in the description.

I built this tool to automate the entire workflow:

1. **Fast & Free First:** Parse timestamped tracklists directly from the video description using deterministic regex rules (zero LLM token costs).
2. **Audio Fallback:** When a video has no tracklist, automatically download the audio stream, slice short clips, and identify the songs via audio fingerprinting.
3. **One-Click Export:** Match the tracks against Spotify's catalog, create a private playlist, and clearly surface any unmatched songs so nothing fails silently.


## How It Works

1. **YouTube Metadata Fetch:** Extracts the 11-character video ID and calls the YouTube Data API v3 (`videos.list`) to pull the video title and description.
2. **Track Extraction (Two-Stage Pipeline):**
   * **Stage A (Text):** Scans the description for timestamped lines (`MM:SS` or `HH:MM:SS`), strips common noise like `(Official Video)` or `[Lyrics]`, and builds a clean query list.
   * **Stage B (Audio Fallback):** If no tracklist is found, downloads the audio-only stream via `yt-dlp`, slices 12-second clips every 60 seconds with `ffmpeg`, identifies each clip using `shazamio`, and deduplicates consecutive matches. Temporary audio files are deleted automatically.
3. **Spotify Export:** Authenticates via OAuth 2.0 (Authorization Code Flow), searches each track on Spotify, creates a new private playlist (`POST /v1/me/playlists`), and batch-adds the matched track URIs (`POST /v1/playlists/{id}/items`).

---

## Tech Stack

* **Backend:** Python 3.11+, FastAPI, Uvicorn, HTTPX
* **Frontend:** Vanilla HTML/CSS/JS (`index.html` served directly by FastAPI)
* **Audio Pipeline:** `yt-dlp`, `ffmpeg` / `ffprobe`, `shazamio`
* **APIs:** Spotify Web API, YouTube Data API v3

---

## Prerequisites

* **Python 3.11+**
* **FFmpeg** installed and available in your system `PATH`:

  ```powershell
  # Windows (PowerShell)
  winget install Gyan.FFmpeg
  ```

  Verify installation with `ffmpeg -version` (restart your terminal after installing).
* **Spotify Developer Account:** Create an app in the [Spotify Developer Dashboard](https://developer.spotify.com/dashboard).
  * Set the Redirect URI to `http://127.0.0.1:8000/callback` *(Note: Spotify requires `127.0.0.1` for local loopback URIs; `localhost` is not accepted).*
* **Google Cloud API Key (Free):** Enable **YouTube Data API v3** in the Google Cloud Console and generate an API key (no billing account required; free tier includes 10,000 units/day).

---

## Setup & Installation

### 1. Clone & Create a Virtual Environment

```bash
git clone <your-repo-url>
cd spotify-mix-app
python -m venv venv
```

Activate the environment:

* **Windows (PowerShell):** `venv\Scripts\activate`
* **Mac/Linux:** `source venv/bin/activate`

### 2. Install Dependencies

```bash
pip install fastapi uvicorn httpx python-dotenv yt-dlp shazamio
```

### 3. Configure Environment Variables

Create a `.env` file in the project root (make sure `.env` is in your `.gitignore`):

```env
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8000/callback
YOUTUBE_API_KEY=your_youtube_api_key
```

---

## Running the App

Start the local FastAPI server:

```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

1. Open **`http://127.0.0.1:8000/`** in your browser.
2. Click **Connect Spotify** and authorize the app (`playlist-modify-public` and `playlist-modify-private` scopes).
3. Paste any YouTube compilation URL and click **Generate**.
4. Once complete, click **Open in Spotify** to view your new playlist, or review any unmatched tracks listed in the UI.

---

## Notes & Future Roadmap

* **In-Memory Tokens:** Access tokens are currently stored in memory (`TOKENS` dict). Restarting `uvicorn` clears the session—just click **Connect Spotify** again.
* **Planned Improvements:**
  * Add **SQLite caching** keyed by YouTube video ID so previously processed compilations don't need to be re-fingerprinted.
  * Add a **top-comments scraping fallback** (`commentThreads.list`) before triggering audio downloads.
  * Add a **preview & edit step** in the UI to uncheck mismatched tracks before creating the playlist.
  * Expand export support to Apple Music (MusicKit).
