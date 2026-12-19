import json

from cirrus.cli import main


def test_cli_ingest_directory_and_query(tmp_path, capsys, monkeypatch):
    cfg = tmp_path / "cfg.yaml"
    root = __import__("pathlib").Path(__file__).resolve().parents[1]
    cfg.write_text(
        f"extends: {root / 'configs' / 'default.yaml'}\nroot: {root}\ndata_dir: {tmp_path / 'data'}\n"
        f"audit:\n  path: {tmp_path / 'audit.jsonl'}\nllm:\n  provider: extractive\n"
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "remote.md").write_text("# Remote Working Policy\n\nEmployees may work remotely up to two days per week.")
    (docs / "remote.md.meta.yaml").write_text(
        "document_id: REMOTE\ntenant_id: acme\naccess_scope: [all_staff]\nsource_type: official_policy\napproval_status: approved\n"
    )
    assert main(["--config", str(cfg), "ingest", str(docs)]) == 0
    assert "REMOTE" in capsys.readouterr().out
    assert main(["--config", str(cfg), "query", "How many days per week can employees work remotely?", "--user", "alex", "--json"]) == 0
    out = capsys.readouterr().out
    body = json.loads(out)
    assert body["decision"] == "ANSWER" and "two days" in body["answer"]


def test_hash_key(capsys):
    main(["hash-key", "abc"])
    assert capsys.readouterr().out.strip() == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
