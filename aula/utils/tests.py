import csv
from datetime import date, datetime, time
from datetime import timezone as dt_timezone
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import RequestFactory, TestCase
from django.urls import resolve, reverse

from aula.apps.alumnes.models import Alumne, Curs, Grup, Nivell
from aula.apps.assignatures.models import Assignatura
from aula.apps.horaris.models import DiaDeLaSetmana, FranjaHoraria, Horari
from aula.apps.presencia.models import (
    ControlAssistencia,
    EstatControlAssistencia,
    Impartir,
)
from aula.apps.tutoria.models import Tutor, TutorIndividualitzat
from aula.apps.usuaris.models import Professor
from aula.utils.consultes import (
    CONSULTES_REGISTRY,
    _query_actuacions_alumnes_fins_avui,
    _query_alumnat_sense_foto,
    _query_alumnes_assistents_avui,
    _query_connexions_portal_alumnes_responsables,
    _query_contactes_alumnes_responsables,
    _query_imparticions_estat_aula,
    _query_passa_llista_i_faltes_per_alumne,
    _query_retards_primera_hora,
    _unique_emails,
)
from aula.utils.views import consultes_export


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
        self.assertEqual(len(CONSULTES_REGISTRY), 12)
        self.assertIn("imparticions_estat_aula", CONSULTES_REGISTRY)
        self.assertIn("alumnes_assistents_avui", CONSULTES_REGISTRY)
        self.assertIn("retards_primera_hora", CONSULTES_REGISTRY)

    def test_retards_primera_hora_in_school_year(self):
        nivell = Nivell.objects.create(nom_nivell="ESO")
        curs = Curs.objects.create(
            nivell=nivell,
            nom_curs="1",
            nom_curs_complert="1 ESO",
            data_inici_curs=date(2026, 9, 1),
            data_fi_curs=date(2027, 6, 30),
        )
        grup = Grup.objects.create(curs=curs, nom_grup="A")
        altre_grup = Grup.objects.create(curs=curs, nom_grup="B")
        alumne, baixa = Alumne.objects.bulk_create([
            Alumne(grup=grup, nom="Anna", cognoms="Serra", aruco_marker=1),
            Alumne(grup=grup, nom="Pau", cognoms="Baixa", aruco_marker=2,
                   data_baixa=date(2026, 10, 1)),
        ])
        dia = DiaDeLaSetmana.objects.create(
            n_dia_uk=1, n_dia_ca=0, dia_2_lletres="DL",
            dia_de_la_setmana="Dilluns", es_festiu=False,
        )
        mati = FranjaHoraria.objects.create(
            nom_franja="1a HORA", hora_inici=time(8), hora_fi=time(9)
        )
        tarda = FranjaHoraria.objects.create(hora_inici=time(14, 50), hora_fi=time(15, 50))
        altra = FranjaHoraria.objects.create(hora_inici=time(10), hora_fi=time(11))
        assignatura = Assignatura.objects.create(codi_assignatura="MAT", nom_assignatura="Matemàtiques")
        professor = Professor.objects.get(pk=self.user_professor.pk)
        altre_alumne = Alumne.objects.create(
            grup=altre_grup,
            nom="Berta",
            cognoms="Serra",
            aruco_marker=3,
        )
        altre_horari = Horari.objects.create(
            assignatura=assignatura,
            professor=professor,
            grup=altre_grup,
            dia_de_la_setmana=dia,
            hora=mati,
            es_actiu=True,
        )
        horaris = [
            Horari.objects.create(
                assignatura=assignatura, professor=professor, grup=grup,
                dia_de_la_setmana=dia, hora=franja, es_actiu=True,
            )
            for franja in (mati, tarda, altra)
        ]
        retard = EstatControlAssistencia.objects.create(codi_estat="R", nom_estat="Retard")
        present = EstatControlAssistencia.objects.create(codi_estat="P", nom_estat="Present")
        sessions = Impartir.objects.bulk_create([
            Impartir(horari=horaris[0], dia_impartir=date(2026, 12, 15), professor_passa_llista=professor),
            Impartir(horari=horaris[1], dia_impartir=date(2026, 12, 14), professor_passa_llista=professor),
            Impartir(horari=horaris[0], dia_impartir=date(2026, 8, 31)),
            Impartir(horari=horaris[0], dia_impartir=date(2026, 12, 16)),
            Impartir(horari=horaris[2], dia_impartir=date(2026, 12, 15)),
            Impartir(horari=horaris[0], dia_impartir=date(2026, 12, 13)),
        ])
        ControlAssistencia.objects.bulk_create([
            ControlAssistencia(alumne=alumne, impartir=session, estat=retard)
            for session in sessions[:5]
        ] + [
            ControlAssistencia(alumne=alumne, impartir=sessions[5], estat=present),
            ControlAssistencia(alumne=baixa, impartir=sessions[0], estat=retard),
        ])
        sessio_altre_grup = Impartir.objects.create(
            horari=altre_horari,
            dia_impartir=date(2026, 12, 15),
            professor_passa_llista=professor,
        )
        ControlAssistencia.objects.bulk_create(
            [
                ControlAssistencia(
                    alumne=altre_alumne,
                    impartir=sessio_altre_grup,
                    estat=retard,
                )
            ]
        )
        with patch("aula.utils.consultes.timezone.now", return_value=datetime(2026, 12, 15, 12, tzinfo=dt_timezone.utc)):
            rows = _query_retards_primera_hora()

        self.assertEqual(
            [row["dia"] for row in rows],
            ["15/12/2026", "15/12/2026", "14/12/2026"],
        )
        self.assertEqual(
            [row["grup"] for row in rows],
            [str(grup), str(altre_grup), str(grup)],
        )
        self.assertEqual(rows[0]["cognoms_i_nom"], "Serra, Anna")
        self.assertEqual(rows[0]["grup"], str(grup))
        self.assertEqual(rows[0]["matèria"], "Matemàtiques")
        self.assertEqual(rows[0]["professor_passa_llista"], str(professor))

        url = reverse(
            "administracio__consultes__exporta",
            kwargs={"consulta_slug": "retards_primera_hora"},
        )
        request = RequestFactory().get(url)
        request.user = self.user_direccio
        with patch("aula.utils.consultes.timezone.now", return_value=datetime(2026, 12, 15, 12, tzinfo=dt_timezone.utc)):
            response = consultes_export(request, consulta_slug="retards_primera_hora")
        self.assertEqual(response.status_code, 200)
        reader = csv.DictReader(StringIO(response.content.decode("utf-8")))
        self.assertEqual(
            reader.fieldnames,
            ["dia", "grup", "cognoms_i_nom", "matèria", "professor_passa_llista"],
        )
        csv_rows = list(reader)
        self.assertEqual(
            [row["dia"] for row in csv_rows],
            ["15/12/2026", "15/12/2026", "14/12/2026"],
        )
        self.assertEqual(
            [row["grup"] for row in csv_rows],
            [str(grup), str(altre_grup), str(grup)],
        )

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

    def test_contact_export_includes_group_and_individual_tutors(self):
        nivell = Nivell.objects.create(nom_nivell="ESO")
        curs = Curs.objects.create(
            nivell=nivell,
            nom_curs="1",
            nom_curs_complert="1 ESO",
            data_inici_curs=date(2026, 9, 1),
            data_fi_curs=date(2027, 6, 30),
        )
        grup = Grup.objects.create(curs=curs, nom_grup="A")
        grup_individual = Grup.objects.create(curs=curs, nom_grup="B")
        alumne_grup = Alumne(
            grup=grup,
            nom="Anna",
            cognoms="Serra",
            data_neixement=date(2012, 1, 1),
            aruco_marker=1,
        )
        alumne_individual = Alumne(
            grup=grup_individual,
            nom="Arnau",
            cognoms="Arias Gironella",
            data_neixement=date(2012, 2, 1),
            aruco_marker=2,
        )
        Alumne.objects.bulk_create([alumne_grup, alumne_individual])
        professor_grup = Professor.objects.get(pk=self.user_professor.pk)
        Tutor.objects.create(professor=professor_grup, grup=grup)
        user_tutor_individual = User.objects.create_user(
            username="tutor_individual",
            first_name="Tutor",
            last_name="Individual",
        )
        user_tutor_individual.groups.add(self.professors_group)
        professor_individual = Professor.objects.get(pk=user_tutor_individual.pk)
        TutorIndividualitzat.objects.create(
            professor=professor_individual, alumne=alumne_individual
        )

        with patch(
            "aula.utils.consultes.timezone.now",
            return_value=datetime(2026, 12, 16, 12, tzinfo=dt_timezone.utc),
        ):
            rows = CONSULTES_REGISTRY["contactes_alumnes_responsables"]["builder"]()

        self.assertEqual(len(rows), 2)
        rows_by_cognoms = {row["cognoms"]: row for row in rows}
        self.assertEqual(rows_by_cognoms["Serra"]["tutor"], str(professor_grup))
        self.assertEqual(
            rows_by_cognoms["Arias Gironella"]["tutor"],
            str(professor_individual),
        )
        self.assertEqual(
            CONSULTES_REGISTRY["contactes_alumnes_responsables"]["title"],
            "Informació de contacte (alumne + responsables+tutor)",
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
