import io
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.config import settings
from app.core.exceptions import SmartCampusException
from app.services import private_document_storage
from app.services.private_document_storage import (
    CHUNK_SIZE,
    MAX_STORAGE_KEY_ATTEMPTS,
    PrivateDocumentStorage,
)


PDF_CONTENT = b"%PDF-1.7\nprivate test document\n%%EOF\n"


@pytest.fixture
def storage_root(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "equivalence_storage_dir", tmp_path)
    return tmp_path


def test_read_retourne_le_document_stocke_et_remove_continue_de_fonctionner(
    storage_root,
):
    stored = PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")
    file_path = storage_root / stored.storage_key

    assert PrivateDocumentStorage.read(stored.storage_key) == PDF_CONTENT
    assert file_path.is_file()

    PrivateDocumentStorage.remove(stored.storage_key)

    assert not file_path.exists()
    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.read(stored.storage_key)
    assert error.value.status_code == 404


@pytest.mark.parametrize("storage_key", ["not-a-uuid", "../outside.pdf", "a" * 31])
def test_read_refuse_une_cle_invalide(storage_root, storage_key):
    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.read(storage_key)

    assert error.value.status_code == 400


def test_read_refuse_un_chemin_resolu_hors_du_stockage_prive(
    storage_root,
    tmp_path,
):
    storage_key = uuid4().hex
    outside_file = tmp_path.parent / f"{storage_key}.pdf"
    outside_file.write_bytes(PDF_CONTENT)
    link_path = storage_root / storage_key
    try:
        link_path.symlink_to(outside_file)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Création de symlink non disponible: {exc}")

    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.read(storage_key)

    assert error.value.status_code == 400


def test_read_document_inexistant_retourne_404(storage_root):
    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.read(uuid4().hex)

    assert error.value.status_code == 404


def test_collision_nom_genere_nouvelle_cle_sans_ecrasement(
    storage_root,
    monkeypatch,
):
    existing_key = "1" * 32
    fresh_key = "2" * 32
    existing_path = storage_root / existing_key
    existing_path.write_bytes(b"existing protected document")

    keys = iter([SimpleNamespace(hex=existing_key), SimpleNamespace(hex=fresh_key)])
    monkeypatch.setattr(private_document_storage, "uuid4", lambda: next(keys))

    stored = PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")

    assert stored.storage_key == fresh_key
    assert existing_path.read_bytes() == b"existing protected document"
    assert (storage_root / fresh_key).read_bytes() == PDF_CONTENT
    assert sorted(p.name for p in storage_root.iterdir()) == sorted(
        [existing_key, fresh_key]
    )


def test_collision_persistante_preserve_fichier_existant_et_nettoie_temp(
    storage_root,
    monkeypatch,
):
    existing_key = "3" * 32
    existing_path = storage_root / existing_key
    existing_path.write_bytes(b"original content")

    attempts = 0

    def always_colliding_uuid():
        nonlocal attempts
        attempts += 1
        return SimpleNamespace(hex=existing_key)

    monkeypatch.setattr(
        private_document_storage,
        "uuid4",
        always_colliding_uuid,
    )

    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")

    assert error.value.status_code == 500
    assert attempts == MAX_STORAGE_KEY_ATTEMPTS
    assert existing_path.is_file()
    assert existing_path.read_bytes() == b"original content"
    assert list(storage_root.iterdir()) == [existing_path]


def test_ecriture_interrompue_nettoie_temp_et_nexpose_aucun_fichier_final(
    storage_root,
    monkeypatch,
):
    large_pdf = b"%PDF-1.7\n" + (b"a" * (CHUNK_SIZE + 128)) + b"\n%%EOF\n"
    chunk_calls = 0
    seen_entries_during_write: list[list[str]] = []

    def fail_on_second_chunk(destination, chunk):
        nonlocal chunk_calls
        chunk_calls += 1
        seen_entries_during_write.append(
            [p.name for p in storage_root.iterdir()]
        )
        if chunk_calls == 2:
            raise OSError("interrupted write")
        destination.write(chunk)

    monkeypatch.setattr(
        PrivateDocumentStorage,
        "_write_chunk",
        staticmethod(fail_on_second_chunk),
    )

    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.store(io.BytesIO(large_pdf), "multi.pdf")

    assert error.value.status_code == 500
    assert chunk_calls == 2
    assert all(
        name.startswith(".equivalence-upload-") and name.endswith(".tmp")
        for names in seen_entries_during_write
        for name in names
    )
    assert list(storage_root.iterdir()) == []


def test_validation_echouee_nettoie_fichier_temporaire(storage_root):
    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.store(
            io.BytesIO(b"%PDF-1.7\ntruncated without eof"),
            "incomplet.pdf",
        )

    assert error.value.status_code == 415
    assert list(storage_root.iterdir()) == []


def test_publication_echouee_nettoie_fichier_temporaire(
    storage_root,
    monkeypatch,
):
    target_attr = "rename" if os.name == "nt" else "link"

    def fail_publish(src, dst):
        raise OSError("publication failed")

    monkeypatch.setattr(private_document_storage.os, target_attr, fail_publish)

    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")

    assert error.value.status_code == 500
    assert list(storage_root.iterdir()) == []


def test_publication_posix_nettoie_cible_si_unlink_echoue(
    storage_root,
    monkeypatch,
):
    key = "4" * 32
    monkeypatch.setattr(
        PrivateDocumentStorage,
        "_is_windows",
        staticmethod(lambda: False),
    )
    monkeypatch.setattr(
        private_document_storage.os,
        "chmod",
        lambda path, mode: None,
    )
    monkeypatch.setattr(
        private_document_storage,
        "uuid4",
        lambda: SimpleNamespace(hex=key),
    )

    def simulated_link(src, dst):
        Path(dst).write_bytes(Path(src).read_bytes())

    original_unlink = Path.unlink

    def fail_temp_unlink(self, missing_ok=False):
        if self.name.startswith(".equivalence-upload-"):
            raise OSError("unlink denied")
        return original_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(
        private_document_storage.os,
        "link",
        simulated_link,
        raising=False,
    )
    monkeypatch.setattr(Path, "unlink", fail_temp_unlink)

    with pytest.raises(SmartCampusException) as error:
        PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")

    assert error.value.status_code == 500
    assert not (storage_root / key).exists()


def test_publication_posix_nominale_et_collision(
    storage_root,
    monkeypatch,
):
    existing_key = "5" * 32
    fresh_key = "6" * 32
    existing_path = storage_root / existing_key
    existing_path.write_bytes(b"posix protected")

    monkeypatch.setattr(
        PrivateDocumentStorage,
        "_is_windows",
        staticmethod(lambda: False),
    )
    chmod_calls: list[tuple[Path, int]] = []
    monkeypatch.setattr(
        private_document_storage.os,
        "chmod",
        lambda path, mode: chmod_calls.append((Path(path), mode)),
    )
    keys = iter([SimpleNamespace(hex=existing_key), SimpleNamespace(hex=fresh_key)])
    monkeypatch.setattr(private_document_storage, "uuid4", lambda: next(keys))

    def simulated_link(src, dst):
        dst_path = Path(dst)
        if dst_path.exists():
            raise FileExistsError(dst)
        dst_path.write_bytes(Path(src).read_bytes())

    monkeypatch.setattr(
        private_document_storage.os,
        "link",
        simulated_link,
        raising=False,
    )

    stored = PrivateDocumentStorage.store(io.BytesIO(PDF_CONTENT), "notes.pdf")

    assert stored.storage_key == fresh_key
    assert existing_path.read_bytes() == b"posix protected"
    assert (storage_root / fresh_key).read_bytes() == PDF_CONTENT
    assert sorted(p.name for p in storage_root.iterdir()) == sorted(
        [existing_key, fresh_key]
    )
    assert chmod_calls[0] == (storage_root, 0o700)
    assert chmod_calls[1][1] == 0o600
