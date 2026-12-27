"""Administration des tarifs du catalogue (SA-96).

La consultation publique (``GET /tarifs``) reste limitée aux tarifs publiés et
valides ; ce service sert l'espace responsable, qui voit aussi les brouillons
et les archives.
"""

from app.core.exceptions import SmartCampusException
from app.services.catalogue_service import BaseCatalogueService, CatalogueRepository
from app.services.formation_service import FormationService
from app.services.programme_pedagogique_service import ProgrammePedagogiqueService


class TarifRepository(CatalogueRepository):
    table = "tarifs"
    columns = (
        "id",
        "programme_id",
        "programme_pedagogique_id",
        "montant",
        "devise",
        "type_frais",
        "description",
        "annee_academique",
        "modalite_paiement",
        "actif",
        "statut_publication",
        "date_debut_validite",
        "date_fin_validite",
    )
    search_columns = ("type_frais", "description", "modalite_paiement")
    entity_label = "Tarif"
    integrity_message = "Ce tarif viole une contrainte d'intégrité."
    database_message = "Erreur base de données lors du traitement du tarif."


class TarifService(BaseCatalogueService):
    repository = TarifRepository
    entity_label = "Tarif"

    @staticmethod
    def _valider(values: dict) -> None:
        programme_id = values["programme_id"]
        pedagogique_id = values["programme_pedagogique_id"]

        if (programme_id is None) == (pedagogique_id is None):
            raise SmartCampusException(
                message=(
                    "Exactement un des deux parents doit être renseigné : "
                    "programme_id ou programme_pedagogique_id."
                ),
                status_code=400,
            )
        if (
            programme_id is not None
            and FormationService.get_formation_by_id(programme_id) is None
        ):
            raise SmartCampusException(
                message=f"Formation ID {programme_id} introuvable.",
                status_code=400,
            )
        if (
            pedagogique_id is not None
            and ProgrammePedagogiqueService.get_programme_pedagogique_by_id(
                pedagogique_id
            )
            is None
        ):
            raise SmartCampusException(
                message=f"Programme pédagogique ID {pedagogique_id} introuvable.",
                status_code=400,
            )

        debut_annee, fin_annee = values["annee_academique"].split("-")
        if int(fin_annee) != int(debut_annee) + 1:
            raise SmartCampusException(
                message="L'année académique doit couvrir deux années consécutives.",
                status_code=400,
            )

        debut = values["date_debut_validite"]
        fin = values["date_fin_validite"]
        if debut is not None and fin is not None and fin < debut:
            raise SmartCampusException(
                message=(
                    "La date de fin de validité doit être supérieure "
                    "ou égale à la date de début."
                ),
                status_code=400,
            )

    @classmethod
    def create(cls, values: dict) -> dict:
        cls._valider(values)
        return cls.repository.insert_row(values)

    @classmethod
    def update(cls, tarif_id: int, changes: dict) -> dict:
        existing = cls.get_or_404(tarif_id)
        changes = dict(changes)

        # Changer de parent libère automatiquement l'ancien.
        for parent, autre in (
            ("programme_id", "programme_pedagogique_id"),
            ("programme_pedagogique_id", "programme_id"),
        ):
            if changes.get(parent) is not None and autre not in changes:
                changes[autre] = None

        cls._valider({**existing, **changes})
        updated = cls.repository.update_row(tarif_id, changes)
        if updated is None:
            raise SmartCampusException(
                message=f"Tarif ID {tarif_id} introuvable.", status_code=404
            )
        return updated
