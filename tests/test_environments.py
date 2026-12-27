"""dev, sit, uat: the agents work where the person said, and no login goes to another environment."""

import json
import subprocess
from pathlib import Path

import pytest

from rag_assistant import environment
from rag_assistant.providers import known_secrets
from script_agent.config import Site, TestData
from script_agent.learn import leaks

PROJECT = Path(__file__).parent.parent / "automation"


@pytest.fixture
def root(tmp_path, monkeypatch):
    for name in ("TEST_ENV", "BASE_URL", "VALID_EMAIL", "VALID_PASSWORD"):
        monkeypatch.setenv(name, "x")  # so that monkeypatch also takes back what use() sets
        monkeypatch.delenv(name)
    (tmp_path / "data").mkdir()
    (tmp_path / "conventions.json").write_text("{}")
    (tmp_path / "data" / "test-data.json").write_text(json.dumps({n: {"env": n} for n in ("VALID_EMAIL", "VALID_PASSWORD")}))
    write(tmp_path, ".env", "https://shop.test", "me@shop.test", "shop-password")
    write(tmp_path, ".env.uat", "https://uat.test/", "me@uat.test", "uat-password")
    (tmp_path / ".env.example").write_text("BASE_URL=https://example.test\n")
    return tmp_path


def write(root, file, url, email, password, more=""):
    (root / file).write_text(f"BASE_URL={url}\nVALID_EMAIL={email}\nVALID_PASSWORD={password}\n{more}")


def test_without_a_name_everything_is_as_before(root, monkeypatch):
    assert (Site.load(root).where, Site.load(root).label) == ("https://shop.test", "shop.test")
    monkeypatch.setenv("BASE_URL", "https://other.test")
    assert Site.load(root).base_url == "https://other.test"


def test_env_uat_uses_the_address_and_login_of_uat(root):
    environment.use("UAT", root)
    assert (Site.load(root).where, Site.load(root).label) == ("uat (https://uat.test)", "uat")
    assert TestData.load(root).values == {"VALID_EMAIL": "me@uat.test", "VALID_PASSWORD": "uat-password"}


def test_the_name_can_stand_in_the_usual_file(root):
    write(root, ".env", "https://shop.test", "a@b.test", "pw", "TEST_ENV=uat\n")
    assert Site.load(root).base_url == "https://uat.test"  # its own file wins
    write(root, ".env", "https://sit.test", "a@b.test", "pw", "TEST_ENV=sit\n")
    assert Site.load(root).where == "sit (https://sit.test)"  # one file with everything in it


def test_a_missing_login_is_never_taken_from_another_environment(root):
    (root / ".env.uat").write_text("BASE_URL=https://uat.test\n")
    environment.use("uat", root)
    with pytest.raises(ValueError, match=r"VALID_EMAIL is empty.*\.env\.uat"):
        TestData.load(root)


@pytest.mark.parametrize("name, problem", [("dev", "no settings for the environment 'dev'.*found: uat"), ("../x", "short name"), ("example", "short name")])
def test_an_unknown_environment_stops(root, name, problem):
    with pytest.raises(ValueError, match=problem):
        environment.use(name, root)


def test_a_variable_that_disagrees_with_the_file_stops_without_showing_it(root, monkeypatch):
    monkeypatch.setenv("VALID_PASSWORD", "from-the-terminal")
    with pytest.raises(ValueError, match="VALID_PASSWORD") as e:
        environment.use("uat", root)
    assert "from-the-terminal" not in str(e.value) and "uat-password" not in str(e.value)
    monkeypatch.setenv("VALID_PASSWORD", "shop-password")  # uv run --env-file automation/.env
    assert environment.use("uat", root).values["VALID_PASSWORD"] == "uat-password"


def test_a_build_server_needs_no_file(root, monkeypatch):
    monkeypatch.setenv("BASE_URL", "https://dev.test")
    environment.use("dev", root)
    assert Site.load(root).where == "dev (https://dev.test)"
    with pytest.raises(ValueError, match="VALID_EMAIL is empty: set it in the environment variables"):
        TestData.load(root)  # not the login of .env


@pytest.mark.parametrize("url", ["uat.test", "https://uat.test/shop", "https://me:pw@uat.test", "ftp://uat.test"])
def test_the_address_is_only_the_server(root, url):
    write(root, ".env.uat", url, "a@b.test", "pw")
    environment.use("uat", root)
    with pytest.raises(ValueError, match="BASE_URL in .*only the address") as e:
        Site.load(root)
    assert "me:pw" not in str(e.value)


def test_the_logins_of_every_environment_stay_hidden(root):
    data = TestData.load(root)  # .env is in use
    assert "uat" not in data.mask("typed uat-password").replace("(uat)", "") and "shop-password" not in data.mask("typed shop-password")
    assert leaks('fill("me@uat.test")', data)
    assert {"shop-password", "uat-password"} <= set(known_secrets(root / ".env").values())
    environment.use("uat", root)
    assert "shop-password" not in TestData.load(root).mask("typed shop-password")


@pytest.mark.parametrize("name", ["", "uat", "dev", "../x"])
@pytest.mark.parametrize("own", ["", "uat", "sit"])
@pytest.mark.parametrize("variables", [{}, {"BASE_URL": "https://shop.test"}, {"BASE_URL": "https://dev.test", "VALID_EMAIL": "me@dev.test"}])
def test_the_scripts_follow_the_same_rules(root, monkeypatch, name, own, variables):
    """automation/environment.js and environment.py agree: same values, or both refuse."""
    if not (PROJECT / "node_modules" / "dotenv").exists():
        pytest.skip("npm install was not run in automation/")
    write(root, ".env", "https://shop.test", "me@shop.test", "shop-password", f"TEST_ENV={own}\n" if own else "")
    for k, v in {**variables, "TEST_ENV": name}.items():
        monkeypatch.setenv(k, v)
    keys = ["BASE_URL", "VALID_EMAIL", "VALID_PASSWORD"]
    js = subprocess.run(["node", "-e", f"require({json.dumps(str(PROJECT / 'environment.js'))})({json.dumps(str(root))});"
                         f"console.log(JSON.stringify({json.dumps(keys)}.map((k) => process.env[k] ?? '')))"], capture_output=True, text=True)
    try:
        values = environment.load(root).values
    except ValueError:
        assert js.returncode != 0
    else:
        assert js.returncode == 0, js.stderr
        assert json.loads(js.stdout) == [values.get(k, "") for k in keys]


def test_the_login_files_are_never_committed():
    ignored = subprocess.run(["git", "check-ignore", "automation/.env", "automation/.env.uat", "automation/.env.example"], cwd=PROJECT.parent,
                             capture_output=True, text=True).stdout.split()
    assert ignored == ["automation/.env", "automation/.env.uat"]
