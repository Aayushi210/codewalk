"""Checks that the guide says what the code really does."""
import io
import json
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from codewalk import ai
from codewalk.cli import main
from codewalk.guide import build_guide
from codewalk.link import build
from codewalk.pipeline import explain
from codewalk.render import render
from codewalk.scan import scan
from codewalk.source import SourceError, open_source, read_link
from codewalk.web import app

SAMPLE = str(Path(__file__).parent.parent / "sample" / "splitmate")


def guide_for(folder, files):
    for path, text in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text)
    found, notes = scan(folder)
    return build_guide(build("demo", found, notes))


def names(guide, path):
    journey = next(j for j in guide["journeys"] if f"{j['method']} {j['path']}" == path)
    return [s["name"] for s in journey["stops"]]


def test_sample_request_is_followed_from_click_to_database():
    guide = explain(SAMPLE)
    assert names(guide, "GET /api/groups/{group_id}/settlement") == [
        "submitExpense", "showSettlement", "getSettlement", "read_settlement", "require_group", "find_group",
        "connect", "list_expenses", "compute_balances", "split_equally", "settle_up"]
    layers = {n["label"]: n["layer"] for n in guide["nodes"]}
    assert layers["app.js"] == layers["api.js"] == "ui"
    assert layers["main.py"] == "api" and layers["settle.py"] == "logic" and layers["SQLite"] == "outside"


def test_express_project(tmp_path):
    guide = guide_for(tmp_path, {
        "server.js": "const express = require('express');\nconst users = require('./routes/users');\nconst app = express();\napp.use('/api/users', users);\napp.listen(3000);\n",
        "routes/users.js": "const { findUser } = require('../services/userService');\nconst router = require('express').Router();\nrouter.get('/:id', async (req, res) => {\n  res.json(await findUser(req.params.id));\n});\nmodule.exports = router;\n",
        "services/userService.js": "// Finds one user.\nasync function findUser(id) {\n  return { id };\n}\nmodule.exports = { findUser };\n"})
    assert names(guide, "GET /api/users/:id") == ["GET /:id", "findUser"]


def test_aspnet_project_with_interface(tmp_path):
    guide = guide_for(tmp_path, {
        "Controllers/OrdersController.cs": 'using Microsoft.AspNetCore.Mvc;\n[ApiController]\n[Route("api/[controller]")]\npublic class OrdersController : ControllerBase\n{\n    private readonly IOrderService _service;\n    public OrdersController(IOrderService service) { _service = service; }\n\n    [HttpGet("{id}")]\n    public async Task<IActionResult> GetOrder(int id)\n    {\n        return Ok(await _service.FindOrder(id));\n    }\n}\n',
        "Services/IOrderService.cs": "public interface IOrderService\n{\n    Task<Order> FindOrder(int id);\n}\n",
        "Services/OrderService.cs": "public class OrderService : IOrderService\n{\n    /// <summary>Finds one order.</summary>\n    public async Task<Order> FindOrder(int id)\n    {\n        return new Order();\n    }\n}\n"})
    assert [f"{j['method']} {j['path']}" for j in guide["journeys"]] == ["GET /api/Orders/{id}"]
    assert names(guide, "GET /api/Orders/{id}") == ["OrdersController.GetOrder", "OrderService.FindOrder"]


def test_spring_project(tmp_path):
    guide = guide_for(tmp_path, {
        "src/UserController.java": 'import org.springframework.web.bind.annotation.*;\n@RestController\n@RequestMapping("/users")\npublic class UserController {\n    private UserService service;\n    @GetMapping("/{id}")\n    public User getUser(@PathVariable Long id) {\n        return service.findUser(id);\n    }\n}\n',
        "src/UserService.java": "public class UserService {\n    public User findUser(Long id) {\n        return null;\n    }\n}\n"})
    assert names(guide, "GET /users/{id}") == ["UserController.getUser", "UserService.findUser"]


def test_go_project(tmp_path):
    guide = guide_for(tmp_path, {
        "main.go": 'package main\n\nimport "net/http"\n\nfunc main() {\n\thttp.HandleFunc("GET /hello", sayHello)\n}\n\nfunc sayHello(w http.ResponseWriter, r *http.Request) {\n\tw.Write(greeting())\n}\n\nfunc greeting() []byte {\n\treturn []byte("hi")\n}\n'})
    assert names(guide, "GET /hello") == ["sayHello", "greeting"]


def test_broken_and_plain_code_still_gives_a_guide(tmp_path):
    guide = guide_for(tmp_path, {"old.py": "print 'hello'\n", "tool.py": "def add(a, b):\n    return a + b\n"})
    assert guide["journeys"] == [] and any("syntax error" in n for n in guide["notes"])
    assert "guide" in render(guide)


def test_large_project_is_grouped_by_folder(tmp_path):
    guide = guide_for(tmp_path, {f"part{i % 6}/file{i}.py": f"def f{i}():\n    pass\n" for i in range(60)})
    assert 1 < len(guide["nodes"]) <= 26


def test_secrets_never_reach_the_guide(tmp_path):
    (tmp_path / ".env").write_text("PASSWORD=supersecret1")
    guide = guide_for(tmp_path, {"config.py": 'API_KEY = "abcdef123456"\ndef load():\n    token = "ghp_' + "a" * 30 + '"\n    return token\n'})
    page = render(guide)
    assert "abcdef123456" not in page and "ghp_a" not in page and "supersecret1" not in page


def test_links_out_of_the_folder_are_ignored(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("private = 1")
    project = tmp_path / "project"
    project.mkdir()
    (project / "link.py").symlink_to(outside)
    assert scan(project)[0] == {}


def test_code_cannot_break_out_of_the_page(tmp_path):
    attack = "</script><script>alert(1)</script>"
    page = render(guide_for(tmp_path, {"README.md": f"# {attack}\n", "a.py": f'"""{attack}"""\ndef f():\n    "{attack}"\n'}))
    data = page.split('type="application/json">')[1].split("</script>")[0]
    json.loads(data)
    assert "<script>alert" not in page


def test_unsafe_zip_is_refused(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.py", "x = 1")
    with pytest.raises(SourceError), open_source(str(bad)):
        pass
    assert not (tmp_path.parent / "evil.py").exists()


def test_only_github_links_are_accepted():
    for link in (
        "https://github.com/pallets/flask", "https://github.com/pallets/flask/", "https://github.com/pallets/flask.git",
        "http://www.github.com/pallets/flask", "github.com/pallets/flask", "pallets/flask", "git@github.com:pallets/flask.git",
        "https://github.com/pallets/flask?tab=readme-ov-file", "https://github.com/pallets/flask#readme", "  pallets/flask \n",
    ):
        assert read_link(link) == ("pallets", "flask", None), link
    assert read_link("https://github.com/pallets/flask/tree/main") == ("pallets", "flask", "main")
    assert read_link("https://github.com/pallets/flask/blob/3.0.x/src/flask/app.py") == ("pallets", "flask", "3.0.x")
    for link in ("https://github.com/a/b; rm -rf /", "https://evil.com/a/b", "https://github.com/--x/y", "/etc", "../..",
                 "https://github.com/a/b/tree/--upload-pack=x", "https://github.com/a", "https://github.com/a/..", ""):
        assert not read_link(link), link


def test_web_app(tmp_path):
    client = TestClient(app)
    assert client.get("/").status_code == 200
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for path in Path(SAMPLE).rglob("*"):
            if path.is_file():
                z.write(path, Path("splitmate") / path.relative_to(SAMPLE))
    reply = client.post("/guide", files={"file": ("splitmate.zip", data.getvalue())})
    assert reply.status_code == 200 and "SplitMate" in reply.text
    assert client.post("/guide", data={"link": "/etc"}).status_code == 400
    assert client.post("/guide", files={"file": ("x.zip", b"not a zip")}).json()["error"]


def test_command_line(tmp_path, capsys):
    output = tmp_path / "guide.html"
    assert main(["explain", SAMPLE, "-o", str(output)]) == 0 and output.exists()
    assert main(["explain", str(tmp_path / "missing")]) == 1


def fake_claude(answer, stop_reason="end_turn"):
    message = SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=answer)])

    class Stream:
        def __enter__(self):
            return SimpleNamespace(get_final_message=lambda: message)

        def __exit__(self, *_):
            return False

    return SimpleNamespace(messages=SimpleNamespace(stream=lambda **_: Stream()))


def test_claude_changes_words_but_never_the_map():
    files, notes = scan(Path(SAMPLE))
    guide = build_guide(build("splitmate", files, notes))
    edges = json.dumps(guide["edges"])
    answer = {"summary": "Better.", "story": ["One."], "files": {"app/models.py": "New words.", "made/up.py": "x"},
              "functions": {"app/services/settle.py::settle_up": "Clearer."}}
    ai.improve(guide, files, client=fake_claude("Here it is: " + json.dumps(answer)))
    assert guide["summary"] == "Better." and guide["ai"] and json.dumps(guide["edges"]) == edges
    assert any(s["about"] == "Clearer." for j in guide["journeys"] for s in j["stops"])
    assert "made/up.py" not in json.dumps(guide)
    with pytest.raises(ai.AIError):
        ai.improve(guide, files, client=fake_claude("no json"))


def test_every_link_in_the_sample_guide_points_to_a_real_line():
    guide = explain(SAMPLE)
    for file in guide["files"]:
        lines = (Path(SAMPLE) / file["path"]).read_text().split("\n")
        for symbol in file["symbols"]:
            assert re.search(rf"\b{symbol['name'].split('.')[-1]}\b", lines[symbol["line"] - 1])


def test_highlighted_lines_really_call_the_next_stop():
    guide = explain(SAMPLE)
    for journey in guide["journeys"]:
        for stop in journey["stops"]:
            if stop["by"] is None:
                continue
            caller = journey["stops"][stop["by"]]
            line = (Path(SAMPLE) / caller["file"]).read_text().split("\n")[stop["at"] - 1]
            assert ("fetch(" if stop["how"] == "http" else stop["name"] + "(") in line


def test_chat_question_goes_to_claude(monkeypatch):
    sent = []
    monkeypatch.setattr(ai, "ask", lambda messages: sent.append(messages) or "It settles debts.")
    client = TestClient(app)
    turn = {"messages": [{"role": "user", "content": "What is settle_up?"}]}
    assert client.post("/ask", json=turn).json() == {"text": "It settles debts."}
    assert sent == [turn["messages"]]
    assert client.post("/ask", json={"messages": []}).status_code == 422
    assert client.post("/ask", json={"messages": [{"role": "user", "content": "x" * 300_000}]}).status_code == 413
    assert client.post("/ask", content=json.dumps(turn), headers={"content-type": "text/plain"}).status_code in (415, 422)
    assert client.post("/ask", json=turn, headers={"host": "evil.example"}).status_code == 400


def test_chat_without_a_key_says_so(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    reply = TestClient(app).post("/ask", json={"messages": [{"role": "user", "content": "Hi"}]})
    assert reply.status_code == 502 and "ANTHROPIC_API_KEY" in reply.json()["detail"]


def test_browser_version_gives_the_same_guide(tmp_path):
    from codewalk import browser
    paths = [{"path": p.relative_to(SAMPLE).as_posix(), "size": p.stat().st_size, "type": "blob"}
             for p in Path(SAMPLE).rglob("*") if p.is_file()]
    paths += [{"path": "node_modules/x/a.js", "size": 5, "type": "blob"}, {"path": "big.py", "size": 9_000_000, "type": "blob"}]
    chosen, notes = browser.choose(paths)
    assert "app/main.py" in chosen and "node_modules/x/a.js" not in chosen and "big.py" not in chosen and notes
    for path in chosen:
        (tmp_path / "splitmate" / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "splitmate" / path).write_bytes((Path(SAMPLE) / path).read_bytes())
    assert browser.make(str(tmp_path / "splitmate"), []) == render(explain(SAMPLE))
