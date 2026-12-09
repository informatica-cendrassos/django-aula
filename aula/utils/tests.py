import csv
from datetime import datetime
from datetime import timezone as dt_timezone
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import resolve, reverse

from aula.utils.consultes import (
    CONSULTES_REGISTRY,
    _query_actuacions_alumnes_fins_avui,
    _query_alumnat_sense_foto,
    _query_alumnes_assistents_avui,
    _query_connexions_portal_alumnes_responsables,
    _query_contactes_alumnes_responsables,
    _query_imparticions_estat_aula,
    _query_passa_llista_i_faltes_per_alumne,
    _unique_emails,
)


class ConsultesViewsTestCase(TestCase):
    def setUp(self):
        self.direccio_group = Group.objects.create(name="direcció")
        self.professors_group = Group.objects.create(name="professors")

        self.user_direccio = User.objects.create_user(
            username="dir_user",
            password="secret123",
            first_name="Direccio",
            last_name="User",
        )
        self.user_direccio.groups.add(self.direccio_group)

        self.user_professor = User.objects.create_user(
            username="prof_user",
            password="secret123",
            first_name="Profe",
            last_name="SenseFoto",
        )
        self.user_professor.groups.add(self.professors_group)

        self.user_plain = User.objects.create_user(
            username="plain_user",
            password="secret123",
            first_name="Plain",
            last_name="User",
        )

    def test_registry_has_expected_consultes(self):
        self.assertEqual(len(CONSULTES_REGISTRY), 11)
        self.assertIn("imparticions_estat_aula", CONSULTES_REGISTRY)
        self.assertIn("alumnes_assistents_avui", CONSULTES_REGISTRY)

    def test_students_attending_today_query_filters_date_and_attendance_states(self):
        avui = datetime(2026, 12, 9, 12, 0, tzinfo=dt_timezone.utc)
        with patch(
            "aula.utils.consultes.timezone.now", return_value=avui
        ), patch("aula.utils.consultes.Alumne.objects") as alumne_objects:
            alumne_objects.filter.return_value.select_related.return_value.annotate.return_value = []
            rows = _query_alumnes_assistents_avui()

        self.assertEqual(rows, [])
        filters = alumne_objects.filter.call_args.kwargs
        self.assertEqual(
            filters["controlassistencia__impartir__dia_impartir"], avui.date()
        )
        self.assertEqual(
            filters["controlassistencia__estat__codi_estat__in"], ("P", "R", "O")
        )
        self.assertIs(filters["data_baixa__isnull"], True)

    def test_requested_csv_headers_and_title(self):
        for slug in (
            "connexions_portal_alumnes_responsables",
            "contactes_alumnes_responsables",
            "passa_llista_i_faltes_per_alumne",
            "guardies_realitzades_professorat",
            "alumnes_assistents_avui",
        ):
            self.assertNotIn("curs", CONSULTES_REGISTRY[slug]["headers"])

        guardies = CONSULTES_REGISTRY["guardies_realitzades_professorat"]
        self.assertNotIn("nivell", guardies["headers"])
        self.assertIn("Guàrdies", guardies["title"])
        self.assertEqual(CONSULTES_REGISTRY["info_activitats_sortides"]["headers"][4], "lloc")
        self.assertNotIn(
            "curs", CONSULTES_REGISTRY["actuacions_alumnes_fins_avui"]["headers"]
        )

    def test_contact_emails_are_split_and_deduplicated(self):
        result = _unique_emails(
            [
                "carmen@example.com; shared@example.com",
                "shared@example.com, FAMILY@example.com",
                " family@example.com ",
            ]
        )
        self.assertEqual(
            result,
            "carmen@example.com; shared@example.com; FAMILY@example.com",
        )

    def test_aula_cleaning_export_excludes_unchecked_rows(self):
        self.assertNotIn(
            "id", CONSULTES_REGISTRY["imparticions_estat_aula"]["headers"]
        )

        with patch("aula.utils.consultes.Impartir.objects") as impartir_objects:
            queryset = impartir_objects.filter.return_value
            queryset.exclude.return_value.select_related.return_value.order_by.return_value = []

            rows = _query_imparticions_estat_aula()

        self.assertEqual(rows, [])
        self.assertIs(
            impartir_objects.filter.call_args.kwargs["estat_neteja_aula__isnull"],
            False,
        )
        queryset.exclude.assert_called_once_with(estat_neteja_aula="")

    def test_student_exports_exclude_withdrawn_students(self):
        with patch(
            "aula.utils.consultes.Alumne.objects"
        ) as alumne_objects, patch(
            "aula.utils.consultes.LoginUsuari.objects"
        ) as login_objects:
            alumne_objects.filter.return_value.select_related.return_value.prefetch_related.return_value = []
            login_objects.filter.return_value.values.return_value.annotate.return_value = []
            _query_connexions_portal_alumnes_responsables()
        self.assertIs(
            alumne_objects.filter.call_args.kwargs["data_baixa__isnull"], True
        )

        with patch("aula.utils.consultes.Alumne.objects") as alumne_objects:
            alumne_objects.filter.return_value.select_related.return_value.prefetch_related.return_value = []
            _query_contactes_alumnes_responsables()
        self.assertIs(
            alumne_objects.filter.call_args.kwargs["data_baixa__isnull"], True
        )

        with patch("aula.utils.consultes.Actuacio.objects") as actuacio_objects:
            actuacio_objects.filter.return_value.select_related.return_value.order_by.return_value = []
            _query_actuacions_alumnes_fins_avui()
        self.assertIs(
            actuacio_objects.filter.call_args.kwargs[
                "alumne__data_baixa__isnull"
            ],
            True,
        )

        with patch(
            "aula.utils.consultes.ControlAssistencia.objects"
        ) as control_objects, patch(
            "aula.utils.consultes.Alumne.objects"
        ) as alumne_objects:
            control_objects.filter.return_value.values.return_value.annotate.return_value = []
            alumne_objects.filter.return_value.select_related.return_value = []
            _query_passa_llista_i_faltes_per_alumne()
        self.assertIs(
            control_objects.filter.call_args.kwargs[
                "alumne__data_baixa__isnull"
            ],
            True,
        )
        self.assertIs(
            alumne_objects.filter.call_args.kwargs["data_baixa__isnull"], True
        )

        with patch("aula.utils.consultes.Alumne.objects") as alumne_objects:
            alumne_objects.filter.return_value.select_related.return_value = []
            _query_alumnat_sense_foto()
        self.assertIs(
            alumne_objects.filter.call_args.kwargs["data_baixa__isnull"], True
        )

    def test_consultes_route_uses_its_own_menu_segment(self):
        route = resolve(reverse("administracio__consultes__llista"))
        self.assertEqual(route.url_name.split("__")[1], "consultes")

    def test_list_requires_login(self):
        url = reverse("administracio__consultes__llista")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

    def test_list_requires_group_direccio(self):
        self.client.login(username="plain_user", password="secret123")
        url = reverse("administracio__consultes__llista")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_list_for_direccio_shows_consultes(self):
        self.client.login(username="dir_user", password="secret123")
        url = reverse("administracio__consultes__llista")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Consultes")
        self.assertContains(response, "Professorat sense foto")

    def test_export_invalid_slug_returns_404(self):
        self.client.login(username="dir_user", password="secret123")
        url = reverse(
            "administracio__consultes__exporta",
            kwargs={"consulta_slug": "no_existeix"},
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_export_professorat_sense_foto_returns_csv(self):
        self.client.login(username="dir_user", password="secret123")
        url = reverse(
            "administracio__consultes__exporta",
            kwargs={"consulta_slug": "professorat_sense_foto"},
        )
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment; filename=", response["Content-Disposition"])

        content = response.content.decode("utf-8")
        reader = csv.DictReader(StringIO(content))
        rows = list(reader)

        self.assertEqual(reader.fieldnames, ["nom_professor"])
        self.assertTrue(
            any("Profe Sensefoto" in row["nom_professor"] for row in rows),
            "El CSV hauria d'incloure el professor sense foto.",
        )
