"""Locust load test mirroring the Week 15 6-operation MNP API workload mix."""

from __future__ import annotations

import os
import random
import threading

import requests
from locust import HttpUser, between, events, task

USER_EMAIL = os.getenv("LOCUST_USER_EMAIL", "minh.nguyen@example.com")
USER_PASSWORD = os.getenv("LOCUST_USER_PASSWORD", "UserDemo123!")

SAMPLE_MEDIA_FILES = (
    "sintel-sample.mp4",
    "big-buck-bunny-sample.mp4",
    "tears-of-steel-sample.mp4",
)

_CTX_LOCK = threading.Lock()
_SHARED_CTX: dict | None = None


def _bootstrap_context(host: str) -> dict:
    base = host.rstrip("/")
    sess = requests.Session()

    login_res = sess.post(
        f"{base}/api/v1/auth/login",
        json={"email": USER_EMAIL, "password": USER_PASSWORD},
        timeout=10,
    )
    login_res.raise_for_status()
    token = login_res.json()["accessToken"]
    headers = {"Authorization": f"Bearer {token}"}

    movie_ids: list[str] = []
    playable_ids: list[str] = []
    genre_slugs: list[str] = []

    movies_res = sess.get(f"{base}/api/v1/movies?page=1&limit=100", timeout=10)
    movies_res.raise_for_status()
    for item in movies_res.json().get("items", []):
        mid = item["id"]
        movie_ids.append(mid)
        if item.get("hasVideo"):
            playable_ids.append(mid)

    genres_res = sess.get(f"{base}/api/v1/genres", timeout=10)
    if genres_res.ok:
        genre_slugs = [g["slug"] for g in genres_res.json().get("items", []) if g.get("slug")]

    fav_playable_ids: list[str] = []
    fav_res = sess.get(f"{base}/api/v1/me/favorites?page=1&limit=50", headers=headers, timeout=10)
    if fav_res.ok:
        playable_set = set(playable_ids)
        for item in fav_res.json().get("items", []):
            mid = item.get("movieId") or (item.get("movie") or {}).get("id")
            if mid and mid in playable_set:
                fav_playable_ids.append(mid)

    progress_targets = fav_playable_ids or playable_ids or movie_ids
    return {
        "token": token,
        "movie_ids": movie_ids,
        "genre_slugs": genre_slugs,
        "progress_targets": progress_targets,
    }


def _get_context(host: str) -> dict:
    global _SHARED_CTX
    if _SHARED_CTX is not None:
        return _SHARED_CTX
    with _CTX_LOCK:
        if _SHARED_CTX is None:
            _SHARED_CTX = _bootstrap_context(host)
    return _SHARED_CTX


@events.test_start.add_listener
def _on_test_start(environment, **_kwargs) -> None:
    global _SHARED_CTX
    host = environment.host or "http://backend:5000"
    with _CTX_LOCK:
        _SHARED_CTX = _bootstrap_context(host)


class MnpApiUser(HttpUser):
    """Simulates realistic mixed user traffic across catalog, AI, progress, and media."""

    wait_time = between(0.1, 0.4)

    def on_start(self) -> None:
        self.ctx = _get_context(self.host)
        self.auth_headers = {"Authorization": f"Bearer {self.ctx['token']}"}

    @task(25)
    def catalog_list(self) -> None:
        slugs = self.ctx["genre_slugs"]
        if slugs and random.random() < 0.4:
            url = f"/api/v1/movies?page=1&limit=20&genre={random.choice(slugs)}"
        else:
            url = "/api/v1/movies?page=1&limit=20&sort=release_year_desc"
        self.client.get(url, name="/api/v1/movies")

    @task(20)
    def catalog_detail(self) -> None:
        movie_id = random.choice(self.ctx["movie_ids"])
        self.client.get(f"/api/v1/movies/{movie_id}", name="/api/v1/movies/[id]")

    @task(20)
    def similar_movies(self) -> None:
        movie_id = random.choice(self.ctx["movie_ids"])
        self.client.get(f"/api/v1/movies/{movie_id}/similar?limit=10", name="/api/v1/movies/[id]/similar")

    @task(15)
    def personal_recommendations(self) -> None:
        self.client.get(
            "/api/v1/me/recommendations?limit=10",
            headers=self.auth_headers,
            name="/api/v1/me/recommendations",
        )

    @task(10)
    def watch_progress(self) -> None:
        movie_id = random.choice(self.ctx["progress_targets"])
        self.client.put(
            f"/api/v1/me/watch-progress/{movie_id}",
            headers=self.auth_headers,
            json={"positionSeconds": random.randint(10, 20), "completed": False},
            name="/api/v1/me/watch-progress/[id]",
        )

    @task(10)
    def media_range_206(self) -> None:
        fname = random.choice(SAMPLE_MEDIA_FILES)
        with self.client.get(
            f"/media/{fname}",
            headers={"Range": "bytes=0-65535"},
            name="/media/[file] (206)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 206:
                resp.success()
            else:
                resp.failure(f"Expected HTTP 206, got {resp.status_code}")
