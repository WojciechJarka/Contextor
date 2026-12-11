from contextor import cli
from contextor.core.paths import current_report_dir, output_dir, report_io_path, repository_output_dir
from contextor.core.repository_identity import registry_meta_path


def test_cli_reports_repository_output_namespace(sample_repo, isolated_dirs, monkeypatch, capsys):
    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    base = isolated_dirs / "cli_output"
    result = cli.main([str(sample_repo), "--output", str(base)])
    assert result in {0, 1}
    assert registry_meta_path(sample_repo) is not None
    expected = repository_output_dir(sample_repo)
    assert output_dir() == base.resolve()
    assert expected.is_relative_to(base.resolve())
    assert report_io_path(current_report_dir(sample_repo) / "summary.json").is_file()
    stdout = capsys.readouterr().out
    assert f"[INFO] Reports written to: {expected}" in stdout.splitlines()
    assert f"[INFO] Reports written to: {base.resolve()}" not in stdout.splitlines()


def test_cli_quiet_preserves_repository_report_writes(sample_repo, isolated_dirs, monkeypatch, capsys):
    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    result = cli.main([str(sample_repo), "--quiet"])
    assert result in {0, 1}
    assert report_io_path(current_report_dir(sample_repo) / "summary.json").is_file()
    assert "Reports written to:" not in capsys.readouterr().out
