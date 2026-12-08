#!/usr/bin/env python3
"""f02_github.py — F02 KROEGER : executeur GitHub Actions cote bot.

Declenche le workflow `.github/workflows/f02_clip.yml` (matrix, 1 job/clip),
suit son avancement, et rend un resultat. En cas d'echec d'un job, signale
l'echec pour que le bot DEMANDE la permission de basculer sur Modal.

Usage (appele par le bot) :
    gh = GithubExecutor(token, "gyutedy/MURUS")
    gh.run(payload, vod_url, chat_id)  -> dict

Prerequis : un token GitHub avec le scope `workflow` (ou `repo`), cote secret.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

API = "https://api.github.com"
WORKFLOW_FILE = "f02_clip.yml"


class GithubError(RuntimeError):
    pass


class GithubExecutor:
    def __init__(self, token: str, repo: str, ref: str = "main"):
        self.token = token
        self.repo = repo
        self.ref = ref

    def _req(self, method: str, path: str, data: dict | None = None):
        url = API + path
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        })
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}

    def _clips_for_workflow(self, payload: dict, vod_url: str):
        """Transforme le JSON murus-v2-gemini en liste compacte pour le workflow."""
        import sys, os
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import f02_core
        tasks = f02_core.build_tasks(payload, vod_url)
        return [{
            "clip_id": t["clip_id"], "rank": t["rank"],
            "start": t["start"], "end": t["end"],
            "title_en": t["title_en"], "title_fr": t["title_fr"],
        } for t in tasks]

    def dispatch(self, payload: dict, vod_url: str, chat_id: str) -> int:
        """Declenche le workflow. Rend l'id du run declenche."""
        clips = self._clips_for_workflow(payload, vod_url)
        before = self._latest_run_id()
        self._req("POST", f"/repos/{self.repo}/actions/workflows/{WORKFLOW_FILE}/dispatches", {
            "ref": self.ref,
            "inputs": {
                "vod_url": vod_url,
                "clips_json": json.dumps(clips, ensure_ascii=False),
                "telegram_chat": str(chat_id),
            },
        })
        # retrouver le run qu'on vient de creer
        for _ in range(20):
            time.sleep(3)
            rid = self._latest_run_id()
            if rid and rid != before:
                return rid
        raise GithubError("workflow declenche mais run introuvable")

    def _latest_run_id(self):
        try:
            data = self._req("GET", f"/repos/{self.repo}/actions/workflows/{WORKFLOW_FILE}/runs?per_page=1")
            runs = data.get("workflow_runs") or []
            return runs[0]["id"] if runs else None
        except Exception:
            return None

    def wait(self, run_id: int, timeout_s: int = 3600, poll_s: int = 15):
        """Attend la fin du run. Rend {status, conclusion, jobs_ok, jobs_failed, url}."""
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            data = self._req("GET", f"/repos/{self.repo}/actions/runs/{run_id}")
            status = data.get("status")
            if status == "completed":
                conclusion = data.get("conclusion")
                jobs = self._req("GET", f"/repos/{self.repo}/actions/runs/{run_id}/jobs")
                ok = sum(1 for j in jobs.get("jobs", []) if j.get("conclusion") == "success")
                failed = sum(1 for j in jobs.get("jobs", []) if j.get("conclusion") == "failure")
                return {
                    "status": status,
                    "conclusion": conclusion,
                    "jobs_ok": ok,
                    "jobs_failed": failed,
                    "url": data.get("html_url"),
                }
            time.sleep(poll_s)
        return {"status": "timeout", "conclusion": None, "jobs_ok": 0, "jobs_failed": 0, "url": None}


def run(payload: dict, vod_url: str, chat_id: str, token: str, repo: str,
        ref: str = "main", wait_done: bool = True) -> dict:
    """Point d'entree : declenche + (optionnel) attend. Rend le resultat."""
    gh = GithubExecutor(token, repo, ref)
    run_id = gh.dispatch(payload, vod_url, chat_id)
    if not wait_done:
        return {"engine": "github", "run_id": run_id, "status": "dispatched"}
    res = gh.wait(run_id)
    res["engine"] = "github"
    res["run_id"] = run_id
    return res
