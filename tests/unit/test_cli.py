from conftest import EX, VARS
from cleanroomsdk.cli import main


def _args(name):
    a = ["validate", "-m", str(EX / name / "cleanroom.yml"), "-t", "prd", "--catalog", "main_cr"]
    for k, v in VARS.items():
        a += ["--var", f"{k}={v}"]
    return a


def test_validate_ok(capsys):
    assert main(_args("packaged_jar_provider")) == 0
    assert "OK" in capsys.readouterr().out


def test_validate_missing_var_exit_10(capsys):
    assert main(["validate", "-m", str(EX / "two_party_approval" / "cleanroom.yml")]) == 10


def test_pending_command_exit_2():
    assert main(["plan", "-m", "x.yml"]) == 2
