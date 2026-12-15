"""testenv/trial/tester.md: the brief's `agents-md` block reads the trial repository's AGENTS.md
as the person, from a stub of GitLab's API.

Out of test_trial_tester_brief.py (#495): that module is marked repo_wide as a whole, and a test
that opens a port is never repo_wide (test_repo_wide_marks.py), so this one runs in ee-install only.
"""

from __future__ import annotations

from test_trial_tester_brief import PERSON_GL, _stand, bash, block


def test_the_agents_md_block_reads_it_as_the_person(tmp_path):
    import http.server
    import threading
    env = _stand(tmp_path)
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append((self.path, self.headers.get("PRIVATE-TOKEN")))
            ok = self.path == "/api/v4/projects/ee-trial%2Ftrial-t1/repository/files/AGENTS.md/raw"
            body = b"- install: `npm ci`\n" if ok else b"no"
            self.send_response(200 if ok else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert bash(block("person-token"), {**env, "FORGE": "gitlab"}).returncode == 0
        r = bash(block("agents-md"), {**env, "FORGE": "gitlab", "GITLAB_URL": f"http://127.0.0.1:{srv.server_port}",
                                      "REPO": "ee-trial/trial-t1"})
    finally:
        srv.shutdown()
    assert r.returncode == 0, r.stderr
    assert r.stdout == "- install: `npm ci`\n\n"
    assert seen == [("/api/v4/projects/ee-trial%2Ftrial-t1/repository/files/AGENTS.md/raw", PERSON_GL)]
    assert PERSON_GL not in block("agents-md")
