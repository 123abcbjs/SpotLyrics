from spotlyrics.startup import startup_command


def test_startup_command_targets_spotlyrics_entrypoint():
    command = startup_command()
    assert "main.py" in command or "SpotLyrics" in command
