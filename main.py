import os
from urllib.parse import urlencode
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse, FileResponse
import httpx

load_dotenv()

app = FastAPI()

CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI")

# Temporary in-memory storage for testing (replace with a database later)
TOKENS = {}


@app.get("/")
def home():
    return FileResponse("index.html")

@app.get("/status")
def status():
    return {
        "connected": bool(TOKENS.get("access_token")),
        "display_name": TOKENS.get("display_name"),
    }

@app.get("/login")
def login():
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": "playlist-modify-public playlist-modify-private",
    }
    auth_url = f"https://accounts.spotify.com/authorize?{urlencode(params)}"
    return RedirectResponse(auth_url)


@app.get("/callback")
async def callback(code: str):
    # 1. Exchange the authorization code for an access token
    async with httpx.AsyncClient() as client:
        token_res = await client.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            auth=(CLIENT_ID, CLIENT_SECRET),
        )

    if token_res.status_code != 200:
        raise HTTPException(status_code=400, detail=token_res.text)

    token_data = token_res.json()
    TOKENS["access_token"] = token_data["access_token"]
    TOKENS["refresh_token"] = token_data.get("refresh_token")

    # 2. Verify the token works by fetching your Spotify profile
    async with httpx.AsyncClient() as client:
        me_res = await client.get(
            "https://api.spotify.com/v1/me",
            headers={"Authorization": f"Bearer {TOKENS['access_token']}"},
        )

    profile = me_res.json()
    TOKENS["display_name"] = profile.get("display_name", "Spotify User")
    return RedirectResponse(url="/")


@app.get("/create-test-playlist")
async def create_test_playlist():
    access_token = TOKENS.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=401,
            detail="Not logged in. Visit http://127.0.0.1:8000/login first.",
        )

    headers = {"Authorization": f"Bearer {access_token}"}

    async with httpx.AsyncClient() as client:
        # 1. Search for a track
        search_res = await client.get(
            "https://api.spotify.com/v1/search",
            headers=headers,
            params={"q": "Daft Punk Get Lucky", "type": "track", "limit": 1},
        )
        if search_res.status_code != 200:
            raise HTTPException(status_code=search_res.status_code, detail=search_res.text)

        items = search_res.json().get("tracks", {}).get("items", [])
        if not items:
            raise HTTPException(status_code=404, detail="Track not found")

        track = items[0]
        track_uri = track["uri"]

        # 2. Create a new private playlist
        create_res = await client.post(
            "https://api.spotify.com/v1/me/playlists",
            headers=headers,
            json={
                "name": "My First API Mix",
                "description": "Created from my FastAPI app",
                "public": False,
            },
        )
        if create_res.status_code not in (200, 201):
            raise HTTPException(status_code=create_res.status_code, detail=create_res.text)

        playlist = create_res.json()
        playlist_id = playlist["id"]

        # 3. Add the track to the playlist
        add_res = await client.post(
            f"https://api.spotify.com/v1/playlists/{playlist_id}/items",
            headers=headers,
            json={"uris": [track_uri]},
        )
        if add_res.status_code not in (200, 201):
            raise HTTPException(status_code=add_res.status_code, detail=add_res.text)

    return {
        "status": "Playlist created!",
        "playlist_name": playlist["name"],
        "playlist_url": playlist["external_urls"]["spotify"],
        "added_track": f"{track['artists'][0]['name']} - {track['name']}",
    }


import re
# ... existing imports ...

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

def extract_video_id(url: str) -> str | None:
    match = re.search(r"(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})", url)
    return match.group(1) if match else None


def parse_tracklist(description: str) -> list[str]:
    tracks = []
    # Matches lines with timestamps like 00:00, 3:45, or 1:04:22
    pattern = re.compile(r"^\s*(?:\d{1,2}:)?\d{1,2}:\d{2}\s*[-–—|]?\s*(.+)$")

    for line in description.splitlines():
        match = pattern.match(line)
        if match:
            raw_track = match.group(1).strip()
            # Strip common noise like (Official Video), [Lyrics], etc.
            clean_track = re.sub(r"[\(\[].*?[\)\]]", "", raw_track).strip()
            if clean_track:
                tracks.append(clean_track)
    return tracks


@app.get("/youtube-to-spotify")
async def youtube_to_spotify(url: str):
    access_token = TOKENS.get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=401,
            detail="Not logged in. Visit http://127.0.0.1:8000/login first.",
        )

    video_id = extract_video_id(url)
    if not video_id:
        raise HTTPException(status_code=400, detail="Invalid YouTube URL.")

    async with httpx.AsyncClient() as client:
        # 1. Fetch video title and description from YouTube
        yt_res = await client.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet", "id": video_id, "key": YOUTUBE_API_KEY},
        )
        if yt_res.status_code != 200:
            raise HTTPException(status_code=yt_res.status_code, detail=yt_res.text)

        yt_items = yt_res.json().get("items", [])
        if not yt_items:
            raise HTTPException(status_code=404, detail="YouTube video not found.")

        snippet = yt_items[0]["snippet"]
        video_title = snippet["title"]
        description = snippet.get("description", "")

        # 2. Extract tracklist from description
        tracks = parse_tracklist(description)
        if not tracks:
            return {
                "status": "No timestamped tracklist found in description.",
                "video_title": video_title,
                "next_step": "This video will need Milestone 4 (audio fingerprinting).",
            }

        # 3. Search each track on Spotify
        headers = {"Authorization": f"Bearer {access_token}"}
        matched_uris = []
        matched_names = []
        unmatched = []

        for query in tracks:
            search_res = await client.get(
                "https://api.spotify.com/v1/search",
                headers=headers,
                params={"q": query, "type": "track", "limit": 1},
            )
            if search_res.status_code == 200:
                items = search_res.json().get("tracks", {}).get("items", [])
                if items:
                    track = items[0]
                    matched_uris.append(track["uri"])
                    matched_names.append(f"{track['artists'][0]['name']} - {track['name']}")
                else:
                    unmatched.append(query)
            else:
                unmatched.append(query)

        if not matched_uris:
            raise HTTPException(status_code=404, detail="None of the tracks matched on Spotify.")

        # 4. Create the Spotify playlist
        create_res = await client.post(
            "https://api.spotify.com/v1/me/playlists",
            headers=headers,
            json={
                "name": video_title[:100],
                "description": f"Imported from YouTube: {url}",
                "public": False,
            },
        )
        if create_res.status_code not in (200, 201):
            raise HTTPException(status_code=create_res.status_code, detail=create_res.text)

        playlist = create_res.json()
        playlist_id = playlist["id"]

        # 5. Add matched tracks in batches of 100
        for i in range(0, len(matched_uris), 100):
            batch = matched_uris[i : i + 100]
            add_res = await client.post(
                f"https://api.spotify.com/v1/playlists/{playlist_id}/items",
                headers=headers,
                json={"uris": batch},
            )
            if add_res.status_code not in (200, 201):
                raise HTTPException(status_code=add_res.status_code, detail=add_res.text)

    return {
        "status": "Success!",
        "playlist_url": playlist["external_urls"]["spotify"],
        "added_count": len(matched_uris),
        "unmatched_count": len(unmatched),
        "added_tracks": matched_names,
        "unmatched_tracks": unmatched,
    }

