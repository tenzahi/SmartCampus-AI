
from transformers import AutoTokenizer


MODEL_NAME = "BAAI/bge-m3"

CHUNK_SIZE = 500
CHUNK_OVERLAP = 75

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[str]:
    """
    Découpe un texte en chunks de tokens avec chevauchement.
    """
    if not text or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size doit être supérieur à 0.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap doit être positif et inférieur à chunk_size."
        )

    token_ids = tokenizer.encode(
        text,
        add_special_tokens=False,
    )

    chunks = []
    start = 0

    while start < len(token_ids):
        end = min(start + chunk_size, len(token_ids))

        chunk_tokens = token_ids[start:end]

        chunk = tokenizer.decode(
            chunk_tokens,
            skip_special_tokens=True,
        ).strip()

        if chunk:
            chunks.append(chunk)

        if end == len(token_ids):
            break

        start = end - overlap

    return chunks


def chunk_pages(
    pages: list[dict],
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[dict]:
    """
    Découpe les pages extraites en chunks.
    Conserve le numéro de page et l'ordre des chunks.
    """
    result = []
    chunk_index = 0

    for page_data in pages:
        page_chunks = chunk_text(
            page_data["text"],
            chunk_size=chunk_size,
            overlap=overlap,
        )

        for chunk in page_chunks:
            result.append({
                "chunk_index": chunk_index,
                "page": page_data.get("page"),
                "contenu": chunk,
            })

            chunk_index += 1

    return result
