# This Python file uses the following encoding: utf-8
"""
This file demonstrates writing tests using the unittest module. These will pass
when you run "manage.py test".

Replace this with more appropriate tests for your application.
"""

from datetime import datetime

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase

from aula.apps.alumnes.models import Alumne, Curs
from aula.apps.sortides.models import Sortida, SortidaPagament


class SimpleTest(TestCase):
    def test_basic_addition(self):
        """
        Tests that 1 + 1 always equals 2.
        """
        self.assertEqual(1 + 1, 2)


class RetornarPagamentTest(TestCase):
    def setUp(self):
        # Crear grupos necesarios
        self.grup_sortides = Group.objects.create(name="sortides")
        self.grup_secretaria = Group.objects.create(name="secretaria")

        # Crear usuario con ambos grupos
        self.user = User.objects.create_user(
            username="testuser", password="testpass123"
        )
        self.user.groups.add(self.grup_sortides, self.grup_secretaria)

        # Crear cursor de base de datos
        self.client = Client()

        # Crear datos de prueba
        curs = Curs.objects.create(
            codi="1A",
            codi_curs="1",
            nom="1r A",
        )

        alumne = Alumne.objects.create(
            codi="ALUM001",
            nom="Alumne Test",
            cognoms="Prova",
            curs=curs,
        )

        sortida = Sortida.objects.create(
            codi="SORT001",
            titol="Sortida Test",
            tipus="P",
            tipus_de_pagament="ON",
            preu_per_alumne=100,
        )

        pagament = SortidaPagament.objects.create(
            alumne=alumne,
            sortida=sortida,
            pagament_realitzat=True,
            data_hora_pagament=datetime.now(),
            ordre_pagament="TEST-1234",
            observacions="Pagament online",
        )

        self.sortida = sortida
        self.pagament = pagament

    def test_retornar_pagament_requires_login(self):
        """Test que retornar pagament requiere login"""
        response = self.client.get(
            f"/sortides/retornarPagament/{self.pagament.pk}/"
        )
        self.assertEqual(response.status_code, 302)  # Redirect a login

    def test_retornar_pagament_requires_groups(self):
        """Test que solo usuarios en ambos grupos pueden acceder"""
        # Login sin los grupos correctos
        user_no_grupos = User.objects.create_user(
            username="nogroups", password="testpass123"
        )
        self.client.login(username="nogroups", password="testpass123")

        response = self.client.get(
            f"/sortides/retornarPagament/{self.pagament.pk}/"
        )
        self.assertEqual(response.status_code, 404)  # Http404

    def test_retornar_pagament_success(self):
        """Test que el retorno de pagamento funciona correctamente"""
        self.client.login(username="testuser", password="testpass123")

        response = self.client.post(
            f"/sortides/retornarPagament/{self.pagament.pk}/",
            {
                "alumne": str(self.pagament.alumne),
                "sortida": str(self.pagament.sortida),
                "preu": str(self.sortida.preu_per_alumne),
                "codi_pagament": self.pagament.ordre_pagament,
                "motiu_devolucio": "Motiu de prova",
            },
        )

        # Verificar que el pagamento fue actualizado
        self.pagament.refresh_from_db()
        self.assertFalse(self.pagament.pagament_realitzat)
        self.assertIn("Retornat", self.pagament.observacions)
        self.assertIn("Motiu de prova", self.pagament.observacions)

        # Verificar que redirige a detallPagament
        self.assertEqual(response.status_code, 302)

