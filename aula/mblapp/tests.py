from datetime import date
from contextlib import ExitStack
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory

from aula.mblapp.views import notificacions_mes


class NotificacionsMesTests(SimpleTestCase):
    def test_text_for_justified_absence_is_not_retard(self):
        alumne = MagicMock()
        alumne.id = 1
        incidencies = alumne.incidencia_set.filter.return_value
        incidencies.select_related.return_value.order_by.return_value = []
        expulsions = alumne.expulsio_set.filter.return_value
        expulsions.exclude.return_value = []
        alumne.sancio_set.filter.return_value = []

        estat = MagicMock()
        estat.codi_estat = "J"
        estat.__str__.return_value = "Justificada"

        falta = MagicMock()
        falta.impartir.dia_impartir = date(2026, 12, 1)
        falta.impartir.horari.assignatura = "Matèria"
        falta.impartir.horari.hora = "1"
        falta.professor = "Professor"
        falta.estat = estat

        faltes_assistencia = MagicMock()
        faltes_assistencia.select_related.return_value.order_by.return_value = [falta]

        with ExitStack() as stack:
            stack.enter_context(
                patch("aula.mblapp.views.getRol", return_value=(None, None, alumne))
            )
            stack.enter_context(
                patch("aula.mblapp.views.obte_alumne_o_error", return_value=alumne)
            )
            stack.enter_context(
                patch("aula.mblapp.views.valida_acces_responsable_alumne")
            )
            stack.enter_context(
                patch(
                    "aula.mblapp.views.EstatControlAssistencia.objects.filter",
                    return_value=[],
                )
            )
            stack.enter_context(
                patch(
                    "aula.mblapp.views.ControlAssistencia.objects.filter",
                    return_value=faltes_assistencia,
                )
            )
            stack.enter_context(
                patch("aula.mblapp.views.EsUsuariDeLaAPI.has_permission", return_value=True)
            )
            stack.enter_context(patch("aula.mblapp.views.creaNotifUsuari"))
            stack.enter_context(patch("aula.mblapp.views.setNotifElements"))

            request = APIRequestFactory().get("/api/token/notificacions/mes/12/1/")
            response = notificacions_mes(request, mes="12", alumne_id="1")

        self.assertEqual(response.data[1]["text"], "Falta justificada")
