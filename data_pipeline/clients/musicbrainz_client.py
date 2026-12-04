import requests
import time
import threading

BASE_URL = "https://musicbrainz.org/ws/2/"

HEADERS = {
    "User-Agent": "MusicConnectionEngine/0.1 (wpeytonbell@gmail.com)"
}

# MusicBrainz requests should be spaced at least
# one second apart to respect API rate limits.

MIN_REQUEST_INTERVAL = 1.2

_request_lock = threading.Lock()
_last_request_time = 0.0


def wait_for_rate_limit():
    global _last_request_time

    with _request_lock:
        elapsed = time.monotonic() - _last_request_time
        remaining = MIN_REQUEST_INTERVAL - elapsed

        if remaining > 0:
            time.sleep(remaining)

        _last_request_time = time.monotonic()



def make_request(url, params):
    for attempt in range(3):
        try:
            wait_for_rate_limit()

            response = requests.get(
                url,
                headers=HEADERS,
                params=params,
                timeout=15
            )

            if response.status_code in (429, 503):
                if attempt < 2:
                    wait_time = 2 ** (attempt + 1)
                    print(f"Temporary API error. Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                    continue

            response.raise_for_status()
            return response.json()

        except requests.RequestException as error:
            if attempt == 2:
                print(f"Request failed: {error}")
                return None

            time.sleep(2 ** (attempt + 1))

    return None


def search_artist(name):
    url = f"{BASE_URL}artist/"

    params = {
        "query": f'artist:"{name}"',
        "fmt": "json",
        "limit": 5
    }

    return make_request(url, params)


def get_artist_details(artist_id):
    url = f"{BASE_URL}artist/{artist_id}"

    params = {
        "inc": "genres+artist-rels+url-rels",
        "fmt": "json"
    }

    return make_request(url, params)


def get_artist_albums(artist_id):
    url = f"{BASE_URL}release-group/"
    all_albums = []
    offset = 0
    limit = 100

    while True:
        params = {
            "artist": artist_id,
            "type": "album",
            "fmt": "json",
            "limit": limit,
            "offset": offset
        }

        data = make_request(url, params)

        if data is None:
            print("Unable to retrieve complete album list.")
            return None

        albums = data.get("release-groups", [])
        all_albums.extend(albums)

        total = data.get("release-group-count", 0)

        if len(all_albums) >= total or not albums:
            break

        offset += len(albums)

    return {
        "release-group-count": total,
        "release-groups": all_albums
    }


def get_album_details(album_id):
    url = f"{BASE_URL}release-group/{album_id}"

    params = {
        "inc": "genres+tags+artist-credits",
        "fmt": "json"
    }

    return make_request(url, params)

def search_album(title, artist):
    url = f"{BASE_URL}release-group/"

    params = {
        "query": f'releasegroup:"{title}" AND artist:"{artist}"',
        "fmt": "json",
        "limit": 10
    }

    return make_request(url, params)



if __name__ == "__main__":
    artist_id = "6514cffa-fbe0-4965-ad88-e998ead8a82a"

    results = get_artist_albums(artist_id)

    if results:
        print("Total release groups:", results.get("release-group-count", 0))
        print("Albums retrieved:", len(results.get("release-groups", [])))

        for album in results.get("release-groups", []):
            if "zombie" in album.get("title", "").lower():
                print("\nTitle:", album.get("title"))
                print("Release:", album.get("first-release-date"))
                print("Secondary Types:", album.get("secondary-types", []))
                print("MusicBrainz ID:", album.get("id"))
                print("-" * 40)
    else:
        print("Unable to retrieve album information.")
