"""Petit essai : montrer que des phrases de même sens ont des vecteurs proches."""
import numpy as np

from rag.embeddings import embed_texts

question = "Combien d'années dure la prépa ?"
phrases = [
    "Le cycle préparatoire dure deux ans.",
    "La licence en gestion forme aux métiers de la comptabilité.",
    "Le restaurant universitaire ouvre à midi.",
]

vecteurs = np.array(embed_texts([question] + phrases))
q, autres = vecteurs[0], vecteurs[1:]

print(f"Taille d'un vecteur : {len(q)}")
print(f"Question : {question}\n")
for phrase, v in zip(phrases, autres):
    similarite = float(np.dot(q, v) / (np.linalg.norm(q) * np.linalg.norm(v)))
    print(f"{similarite:.3f}  {phrase}")