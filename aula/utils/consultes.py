import csv
import re
from datetime import time, timedelta

from django.db.models import Count, F, Max, Q
from django.urls import reverse
from django.utils import timezone

from aula.apps.alumnes.models import Alumne
from aula.apps.avaluacioQualitativa.models import AvaluacioQualitativa
from aula.apps.presencia.models import ControlAssistencia, Impartir
from aula.apps.sortides.models import Sortida
from aula.apps.tutoria.models import Actuacio, Tutor
from aula.apps.usuaris.models import DadesAddicionalsProfessor, LoginUsuari, Professor


def _text(value):
    return "" if value is None else str(value)


def _fmt_date(value):
    return value.strftime("%d/%m/%Y") if value else ""


def _fmt_datetime(value):
    return value.strftime("%d/%m/%Y %H:%M") if value else ""


def _alumne_base(alumne, include_curs=True):
    row = {
        "ralc": _text(alumne.ralc),
        "nom": _text(alumne.nom),
        "cognoms": _text(alumne.cognoms),
        "grup": _text(alumne.grup if alumne.grup_id else ""),
    }
    if include_curs:
        row["curs"] = _text(alumne.grup.curs if alumne.grup_id else "")
    return row


def _unique_emails(values):
    emails = {}
    for value in values:
        if not value:
            continue
        for email in re.split(r"[,;]", value):
            normalized = email.strip().lower()
            if normalized:
                emails.setdefault(normalized, email.strip())
    return "; ".join(emails.values())


def _sanitize_csv_value(value):
    text = _text(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _query_connexions_portal_alumnes_responsables():
    alumnes = list(
        Alumne.objects.filter(data_baixa__isnull=True)
        .select_related("grup__curs__nivell", "user_associat")
        .prefetch_related("responsables__user_associat")
    )

    user_ids = {
        alumne.user_associat_id
        for alumne in alumnes
        if getattr(alumne, "user_associat_id", None)
    }

    for alumne in alumnes:
        for responsable in alumne.responsables.all():
            if responsable.user_associat_id:
                user_ids.add(responsable.user_associat_id)

    login_map = {
        row["usuari_id"]: row
        for row in LoginUsuari.objects.filter(exitos=True, usuari_id__in=user_ids)
        .values("usuari_id")
        .annotate(n_connexions=Count("id"), darrera_connexio=Max("moment"))
    }

    rows = []
    for alumne in alumnes:
        row = _alumne_base(alumne, include_curs=False)
        stats_alumne = login_map.get(alumne.user_associat_id, {})
        row.update(
            {
                "connexions_alumne": stats_alumne.get("n_connexions", 0),
                "ultima_connexio_alumne": _fmt_datetime(
                    stats_alumne.get("darrera_connexio")
                ),
            }
        )

        responsables = list(alumne.get_responsables(compatible=True))
        for idx in range(2):
            responsable = responsables[idx] if idx < len(responsables) else None
            prefix = f"responsable_{idx + 1}"
            if responsable is None:
                row.update(
                    {
                        f"{prefix}_nom": "",
                        f"{prefix}_correu": "",
                        f"{prefix}_telefon": "",
                        f"{prefix}_connexions": 0,
                        f"{prefix}_ultima_connexio": "",
                    }
                )
                continue

            stats_resp = login_map.get(responsable.user_associat_id, {})
            row.update(
                {
                    f"{prefix}_nom": _text(responsable.get_nom()),
                    f"{prefix}_correu": _text(
                        responsable.correu_relacio_familia or responsable.correu
                    ),
                    f"{prefix}_telefon": _text(responsable.telefon),
                    f"{prefix}_connexions": stats_resp.get("n_connexions", 0),
                    f"{prefix}_ultima_connexio": _fmt_datetime(
                        stats_resp.get("darrera_connexio")
                    ),
                }
            )

        rows.append(row)

    return rows


def _query_contactes_alumnes_responsables():
    alumnes = (
        Alumne.objects.filter(data_baixa__isnull=True)
        .select_related("grup__curs__nivell")
        .prefetch_related(
            "responsables",
            "grup__tutor_set__professor",
            "tutorindividualitzat_set__professor",
        )
    )

    rows = []
    for alumne in alumnes:
        row = _alumne_base(alumne, include_curs=False)
        responsables = list(alumne.get_responsables(compatible=True))

        correus = [alumne.correu]
        for responsable in responsables:
            if not responsable:
                continue
            correus.extend([responsable.correu, responsable.correu_relacio_familia])

        row.update(
            {
                "adreca_alumne": _text(alumne.adreca),
                "localitat_alumne": _text(alumne.localitat),
                "municipi_alumne": _text(alumne.municipi),
                "cp_alumne": _text(alumne.cp),
                "tutor": "; ".join(
                    sorted(
                        {
                            _text(tutor.professor)
                            for tutor in list(alumne.grup.tutor_set.all())
                            + list(alumne.tutorindividualitzat_set.all())
                        }
                    )
                ),
                "correus_unificats": _unique_emails(correus),
                "telefons_alumne": _text(alumne.get_telefons()),
            }
        )

        for idx in range(2):
            responsable = responsables[idx] if idx < len(responsables) else None
            prefix = f"responsable_{idx + 1}"
            row[f"{prefix}_nom"] = _text(responsable.get_nom()) if responsable else ""
            row[f"{prefix}_telefon"] = _text(responsable.telefon) if responsable else ""
            row[f"{prefix}_correu"] = (
                _text(responsable.correu_relacio_familia or responsable.correu)
                if responsable
                else ""
            )

        rows.append(row)

    return rows


def _query_actuacions_alumnes_fins_avui():
    avui = timezone.now().date()
    actuacions = Actuacio.objects.filter(
        moment_actuacio__date__lte=avui,
        alumne__data_baixa__isnull=True,
    ).select_related("alumne__grup__curs__nivell", "professional")

    rows = []
    for actuacio in actuacions.order_by("moment_actuacio"):
        row = _alumne_base(actuacio.alumne, include_curs=False)
        row.update(
            {
                "moment_actuacio": _fmt_datetime(actuacio.moment_actuacio),
                "qui_fa_actuacio": _text(actuacio.get_qui_fa_actuacio_display()),
                "amb_qui_es_actuacio": _text(
                    actuacio.get_amb_qui_es_actuacio_display()
                ),
                "assumpte": _text(actuacio.get_assumpte_display()),
                "actuacio": _text(actuacio.actuacio),
                "professional": _text(actuacio.professional),
            }
        )
        rows.append(row)

    return rows


def _query_passa_llista_i_faltes_per_alumne():
    stats = {
        row["alumne_id"]: row
        for row in ControlAssistencia.objects.filter(
            alumne__data_baixa__isnull=True
        )
        .values("alumne_id")
        .annotate(
            n_controls_total=Count("id"),
            n_passa_llista=Count(
                "id", filter=Q(impartir__professor_passa_llista__isnull=False)
            ),
            n_faltes_justificades=Count("id", filter=Q(estat__codi_estat="J")),
            n_faltes_injustificades=Count("id", filter=Q(estat__codi_estat="F")),
        )
    }

    alumnes = Alumne.objects.filter(data_baixa__isnull=True).select_related(
        "grup__curs__nivell"
    )
    rows = []
    for alumne in alumnes:
        row = _alumne_base(alumne, include_curs=False)
        alumne_stats = stats.get(alumne.pk, {})
        row.update(
            {
                "n_controls_total": alumne_stats.get("n_controls_total", 0),
                "n_passa_llista": alumne_stats.get("n_passa_llista", 0),
                "n_faltes_justificades": alumne_stats.get("n_faltes_justificades", 0),
                "n_faltes_injustificades": alumne_stats.get(
                    "n_faltes_injustificades", 0
                ),
            }
        )
        rows.append(row)

    return rows


def _query_alumnes_assistents_avui():
    avui = timezone.now().date()
    alumnes = (
        Alumne.objects.filter(
            data_baixa__isnull=True,
            controlassistencia__impartir__dia_impartir=avui,
            controlassistencia__estat__codi_estat__in=("P", "R", "O"),
        )
        .select_related("grup__curs__nivell")
        .annotate(n_classes_assistides=Count("controlassistencia", distinct=True))
    )

    rows = []
    for alumne in alumnes:
        row = _alumne_base(alumne, include_curs=False)
        row["n_classes_assistides"] = alumne.n_classes_assistides
        rows.append(row)

    return rows


def _query_retards_primera_hora():
    avui = timezone.now().date()
    franges = Q(impartir__horari__hora__nom_franja="1a HORA") | Q(
        impartir__horari__hora__hora_inici=time(14, 50),
        impartir__horari__hora__hora_fi=time(15, 50),
    )
    controls = (
        ControlAssistencia.objects.filter(
            franges,
            estat__codi_estat="R",
            alumne__data_baixa__isnull=True,
            impartir__dia_impartir__lte=avui,
            impartir__dia_impartir__gte=F("alumne__grup__curs__data_inici_curs"),
        )
        .filter(impartir__dia_impartir__lte=F("alumne__grup__curs__data_fi_curs"))
        .select_related(
            "alumne__grup__curs",
            "impartir__horari__assignatura",
            "impartir__horari__hora",
            "impartir__professor_passa_llista",
        )
        .order_by(
            "-impartir__dia_impartir",
            "alumne__grup__curs__nivell__ordre_nivell",
            "alumne__grup__curs__nom_curs",
            "alumne__grup__nom_grup",
            "impartir__horari__hora__hora_inici",
            "alumne__cognoms",
            "alumne__nom",
            "pk",
        )
    )
    return [
        {
            "dia": _fmt_date(control.impartir.dia_impartir),
            "grup": _text(control.alumne.grup),
            "cognoms_i_nom": f"{control.alumne.cognoms}, {control.alumne.nom}",
            "matèria": (
                control.impartir.horari.assignatura.getLongName()
                if control.impartir.horari.assignatura_id
                else ""
            ),
            "professor_passa_llista": _text(control.impartir.professor_passa_llista),
        }
        for control in controls
    ]


def _query_info_activitats_sortides():
    sortides = Sortida.objects.select_related(
        "professor_que_proposa", "departament_que_organitza"
    ).annotate(n_alumnes_convocats=Count("alumnes_convocats", distinct=True))

    rows = []
    for sortida in sortides:
        rows.append(
            {
                "titol": _text(sortida.titol),
                "ambit": _text(sortida.ambit),
                "tipus": _text(sortida.get_tipus_display()),
                "estat": _text(sortida.get_estat_display()),
                "lloc": _text(sortida.ciutat),
                "aprovada_consell_escolar": _text(
                    sortida.get_esta_aprovada_pel_consell_escolar_display()
                ),
                "tipus_pagament": _text(sortida.get_tipus_de_pagament_display()),
                "preu_per_alumne": _text(sortida.preu_per_alumne),
                "mitja_transport": _text(sortida.get_mitja_de_transport_display()),
                "professor_que_proposa": _text(sortida.professor_que_proposa),
                "departament_que_organitza": _text(sortida.departament_que_organitza),
                "data_inici": _fmt_date(sortida.data_inici),
                "data_fi": _fmt_date(sortida.data_fi),
                "n_alumnes_convocats": sortida.n_alumnes_convocats,
            }
        )

    return rows


def _query_guardies_realitzades_professorat():
    imparticions = Impartir.objects.filter(professor_guardia__isnull=False).select_related(
        "professor_guardia",
        "horari__professor",
        "horari__assignatura",
        "horari__grup__curs__nivell",
        "horari__hora",
    )

    rows = []
    for imparticio in imparticions:
        grup = imparticio.horari.grup if imparticio.horari else None
        rows.append(
            {
                "dia": _fmt_date(imparticio.dia_impartir),
                "hora": _text(
                    imparticio.horari.hora if imparticio.horari and imparticio.horari.hora else ""
                ),
                "professor_guardia": _text(imparticio.professor_guardia),
                "professor_falta": _text(
                    imparticio.horari.professor if imparticio.horari else ""
                ),
                "assignatura": _text(
                    imparticio.horari.assignatura if imparticio.horari else ""
                ),
                "grup": _text(grup),
            }
        )

    return rows


def _query_professorat_qualitativa_incompleta():
    rows = []

    for qualitativa in AvaluacioQualitativa.objects.prefetch_related("grups"):
        imparticions = Impartir.objects.filter(
            dia_impartir__gte=qualitativa.data_obrir_avaluacio,
            dia_impartir__lte=qualitativa.data_tancar_avaluacio,
            horari__grup__isnull=False,
            horari__assignatura__isnull=False,
            horari__professor__isnull=False,
        ).select_related("horari__grup", "horari__assignatura", "horari__professor")

        combos = set()
        for imparticio in imparticions:
            if qualitativa not in imparticio.horari.grup.avaluacioqualitativa_set.all():
                continue
            combos.add(
                (
                    imparticio.horari.professor,
                    imparticio.horari.assignatura,
                    imparticio.horari.grup,
                )
            )

        for professor, assignatura, grup in combos:
            q_alumnes_a_avaluar = (
                Q(controlassistencia__impartir__horari__grup=grup)
                & Q(controlassistencia__impartir__horari__assignatura=assignatura)
                & Q(controlassistencia__impartir__horari__professor=professor)
                & Q(
                    controlassistencia__impartir__dia_impartir__gte=(
                        qualitativa.data_obrir_avaluacio - timedelta(days=7)
                    )
                )
                & Q(
                    controlassistencia__impartir__dia_impartir__lte=qualitativa.data_tancar_avaluacio
                )
            )

            n_alumnes_a_avaluar = (
                Alumne.objects.filter(q_alumnes_a_avaluar).distinct().count()
            )
            if n_alumnes_a_avaluar == 0:
                continue

            q_alumnes_avaluats = (
                q_alumnes_a_avaluar
                & Q(respostaavaluacioqualitativa__isnull=False)
                & Q(respostaavaluacioqualitativa__qualitativa=qualitativa)
                & Q(respostaavaluacioqualitativa__professor=professor)
                & Q(respostaavaluacioqualitativa__assignatura=assignatura)
            )
            n_alumnes_avaluats = (
                Alumne.objects.filter(q_alumnes_avaluats).distinct().count()
            )

            n_pendents = n_alumnes_a_avaluar - n_alumnes_avaluats
            if n_pendents <= 0:
                continue

            rows.append(
                {
                    "professor": _text(professor),
                    "avaluacio": _text(qualitativa.nom_avaluacio),
                    "assignatura": _text(assignatura),
                    "grup": _text(grup),
                    "n_alumnes_a_avaluar": n_alumnes_a_avaluar,
                    "n_alumnes_avaluats": n_alumnes_avaluats,
                    "n_pendents": n_pendents,
                }
            )

    return rows


def _query_professorat_sense_foto():
    professors = Professor.objects.all()
    fotos = {
        dada.professor_id: dada
        for dada in DadesAddicionalsProfessor.objects.filter(professor_id__in=professors)
    }

    rows = []
    for professor in professors:
        dada = fotos.get(professor.pk)
        if dada is None or not dada.foto:
            rows.append({"nom_professor": _text(professor)})

    return rows


def _query_alumnat_sense_foto():
    alumnes = Alumne.objects.filter(
        Q(foto__isnull=True) | Q(foto=""),
        data_baixa__isnull=True,
    ).select_related("grup__curs__nivell")
    tutors = Tutor.objects.select_related("professor", "grup")
    tutors_per_grup = {}
    for tutor in tutors:
        tutors_per_grup.setdefault(tutor.grup_id, []).append(_text(tutor.professor))

    rows = []
    for alumne in alumnes:
        noms_tutor = "; ".join(sorted(set(tutors_per_grup.get(alumne.grup_id, []))))
        rows.append(
            {
                "grup": _text(alumne.grup),
                "tutor": noms_tutor,
                "nom": _text(alumne.nom),
                "cognoms": _text(alumne.cognoms),
                "ralc": _text(alumne.ralc),
            }
        )

    return rows


def _query_imparticions_estat_aula():
    avui = timezone.now().date()
    ahir = avui - timedelta(days=1)
    estats = dict(Impartir.ESTAT_NETEJA_AULA_CHOICES)

    rows = []
    for im in (
        Impartir.objects.filter(
            dia_impartir__lte=ahir,
            estat_neteja_aula__isnull=False,
        )
        .exclude(estat_neteja_aula="")
        .select_related(
            "horari",
            "horari__professor",
            "horari__hora",
            "horari__assignatura",
            "horari__grup",
            "horari__aula",
            "professor_guardia",
            "professor_passa_llista",
            "reserva",
            "reserva__aula",
        )
        .order_by("dia_impartir", "horari__hora__hora_inici")
    ):
        rows.append(
            {
                "dia": _fmt_date(im.dia_impartir),
                "hora": _text(im.horari.hora if im.horari and im.horari.hora else ""),
                "hora_inicio": (
                    im.horari.hora.hora_inici.strftime("%H:%M")
                    if im.horari and im.horari.hora and im.horari.hora.hora_inici
                    else ""
                ),
                "hora_fi": (
                    im.horari.hora.hora_fi.strftime("%H:%M")
                    if im.horari and im.horari.hora and im.horari.hora.hora_fi
                    else ""
                ),
                "assignatura": _text(
                    im.horari.assignatura if im.horari and im.horari.assignatura else ""
                ),
                "grup": _text(im.horari.grup if im.horari and im.horari.grup else ""),
                "aula": _text(im.get_nom_aula),
                "professor_imparteix": _text(
                    im.horari.professor if im.horari and im.horari.professor else ""
                ),
                "professor_guardia": _text(im.professor_guardia if im.professor_guardia else ""),
                "professor_passa_llista": _text(
                    im.professor_passa_llista if im.professor_passa_llista else ""
                ),
                "estat_codi": _text(im.estat_neteja_aula or ""),
                "estat_texto": estats.get(im.estat_neteja_aula, "Sense valor"),
                "comentari": _text(im.comentariImpartir or ""),
                "dia_passa_llista": _fmt_datetime(im.dia_passa_llista),
                "reserva_manual": im.esReservaManual(),
                "te_reserva": bool(im.reserva),
                "pot_no_tenir_alumnes": im.pot_no_tenir_alumnes,
            }
        )

    return rows


CONSULTES_REGISTRY = {
    "connexions_portal_alumnes_responsables": {
        "title": "Connexions fetes al portal, per alumne i responsables",
        "builder": _query_connexions_portal_alumnes_responsables,
        "headers": [
            "ralc",
            "nom",
            "cognoms",
            "grup",
            "connexions_alumne",
            "ultima_connexio_alumne",
            "responsable_1_nom",
            "responsable_1_correu",
            "responsable_1_telefon",
            "responsable_1_connexions",
            "responsable_1_ultima_connexio",
            "responsable_2_nom",
            "responsable_2_correu",
            "responsable_2_telefon",
            "responsable_2_connexions",
            "responsable_2_ultima_connexio",
        ],
    },
    "contactes_alumnes_responsables": {
        "title": "Informació de contacte (alumne + responsables + tutor)",
        "builder": _query_contactes_alumnes_responsables,
        "headers": [
            "ralc",
            "nom",
            "cognoms",
            "grup",
            "tutor",
            "adreca_alumne",
            "localitat_alumne",
            "municipi_alumne",
            "cp_alumne",
            "correus_unificats",
            "telefons_alumne",
            "responsable_1_nom",
            "responsable_1_telefon",
            "responsable_1_correu",
            "responsable_2_nom",
            "responsable_2_telefon",
            "responsable_2_correu",
        ],
    },
    "actuacions_alumnes_fins_avui": {
        "title": "Actuacions fetes, per alumne",
        "builder": _query_actuacions_alumnes_fins_avui,
        "headers": [
            "ralc",
            "nom",
            "cognoms",
            "grup",
            "moment_actuacio",
            "qui_fa_actuacio",
            "amb_qui_es_actuacio",
            "assumpte",
            "actuacio",
            "professional",
        ],
    },
    "passa_llista_i_faltes_per_alumne": {
        "title": "Control d'assistència i faltes per alumne",
        "builder": _query_passa_llista_i_faltes_per_alumne,
        "headers": [
            "ralc",
            "nom",
            "cognoms",
            "grup",
            "n_controls_total",
            "n_passa_llista",
            "n_faltes_justificades",
            "n_faltes_injustificades",
        ],
    },
    "alumnes_assistents_avui": {
        "title": "Alumnes que han assistit avui a classe",
        "builder": _query_alumnes_assistents_avui,
        "headers": [
            "ralc",
            "nom",
            "cognoms",
            "grup",
            "n_classes_assistides",
        ],
    },
    "retards_primera_hora": {
        "title": "Retards a primera hora",
        "builder": _query_retards_primera_hora,
        "headers": ["dia", "grup", "cognoms_i_nom", "matèria", "professor_passa_llista"],
    },
    "info_activitats_sortides": {
        "title": "Fitxa completa d'activitats (sortides)",
        "builder": _query_info_activitats_sortides,
        "headers": [
            "titol",
            "ambit",
            "tipus",
            "estat",
            "lloc",
            "aprovada_consell_escolar",
            "tipus_pagament",
            "preu_per_alumne",
            "mitja_transport",
            "professor_que_proposa",
            "departament_que_organitza",
            "data_inici",
            "data_fi",
            "n_alumnes_convocats",
        ],
    },
    "guardies_realitzades_professorat": {
        "title": "Guàrdies realitzades pel professorat",
        "builder": _query_guardies_realitzades_professorat,
        "headers": [
            "dia",
            "hora",
            "professor_guardia",
            "professor_falta",
            "assignatura",
            "grup",
        ],
    },
    "professorat_qualitativa_incompleta": {
        "title": "Professorat amb avaluacio qualitativa incompleta",
        "builder": _query_professorat_qualitativa_incompleta,
        "headers": [
            "professor",
            "avaluacio",
            "assignatura",
            "grup",
            "n_alumnes_a_avaluar",
            "n_alumnes_avaluats",
            "n_pendents",
        ],
    },
    "professorat_sense_foto": {
        "title": "Professorat sense foto",
        "builder": _query_professorat_sense_foto,
        "headers": ["nom_professor"],
    },
    "alumnat_sense_foto": {
        "title": "Alumnat sense foto",
        "builder": _query_alumnat_sense_foto,
        "headers": ["grup", "tutor", "nom", "cognoms", "ralc"],
    },
    "imparticions_estat_aula": {
        "title": "Estat neteja d'aules",
        "builder": _query_imparticions_estat_aula,
        "headers": [
            "dia",
            "hora",
            "hora_inicio",
            "hora_fi",
            "assignatura",
            "grup",
            "aula",
            "professor_imparteix",
            "professor_guardia",
            "professor_passa_llista",
            "estat_codi",
            "estat_texto",
            "comentari",
            "dia_passa_llista",
            "reserva_manual",
            "te_reserva",
            "pot_no_tenir_alumnes",
        ],
    },
}


def get_consultes_for_menu():
    consultes = []
    for slug, config in CONSULTES_REGISTRY.items():
        consultes.append(
            {
                "slug": slug,
                "title": config["title"],
                "url": reverse(
                    "administracio__consultes__exporta",
                    kwargs={"consulta_slug": slug},
                ),
            }
        )
    return consultes


def generate_csv_response(response, headers, rows):
    writer = csv.DictWriter(response, fieldnames=headers)
    writer.writeheader()

    for row in rows:
        sanitized = {key: _sanitize_csv_value(row.get(key, "")) for key in headers}
        writer.writerow(sanitized)
