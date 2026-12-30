"""Tests for Hayula Video Studio: engine, CLI, real MP4/3D/montage renders, skills & Dashboard endpoints."""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from hayula import video_studio as vs
from hayula.cli import main as cli_main
from hayula.dashboard.server import Dashboard, build_server
from hayula.skills import SkillRegistry

TOKEN = "video-test-token"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _has_playwright_browser() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            b = vs._launch_chromium(pw)
            b.close()
        return True
    except Exception:
        return False


HAS_BROWSER = _has_playwright_browser()


def test_doctor_and_templates():
    doc = vs.doctor()
    assert "ready" in doc and "tools" in doc and "ai_hooks" in doc
    tpls = vs.list_templates()
    ids = {t["id"] for t in tpls}
    assert {"motion-promo-ar", "motion-promo-en", "social-short-9x16", "cinema-3d-scene", "montage-project", "hyperframes-starter"} <= ids


def test_init_all_templates_and_skills_registered(tmp_path: Path):
    for tpl in vs.list_templates():
        res = vs.init_project(tmp_path, f"proj-{tpl['id']}", template_id=tpl["id"], title="اختبار هيولى")
        assert res["ok"] is True
        pdir = tmp_path / res["path"]
        assert (pdir / "project.json").is_file()
        assert (pdir / "index.html").is_file()
        assert (pdir / "settings.js").is_file()
        assert (pdir / "sync-audio.mjs").is_file()
        if tpl["id"] == "montage-project":
            assert (pdir / "edit_plan.json").is_file()

    reg = SkillRegistry.from_config({})
    for name in ("video-making", "video-3d-director", "video-montage", "hyperframes-studio"):
        sk = reg.get(name)
        assert sk is not None, f"Missing builtin skill {name}"
        assert len(sk.instructions()) > 200
    assert "scripts/validate.py" in reg.get("video-making").files()


@pytest.mark.skipif(not (HAS_FFMPEG and HAS_BROWSER), reason="requires ffmpeg and headless chromium/playwright")
def test_end_to_end_motion_and_3d_render_and_validator(tmp_path: Path):
    # 1. Arabic RTL Motion Graphics project -> Look-Test Still -> MP4 -> QA Validator
    promo = vs.init_project(
        tmp_path,
        "arabic-launch",
        template_id="motion-promo-ar",
        aspect="720p",
        lang="ar",
        title="إطلاق استوديو هيولى",
        duration=1.2,
        fps=10,
    )
    proj_dir = tmp_path / promo["path"]

    still = vs.render_look_test(proj_dir, proj_dir / "renders" / "look.png", time_s=0.6)
    assert still["ok"] and Path(still["output"]).stat().st_size > 5_000

    mp4_path = proj_dir / "renders" / "promo.mp4"
    rendered = vs.render_html_video(proj_dir, mp4_path, engine="playwright", duration=1.2, fps=10)
    assert rendered["ok"] and mp4_path.is_file()

    qa = vs.verify_video(mp4_path, expected_width=1280, expected_height=720, contact_sheet_out=proj_dir / "renders" / "qa.png")
    assert qa["valid"] is True, qa["issues"]
    assert qa["motion_score"] is not None and qa["motion_score"] >= 0.5
    assert Path(qa["contact_sheet"]).is_file()

    # Run bundled skill validator script directly
    validator = Path(__file__).resolve().parent.parent / "hayula" / "builtin_skills" / "video-making" / "scripts" / "validate.py"
    v_res = subprocess.run([sys.executable, str(validator), "--json", str(mp4_path)], capture_output=True, text=True)
    assert v_res.returncode == 0, v_res.stderr
    assert json.loads(v_res.stdout)["valid"] is True

    # 2. Pure-code 3D Cinema scene (no Blender) -> MP4 -> motion QA
    film = vs.init_project(tmp_path, "code-3d", template_id="cinema-3d-scene", aspect="720p", duration=1.0, fps=10)
    film_dir = tmp_path / film["path"]
    film_mp4 = film_dir / "renders" / "cinema.mp4"
    r3d = vs.render_html_video(film_dir, film_mp4, engine="playwright", duration=1.0, fps=10)
    assert r3d["ok"] and film_mp4.is_file()
    qa3d = vs.verify_video(film_mp4, expected_width=1280, expected_height=720)
    assert qa3d["valid"] is True, qa3d["issues"]
    assert qa3d["motion_score"] >= 0.5


@pytest.mark.skipif(not HAS_FFMPEG, reason="requires ffmpeg/ffprobe")
def test_montage_silence_cut_captions_and_filmstrip(tmp_path: Path):
    proj = vs.init_project(tmp_path, "my-edit", template_id="montage-project", aspect="720p", lang="ar")
    pdir = tmp_path / proj["path"]
    raw_clip = pdir / "raw" / "clip1.mp4"

    # Synthesize a 3.0s test clip with tone (0..1s), silence (1..2s), tone (2..3s)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", "testsrc=duration=3:size=640x360:rate=24",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1",
        "-f", "lavfi", "-i", "sine=frequency=660:duration=1",
        "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]",
        "-map", "0:v", "-map", "[a]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(raw_clip),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr

    # Detect & auto-cut middle silence
    clean_clip = pdir / "raw" / "clip1_clean.mp4"
    cut = vs.auto_cut_silence(raw_clip, clean_clip, noise_db=-30.0, min_silence_s=0.4, pad_s=0.05)
    assert cut["ok"] and cut["changed"] is True
    assert cut["removed_duration"] >= 0.5
    assert vs.probe_media(clean_clip)["duration"] < 2.5

    # Write Arabic SRT captions and assemble via edit_plan.json with cinematic color grade
    vs.write_srt([{"start": 0.1, "end": 1.6, "text": "هيولى مونتاج ذكي"}], pdir / "captions" / "subs.srt")
    plan = {
        "schema": "hayula-montage-v1",
        "width": 640,
        "height": 360,
        "fps": 24,
        "lang": "ar",
        "color_grade": "cinematic",
        "clips": [{"source": "raw/clip1_clean.mp4", "start": 0.0, "end": None, "speed": 1.0}],
        "captions_srt": "captions/subs.srt",
    }
    plan_file = pdir / "edit_plan.json"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    out_mp4 = pdir / "renders" / "montage.mp4"
    assembled = vs.montage_assemble(plan_file, out_mp4)
    assert assembled["ok"] and out_mp4.is_file()
    assert assembled["width"] == 640 and assembled["height"] == 360

    strip = vs.extract_filmstrip(out_mp4, pdir / "renders" / "strip.png", cols=2, rows=2, tile_width=240)
    assert strip["ok"] and Path(strip["output"]).is_file()


def test_cli_video_doctor_and_templates(capsys):
    assert cli_main(["video", "doctor", "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert "tools" in doc
    assert cli_main(["video", "templates", "--json"]) == 0
    tpls = json.loads(capsys.readouterr().out)
    assert len(tpls) >= 6


def _req(port, method, path, body=None, token=TOKEN):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Host": f"127.0.0.1:{port}"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if body is not None:
        h["Content-Type"] = "application/json"
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    return r.status, r.read(), dict(r.getheaders())


def test_dashboard_video_studio_endpoints_and_security(isolated_home):
    app = Dashboard(token=TOKEN)
    server = build_server(app, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        # Auth enforcement
        assert _req(port, "GET", "/api/video/status", token=None)[0] == 401
        st, body, _ = _req(port, "GET", "/api/video/status")
        assert st == 200
        data = json.loads(body)
        assert len(data["templates"]) >= 6

        # Create project via API
        st, body, _ = _req(port, "POST", "/api/video/projects", {
            "name": "dash-promo",
            "template": "motion-promo-ar",
            "aspect": "720p",
            "lang": "ar",
            "title": "تجربة لوحة التحكم",
            "duration": 1.0,
            "fps": 10,
        })
        assert st == 200, body
        proj_path = json.loads(body)["path"]
        assert proj_path == "videos/dash-promo"

        # Read project & preview_html
        st, body, _ = _req(port, "GET", f"/api/video/project?path={proj_path}")
        assert st == 200
        proj = json.loads(body)
        assert "window.HAYULA_SETTINGS" in proj["settings_js"]
        assert "تجربة لوحة التحكم" in proj["preview_html"]

        # Edit settings.js & reject disallowed filenames or path traversal
        new_settings = proj["settings_js"].replace("تجربة لوحة التحكم", "عنوان محدث")
        assert _req(port, "POST", "/api/video/project/settings", {"path": proj_path, "file": "settings.js", "content": new_settings})[0] == 200
        assert _req(port, "POST", "/api/video/project/settings", {"path": proj_path, "file": "index.html", "content": "x"})[0] == 400
        assert _req(port, "GET", "/api/video/project?path=..")[0] == 403
        assert _req(port, "GET", "/api/video/media?path=../../etc/passwd")[0] in (403, 404)
        assert _req(port, "GET", f"/api/video/media?path={proj_path}/settings.js")[0] == 403  # non-media extension blocked

        # Trigger a real Look-Test still render job via Dashboard API when browser is available
        if HAS_BROWSER:
            st, body, _ = _req(port, "POST", "/api/video/render", {"kind": "still", "path": proj_path, "at": 0.5})
            assert st == 200, body
            job_id = json.loads(body)["job_id"]
            job = None
            for _ in range(120):
                st, body, _ = _req(port, "GET", f"/api/video/jobs/{job_id}")
                assert st == 200
                job = json.loads(body)
                if job["status"] in ("completed", "error"):
                    break
                time.sleep(0.1)
            assert job and job["status"] == "completed", job
            out_rel = job["result"]["output_rel"]
            st, img_bytes, hdrs = _req(port, "GET", f"/api/video/media?path={out_rel}")
            assert st == 200 and hdrs["Content-Type"] == "image/png" and img_bytes.startswith(b"\x89PNG")
    finally:
        server.shutdown()
        server.server_close()
