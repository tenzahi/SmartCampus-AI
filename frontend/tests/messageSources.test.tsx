import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import MessageSources from "@/components/chat/MessageSources";

describe("sources des réponses du chat", () => {
  it("affiche le document et les informations de repérage réellement fournis", () => {
    render(<MessageSources sources={[{
      numero: 2,
      document: "Guide admission.pdf",
      page: 8,
      etablissement: "IIT",
      programme: "Licence informatique",
      score: 0.9,
      extrait: "Conditions d'admission publiées.",
    }]} />);

    expect(screen.getByText("Guide admission.pdf")).toBeInTheDocument();
    expect(screen.getByText(/page 8 · IIT/)).toBeInTheDocument();
    expect(screen.getByText("Conditions d'admission publiées.")).toBeInTheDocument();
  });

  it("signale explicitement une réponse sans source", () => {
    render(<MessageSources sources={[]} />);
    expect(screen.getByTestId("no-sources")).toBeInTheDocument();
  });
});
