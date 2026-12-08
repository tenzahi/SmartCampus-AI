from decimal import Decimal

from app.services.equivalence_course_parser import EquivalenceCourseParser
from app.services.equivalence_extraction_service import ExtractedTextBlock


def _block(
    text: str,
    source: str = "pdf_page",
    *,
    page_number: int | None = 1,
    paragraph_index: int | None = None,
    table_index: int | None = None,
    row_index: int | None = None,
    image_bbox: tuple[float, float, float, float] | None = None,
) -> ExtractedTextBlock:
    return ExtractedTextBlock(
        text=text,
        source=source,
        page_number=page_number,
        paragraph_index=paragraph_index,
        table_index=table_index,
        row_index=row_index,
        image_bbox=image_bbox,
    )


def test_tableau_docx_associe_les_valeurs_aux_en_tetes_et_garde_la_provenance():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "Matière\tCode\tNote\tCoefficient\tCrédits\tVolume horaire",
                "docx_table_row",
                page_number=None,
                table_index=2,
                row_index=1,
            ),
            _block(
                "Algorithmique\tALG101\t15,5/20\t2\t3\t42",
                "docx_table_row",
                page_number=None,
                table_index=2,
                row_index=2,
            ),
        ]
    )

    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.course_name == "Algorithmique"
    assert proposal.course_code == "ALG101"
    assert proposal.grade == Decimal("15.5")
    assert proposal.max_grade == Decimal("20")
    assert proposal.coefficient == Decimal("2")
    assert proposal.credits == Decimal("3")
    assert proposal.hours == Decimal("42")
    assert proposal.ambiguous_fields == ()
    evidence = proposal.evidence[0]
    assert evidence.source == "docx_table_row"
    assert evidence.table_index == 2
    assert evidence.row_index == 2
    assert evidence.source_text == "Algorithmique\tALG101\t15,5/20\t2\t3\t42"


def test_ligne_pdf_avec_libelles_est_parsee_sans_perdre_la_page():
    proposal = EquivalenceCourseParser.parse(
        [
            _block(
                "INF101 Algorithmique Note: 15/20 Coef: 2 "
                "Crédits: 3 Heures: 42",
                page_number=4,
            )
        ]
    )[0]

    assert proposal.course_name == "Algorithmique"
    assert proposal.course_code == "INF101"
    assert proposal.grade == Decimal("15")
    assert proposal.max_grade == Decimal("20")
    assert proposal.coefficient == Decimal("2")
    assert proposal.credits == Decimal("3")
    assert proposal.hours == Decimal("42")
    assert proposal.evidence[0].page_number == 4
    assert proposal.evidence[0].source == "pdf_page"


def test_texte_ocr_est_parse_et_sa_provenance_est_conservee():
    proposal = EquivalenceCourseParser.parse(
        [
            _block(
                "STAT101 Statistiques Grade: 14.5/20",
                "pdf_ocr",
                page_number=2,
                image_bbox=(50.0, 100.0, 500.0, 400.0),
            )
        ]
    )[0]

    assert proposal.course_name == "Statistiques"
    assert proposal.course_code == "STAT101"
    assert proposal.grade == Decimal("14.5")
    evidence = proposal.evidence[0]
    assert evidence.source == "pdf_ocr"
    assert evidence.page_number == 2
    assert evidence.image_bbox == (50.0, 100.0, 500.0, 400.0)


def test_ligne_docx_et_decimales_avec_virgule():
    proposal = EquivalenceCourseParser.parse(
        [
            _block(
                "Matière: Bases de données; Note: 16,25; "
                "Coefficient: 1,5; ECTS: 4",
                "docx_paragraph",
                page_number=None,
                paragraph_index=7,
            )
        ]
    )[0]

    assert proposal.course_name == "Bases de données"
    assert proposal.grade == Decimal("16.25")
    assert proposal.coefficient == Decimal("1.5")
    assert proposal.credits == Decimal("4")
    assert proposal.evidence[0].paragraph_index == 7


def test_note_sur_maximum_est_parsee_explicitement():
    proposal = EquivalenceCourseParser.parse(
        [_block("Algèbre linéaire Note obtenue: 15/20")]
    )[0]

    assert proposal.grade == Decimal("15")
    assert proposal.max_grade == Decimal("20")


def test_champs_absents_restent_nuls_sans_ambiguite():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "Matière\tNote\tCrédits",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=1,
            ),
            _block(
                "Algèbre\t\t",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=2,
            ),
        ]
    )

    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.course_name == "Algèbre"
    assert proposal.grade is None
    assert proposal.max_grade is None
    assert proposal.coefficient is None
    assert proposal.credits is None
    assert proposal.hours is None
    assert proposal.semester is None
    assert proposal.academic_year is None
    assert proposal.ambiguous_fields == ()


def test_annee_universitaire_et_semestre_ne_sont_pas_pris_pour_une_note():
    proposal = EquivalenceCourseParser.parse(
        [_block("Algorithmique 2023/2024 Semestre: S1")]
    )[0]

    assert proposal.course_name == "Algorithmique"
    assert proposal.academic_year == "2023-2024"
    assert proposal.semester == "S1"
    assert proposal.grade is None
    assert proposal.max_grade is None


def test_entetes_de_tableau_seuls_ne_creent_pas_de_matiere():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "Matière\tNote\tCoefficient\tCrédits",
                "docx_table_row",
                page_number=None,
                table_index=3,
                row_index=1,
            ),
            _block("Matière Note Coefficient Crédits"),
        ]
    )

    assert proposals == ()


def test_nombres_sans_contexte_restent_nuls_et_sont_signales():
    proposal = EquivalenceCourseParser.parse(
        [_block("Algorithmique 15 2 3")]
    )[0]

    assert proposal.course_name == "Algorithmique"
    assert proposal.grade is None
    assert proposal.coefficient is None
    assert proposal.credits is None
    assert {"grade", "coefficient", "credits"}.issubset(
        proposal.ambiguous_fields
    )
    assert proposal.ambiguity_reasons


def test_doublon_natif_ocr_est_fusionne_en_conservant_les_deux_sources():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "CS101 Algorithmique Note: 15/20",
                "pdf_page",
                page_number=1,
            ),
            _block(
                "CS101 Algorithmique Note: 15/20",
                "pdf_ocr",
                page_number=1,
                image_bbox=(50.0, 100.0, 500.0, 400.0),
            ),
        ]
    )

    assert len(proposals) == 1
    assert proposals[0].course_name == "Algorithmique"
    assert [item.source for item in proposals[0].evidence] == [
        "pdf_page",
        "pdf_ocr",
    ]


def test_occurrences_distinctes_de_meme_matiere_ne_sont_pas_fusionnees():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "CS101 Algorithmique Note: 15/20",
                "pdf_page",
                page_number=1,
            ),
            _block(
                "CS101 Algorithmique Note: 18/20",
                "pdf_ocr",
                page_number=1,
                image_bbox=(50.0, 100.0, 500.0, 400.0),
            ),
        ]
    )

    assert len(proposals) == 2
    assert {proposal.grade for proposal in proposals} == {
        Decimal("15"),
        Decimal("18"),
    }


def test_ligne_sans_signal_academique_ne_cree_pas_de_proposition():
    assert EquivalenceCourseParser.parse(
        [_block("Ce document présente le programme du département.")]
    ) == ()


def test_modele_vierge_ignore_champs_entetes_instructions_et_placeholders():
    blocks = [
        _block("University (name of your home campus)"),
        _block("OFFICIAL TRANSCRIPT"),
        _block("Student name"),
        _block("Grade out of 20"),
        _block("Result passed or failed"),
        _block("European Credits (ECTS)"),
        _block("Fall semester", page_number=2),
        _block("Spring semester", page_number=3),
        _block("Course 1 (Title)"),
        _block("Course 2 (Title)"),
        _block(
            "Instructions: Please enter all courses completed during your program."
        ),
        _block("For each course, indicate the title and grade."),
    ]

    result = EquivalenceCourseParser.parse_with_metadata(blocks)

    assert result.proposals == ()
    assert [context.semester for context in result.semester_contexts] == [
        "Fall",
        "Spring",
    ]
    assert [context.evidence.page_number for context in result.semester_contexts] == [
        2,
        3,
    ]


def test_vraies_matieres_restent_detectees_apres_classification():
    proposals = EquivalenceCourseParser.parse(
        [
            _block("Algorithmique Grade: 15/20"),
            _block("Mathématiques Grade: 14/20"),
            _block("Base de données European Credits: 3"),
        ]
    )

    assert [proposal.course_name for proposal in proposals] == [
        "Algorithmique",
        "Mathématiques",
        "Base de données",
    ]
    assert proposals[0].grade == Decimal("15")
    assert proposals[1].grade == Decimal("14")
    assert proposals[2].credits == Decimal("3")


def test_entete_et_exemples_de_notation_du_modele_vierge_sont_ignores():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "out of 20 passed or Grade Point Average Credits",
                page_number=1,
            ),
            _block(
                "(keep in failed TB (=4) B (=3.5) (ECTS)",
                page_number=1,
            ),
            _block(
                "(French) AB (=3) Passable (=2)",
                page_number=1,
            ),
        ]
    )

    assert result.proposals == ()
    assert result.semester_contexts == ()


def test_entetes_fall_et_spring_avec_statistiques_sont_des_metadonnees():
    fall_line = "Fall semester Average* Total"
    spring_line = "Spring semester Average* Total"
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(fall_line, page_number=4),
            _block(spring_line, page_number=5),
        ]
    )

    assert result.proposals == ()
    assert [context.semester for context in result.semester_contexts] == [
        "Fall",
        "Spring",
    ]
    assert [context.evidence.source_text for context in result.semester_contexts] == [
        fall_line,
        spring_line,
    ]
    assert [context.evidence.page_number for context in result.semester_contexts] == [
        4,
        5,
    ]


def test_lignes_de_diplome_et_annees_isolees_sont_du_contexte_pas_des_cours():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "13-Dec-2013 Qualified for admission to the degree program\n"
                "19-Mar-2014 Council conferred award of the degree\n"
                "15.000 HBS1HBA HUMAN BIOSCIENCES A Yr1 15.000cp, "
                "AUSTRALIAN CATHOLIC UNIVERSITY\n"
                "15.000 U1-015.000 UNSPECIFIED CREDIT YR1 15CP "
                "Yr1 15.000cp, AUSTRALIAN CATHOLIC UNIVERSITY\n"
                "2010\n2011\n2012\n2013",
                page_number=23,
            )
        ]
    )

    assert result.proposals == ()
    assert [context.year for context in result.academic_year_contexts] == [
        "2010",
        "2011",
        "2012",
        "2013",
    ]
    assert all(
        context.evidence.page_number == 23
        for context in result.academic_year_contexts
    )


def test_lignes_australiennes_extraient_code_nom_periode_credits_notes_et_grade():
    rows = (
        "HLT1IPA INTERPROFESSIONAL PRACTICE A 1 15 92 A",
        "HLT1PHW PERSPECTIVES ON HEALTH AND WELLBEING 1 15 77 B",
        "PHE1IDH INDIVIDUAL DETERMINANTS OF HEALTH 1 15 84 A",
        "HBS2APT ANATOMY FOR PHYSIOTHERAPY 1 15 61 C",
        "PTY5PPA PROFESSIONAL PRACTICUM A W3135 15 65 C",
    )
    result = EquivalenceCourseParser.parse_with_metadata(
        [_block("\n".join(rows), page_number=23)]
    )

    assert len(result.proposals) == 5
    assert [proposal.course_code for proposal in result.proposals] == [
        "HLT1IPA",
        "HLT1PHW",
        "PHE1IDH",
        "HBS2APT",
        "PTY5PPA",
    ]
    assert [proposal.course_name for proposal in result.proposals] == [
        "INTERPROFESSIONAL PRACTICE A",
        "PERSPECTIVES ON HEALTH AND WELLBEING",
        "INDIVIDUAL DETERMINANTS OF HEALTH",
        "ANATOMY FOR PHYSIOTHERAPY",
        "PROFESSIONAL PRACTICUM A",
    ]
    assert [proposal.grade for proposal in result.proposals] == [
        Decimal("92"),
        Decimal("77"),
        Decimal("84"),
        Decimal("61"),
        Decimal("65"),
    ]
    assert [proposal.grade_letter for proposal in result.proposals] == [
        "A",
        "B",
        "A",
        "C",
        "C",
    ]
    assert all(proposal.credits == Decimal("15") for proposal in result.proposals)
    assert all(proposal.max_grade is None for proposal in result.proposals)
    assert [proposal.semester for proposal in result.proposals] == [
        "1",
        "1",
        "1",
        "1",
        None,
    ]
    assert result.proposals[-1].teaching_period == "W3135"
    assert result.proposals[0].evidence[0].source == "pdf_page"
    assert result.proposals[0].evidence[0].line_index == 1
    assert result.proposals[-1].evidence[0].source_text == rows[-1]


def test_semestre_2_et_periode_w3640_sont_distincts_des_notes_et_credits():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "BIO1XAA INTRODUCTION TO BIOLOGY 2 15 88 A\n"
                "PTY5PPA PROFESSIONAL PRACTICUM B W3640 15 74 B"
            )
        ]
    )

    assert len(result.proposals) == 2
    assert result.proposals[0].semester == "2"
    assert result.proposals[0].teaching_period is None
    assert result.proposals[0].credits == Decimal("15")
    assert result.proposals[0].grade == Decimal("88")
    assert result.proposals[1].semester is None
    assert result.proposals[1].teaching_period == "W3640"
    assert result.proposals[1].credits == Decimal("15")
    assert result.proposals[1].grade == Decimal("74")
    assert [
        (context.semester, context.teaching_period)
        for context in result.semester_contexts
    ] == [("2", None), (None, "W3640")]


def test_fragments_ocr_dupliques_ne_creent_pas_de_propositions_supplementaires():
    row = "HLT1IPA INTERPROFESSIONAL PRACTICE A 1 15 92 A"
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(row, "pdf_page", page_number=23),
            _block(
                row + "\nHLT1IPA INTERPROFESSIONAL PRACTICE A 1 15",
                "pdf_ocr",
                page_number=23,
                image_bbox=(10.0, 20.0, 400.0, 200.0),
            ),
        ]
    )

    assert len(result.proposals) == 1
    proposal = result.proposals[0]
    assert proposal.course_code == "HLT1IPA"
    assert proposal.grade == Decimal("92")
    assert proposal.evidence[0].source == "pdf_page"
    assert [item.source for item in proposal.evidence] == [
        "pdf_page",
        "pdf_ocr",
    ]


def test_conflit_ocr_sur_une_matiere_structuree_garde_les_valeurs_natives():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "HLT1IPA INTERPROFESSIONAL PRACTICE A 1 15 92 A",
                "pdf_page",
                page_number=23,
            ),
            _block(
                "HLT1IPA INTERPROFESSIONAL PRACTICE A 1 15 82 B",
                "pdf_ocr",
                page_number=23,
                image_bbox=(10.0, 20.0, 400.0, 200.0),
            ),
        ]
    )

    assert len(result.proposals) == 1
    proposal = result.proposals[0]
    assert proposal.grade == Decimal("92")
    assert proposal.grade_letter == "A"
    assert {"grade", "grade_letter"}.issubset(proposal.ambiguous_fields)
    assert len(proposal.evidence) == 2


def test_contextes_annee_universitaire_etudiant_ne_creent_pas_de_matieres():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "Academic Year: 2025",
                "docx_paragraph",
                page_number=None,
                paragraph_index=1,
            ),
            _block(
                "Academic Year: 2024-2025",
                "docx_paragraph",
                page_number=None,
                paragraph_index=2,
            ),
            _block(
                "Student: Test Student",
                "docx_paragraph",
                page_number=None,
                paragraph_index=3,
            ),
            _block(
                "Student ID: 12345",
                "docx_paragraph",
                page_number=None,
                paragraph_index=4,
            ),
        ]
    )

    assert result.proposals == ()
    assert [context.year for context in result.academic_year_contexts] == [
        "2025",
        "2024-2025",
    ]
    assert [
        context.evidence.paragraph_index
        for context in result.academic_year_contexts
    ] == [1, 2]


def test_matieres_docx_avec_codes_credits_et_notes_restent_associees():
    proposals = EquivalenceCourseParser.parse(
        [
            _block(
                "Course Code\tCourse Name\tCredits\tGrade",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=1,
            ),
            _block(
                "CS101\tIntroduction to Computer Science\t6\t85",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=2,
            ),
            _block(
                "MA101\tMathematics\t5\t90",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=3,
            ),
            _block(
                "DB101\tDatabase Systems\t4\t78",
                "docx_table_row",
                page_number=None,
                table_index=1,
                row_index=4,
            ),
        ]
    )

    assert [(proposal.course_code, proposal.course_name) for proposal in proposals] == [
        ("CS101", "Introduction to Computer Science"),
        ("MA101", "Mathematics"),
        ("DB101", "Database Systems"),
    ]
    assert [proposal.credits for proposal in proposals] == [
        Decimal("6"),
        Decimal("5"),
        Decimal("4"),
    ]
    assert [proposal.grade for proposal in proposals] == [
        Decimal("85"),
        Decimal("90"),
        Decimal("78"),
    ]


def test_releve_ocr_reconstruit_les_noms_repartis_sur_plusieurs_lignes():
    result = EquivalenceCourseParser.parse_with_metadata(
        [
            _block(
                "ACADEMIC TRANSCRIPT\n"
                "Student: Test Student\n"
                "Academic Year: 2025\n"
                "Course Code Course Name Credits Grade\n"
                "CS101 Introduction to 6 85\n"
                "Computer Science\n"
                "MA101 Mathematics 5 90\n"
                "DB101 Database Systems 4 78",
                "pdf_ocr",
                page_number=23,
                image_bbox=(20.0, 40.0, 560.0, 760.0),
            )
        ]
    )

    assert [
        (proposal.course_code, proposal.course_name, proposal.credits, proposal.grade)
        for proposal in result.proposals
    ] == [
        ("CS101", "Introduction to Computer Science", Decimal("6"), Decimal("85")),
        ("MA101", "Mathematics", Decimal("5"), Decimal("90")),
        ("DB101", "Database Systems", Decimal("4"), Decimal("78")),
    ]
    assert [context.year for context in result.academic_year_contexts] == ["2025"]
    assert all(proposal.max_grade is None for proposal in result.proposals)
    assert all(proposal.coefficient is None for proposal in result.proposals)
    assert all(proposal.semester is None for proposal in result.proposals)
    for proposal in result.proposals:
        evidence = proposal.evidence[0]
        assert evidence.source == "pdf_ocr"
        assert evidence.page_number == 23
        assert evidence.image_bbox == (20.0, 40.0, 560.0, 760.0)
    assert result.proposals[0].source_text == (
        "CS101 Introduction to 6 85\nComputer Science"
    )


def test_21_lignes_australiennes_restees_correctement_detectees():
    rows = []
    for index in range(21):
        code = f"AU1{chr(65 + index // 26)}{chr(65 + index % 26)}"
        semester = "1" if index % 2 == 0 else "2"
        grade = 70 + index
        rows.append(
            f"{code} SYNTHETIC COURSE {index + 1} "
            f"{semester} 15 {grade} A"
        )

    proposals = EquivalenceCourseParser.parse(
        [_block("\n".join(rows), page_number=23)]
    )

    assert len(proposals) == 21
    assert len({proposal.course_code for proposal in proposals}) == 21
    assert all(proposal.grade_letter == "A" for proposal in proposals)
    assert all(proposal.credits == Decimal("15") for proposal in proposals)
    assert [proposal.grade for proposal in proposals] == [
        Decimal(70 + index) for index in range(21)
    ]


def test_parse_course_description_en_francais():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Matière: Algorithmique avancée (ALG201)",
                        "Description: Étude des graphes et des arbres.",
                        "Contenu: Parcours en largeur et plus court chemin.",
                        "Compétences:",
                        "- Concevoir des algorithmes efficaces",
                        "- Analyser la complexité asymptotique",
                        "Acquis d'apprentissage: Implémenter en Python",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.course_name == "Algorithmique avancée"
    assert proposal.course_code == "ALG201"
    assert proposal.description == (
        "Étude des graphes et des arbres. "
        "Parcours en largeur et plus court chemin."
    )
    assert proposal.competencies == (
        "Concevoir des algorithmes efficaces",
        "Analyser la complexité asymptotique",
        "Implémenter en Python",
    )


def test_parse_course_description_en_anglais():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Course: Database Systems",
                        "Code: DB101",
                        "Syllabus: Relational algebra, SQL and normalization.",
                        "Competencies: Design normalized schemas; Write SQL queries",
                        "Skills:",
                        "1. Indexing and query tuning",
                    ]
                ),
                "docx_paragraph",
                page_number=None,
                paragraph_index=1,
            )
        ]
    )

    assert len(proposals) == 1
    proposal = proposals[0]
    assert proposal.course_name == "Database Systems"
    assert proposal.course_code == "DB101"
    assert proposal.description == (
        "Relational algebra, SQL and normalization."
    )
    assert proposal.competencies == (
        "Design normalized schemas",
        "Write SQL queries",
        "Indexing and query tuning",
    )


def test_parse_course_descriptions_plusieurs_matieres_dans_meme_document():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "ALG101 - Algorithmique",
                        "Objectifs: Maîtriser les structures de données.",
                        "Compétences: Résoudre des problèmes algorithmiques",
                        "NET202 - Réseaux informatiques",
                        "Description: Modèle OSI, TCP/IP et routage.",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 2
    assert proposals[0].course_code == "ALG101"
    assert proposals[0].course_name == "Algorithmique"
    assert proposals[0].description == "Maîtriser les structures de données."
    assert proposals[0].competencies == (
        "Résoudre des problèmes algorithmiques",
    )

    assert proposals[1].course_code == "NET202"
    assert proposals[1].course_name == "Réseaux informatiques"
    assert proposals[1].description == "Modèle OSI, TCP/IP et routage."
    assert proposals[1].competencies == ()


def test_parse_course_descriptions_document_vide_ou_sans_sections():
    assert EquivalenceCourseParser.parse_course_descriptions([]) == ()
    assert (
        EquivalenceCourseParser.parse_course_descriptions(
            [_block("Document administratif sans aucune section de cours.")]
        )
        == ()
    )


def test_parse_course_description_titre_sans_prefixe_et_lignes_ordinaires():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Algorithmique",
                        "Description: Étude des structures linéaires.",
                        "Introduction aux arbres et aux graphes.",
                        "Compétences:",
                        "- Concevoir des algorithmes",
                        "Réseaux informatiques",
                        "Description: Couches OSI et routage IP.",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 2
    assert proposals[0].course_name == "Algorithmique"
    assert proposals[0].description == (
        "Étude des structures linéaires. "
        "Introduction aux arbres et aux graphes."
    )
    assert proposals[0].competencies == ("Concevoir des algorithmes",)
    assert proposals[1].course_name == "Réseaux informatiques"
    assert proposals[1].description == "Couches OSI et routage IP."


def test_parse_course_description_entetes_code_et_matieres_successives():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Code: INFO101",
                        "Matière: Algorithmique",
                        "Description: Structures de données.",
                        "Code: INFO102",
                        "Matière: Bases de données",
                        "Description: Modèle relationnel et SQL.",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 2
    assert proposals[0].course_code == "INFO101"
    assert proposals[0].course_name == "Algorithmique"
    assert proposals[0].description == "Structures de données."
    assert proposals[1].course_code == "INFO102"
    assert proposals[1].course_name == "Bases de données"
    assert proposals[1].description == "Modèle relationnel et SQL."


def test_parse_course_description_sections_multilignes():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Course: Software Engineering",
                        "Syllabus:",
                        "Requirements analysis and UML modeling.",
                        "Design patterns and unit testing.",
                        "Objectifs pédagogiques:",
                        "Structurer un projet logiciel complet.",
                        "Learning outcomes:",
                        "- Write maintainable code",
                        "- Design modular architectures",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 1
    assert proposals[0].description == (
        "Requirements analysis and UML modeling. "
        "Design patterns and unit testing. "
        "Structurer un projet logiciel complet."
    )
    assert proposals[0].competencies == (
        "Write maintainable code",
        "Design modular architectures",
    )


def test_parse_course_description_competences_virgules_vs_phrase_descriptive():
    proposals = EquivalenceCourseParser.parse_course_descriptions(
        [
            _block(
                "\n".join(
                    [
                        "Course: Backend Development",
                        "Description: APIs and databases.",
                        "Skills: Python, SQL, Git",
                        "Competencies:",
                        "Concevoir, analyser et optimiser des algorithmes complexes en Python.",
                    ]
                ),
                page_number=1,
            )
        ]
    )

    assert len(proposals) == 1
    assert proposals[0].competencies == (
        "Python",
        "SQL",
        "Git",
        "Concevoir, analyser et optimiser des algorithmes complexes en Python.",
    )
