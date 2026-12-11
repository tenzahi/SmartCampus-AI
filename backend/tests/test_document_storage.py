
from pathlib import Path
from fastapi import UploadFile

from app.services.document_storage import (
    save_document,
    delete_document,
    DocumentStorageError,
)

TEST_DIR = Path("tests/storage_test_files")


def test_valid_txt():
    with (TEST_DIR / "valid.txt").open("rb") as file:
        upload = UploadFile(filename="valid.txt", file=file)
        path, size = save_document(upload)

    assert Path(path).exists()
    assert size > 0

    assert delete_document(path) is True
    print("OK : fichier TXT accepté et supprimé")


def test_fake_pdf():
    with (TEST_DIR / "fake.pdf").open("rb") as file:
        upload = UploadFile(filename="fake.pdf", file=file)

        try:
            save_document(upload)
            raise AssertionError("Le faux PDF aurait dû être refusé.")
        except DocumentStorageError:
            print("OK : faux PDF refusé")


def test_fake_docx():
    with (TEST_DIR / "fake.docx").open("rb") as file:
        upload = UploadFile(filename="fake.docx", file=file)

        try:
            save_document(upload)
            raise AssertionError("Le faux DOCX aurait dû être refusé.")
        except DocumentStorageError:
            print("OK : faux DOCX refusé")


if __name__ == "__main__":
    test_valid_txt()
    test_fake_pdf()
    test_fake_docx()
    print("\nTous les tests sont terminés.")
