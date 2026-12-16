# Especificació Funcional i Tècnica: Opció "Consultes" a Admin

## 1. Objectiu

Afegir una nova opció de menú anomenada **Consultes** dins de **Admin > Sincronitza** a la pantalla `/utils/opcionsSincro/` perquè els usuaris del grup `direcció` puguin executar consultes predefinides i exportar-ne els resultats en format CSV.

La implementació ha de reutilitzar el patró MVT actual del projecte, mantenir les regles de permisos basades en grups i respectar els criteris d'integritat de dades documentats a `docs/database.md`, `docs/business_rules.md` i `docs/architecture.md`.

## 2. Abast

Inclou:

- Nova entrada de menú `Consultes` sota `Admin`.
- Pantalla de llistat de consultes disponibles.
- Execució de cada consulta des del backend.
- Generació i descàrrega d'un fitxer CSV per consulta.
- Control d'accés exclusiu per al grup `direcció`.

No inclou:

- Canvis d'esquema de base de dades.
- Canvis en migracions existents.
- Canvis a `settings.py` o `settings_local.py`.

## 3. Integració amb l'arquitectura actual

### 3.1 Navegació i menú

- El bloc de menú Admin es defineix a `aula/utils/menu.py`.
- La pantalla base de sincronització fa servir la ruta `administracio__sincronitza__blanc` (`/utils/opcionsSincro/`) a `aula/utils/urls.py`.
- S'afegirà una nova entrada de submenú:
  - Text: `Consultes`
  - Nom de vista suggerit: `administracio__consultes__llista`
  - Ha de ser un submenú directe d'Admin, al mateix nivell que `Sincronitza`.

### 3.2 Rutes i vistes (proposta)

Crear rutes a `aula/utils/urls.py`:

- `^opcionsSincro/consultes/$` -> llistat de consultes.
- `^opcionsSincro/consultes/exporta/(?P<consulta_slug>[a-z0-9_-]+)/$` -> descàrrega CSV.

Vistes al mòdul d'utilitats (suggeriment):

- `consultes_list(request)`
- `consultes_export(request, consulta_slug)`

Decoradors obligatoris:

- `@login_required`
- `@group_required(["direcció"])`

## 4. Catàleg inicial de consultes

Cada consulta té títol funcional (UI), `slug` tècnic i sortida CSV.

### C01. Activitat d'accés al portal per alumne i responsables

- **Slug**: `connexions_portal_alumnes_responsables`
- **Descripció**: Obtenir, per alumne i els seus responsables, nombre de connexions i data de l'última connexió.
- **Models principals**:
  - `alumnes.Alumne`
  - `relacioFamilies.Responsable`
  - `usuaris.LoginUsuari`
  - `auth.User` associat a alumne/responsable
- **Camps mínims CSV**:
  - `ralc`, `nom`, `cognoms`, `grup`
  - `connexions_alumne`, `ultima_connexio_alumne`
  - `responsable_1_nom`, `responsable_1_correu`, `responsable_1_telefon`, `responsable_1_connexions`, `responsable_1_ultima_connexio`
  - `responsable_2_nom`, `responsable_2_correu`, `responsable_2_telefon`, `responsable_2_connexions`, `responsable_2_ultima_connexio`
- **Regles de càlcul**:
  - Només `LoginUsuari.exitos=True`.
  - Si no existeix `user_associat` o no hi ha logins, retornar `0` i buit a la data.
  - Excloure alumnes de baixa (`data_baixa` no nul·la) per defecte.

### C02. Informació de contacte (alumne + responsables+tutor)

- **Slug**: `contactes_alumnes_responsables`
- **Descripció**: Obtenir correus sense duplicats, adreça i telèfons d'alumne i responsables.
- **Models principals**:
  - `alumnes.Alumne`
  - `relacioFamilies.Responsable`
- **Camps mínims CSV**:
  - `ralc`, `nom`, `cognoms`, `grup`
  - `tutor`
  - `adreca_alumne`, `localitat_alumne`, `municipi_alumne`, `cp_alumne`
  - `correus_unificats`
  - `telefons_alumne`
  - `responsable_1_nom`, `responsable_1_telefon`, `responsable_1_correu`
  - `responsable_2_nom`, `responsable_2_telefon`, `responsable_2_correu`
- **Regles de càlcul**:
  - Excloure alumnes amb `data_baixa` informada.
  - Mostrar els tutors del grup i els tutors individualitzats de l'alumne, sense duplicats.
  - Construir `correus_unificats` amb conjunt únic de:
    - `alumne.correu`
    - `responsable.correu`
    - `responsable.correu_relacio_familia`
  - Normalitzar majúscules/minúscules i retallar espais en deduplicar.

### C03. Actuacions per alumne fins avui

- **Slug**: `actuacions_alumnes_fins_avui`
- **Descripció**: Exportar actuacions registrades per alumne fins a la data actual.
- **Models principals**:
  - `tutoria.Actuacio`
  - `alumnes.Alumne`
- **Camps mínims CSV**:
  - `ralc`, `nom`, `cognoms`, `grup`
  - `moment_actuacio`, `qui_fa_actuacio`, `amb_qui_es_actuacio`, `assumpte`, `actuacio`
  - `professional`
- **Regles de càlcul**:
  - Filtre `moment_actuacio__date <= today()`.
  - Excloure alumnes amb `data_baixa` informada.
  - Mantenir l'ordre cronològic ascendent (`moment_actuacio`).

### C04. Traçabilitat de passar llista i faltes per alumne

- **Slug**: `passa_llista_i_faltes_per_alumne`
- **Descripció**: Nombre de vegades amb pas de llista i faltes justificades/injustificades per alumne.
- **Models principals**:
  - `presencia.Impartir`
  - `presencia.ControlAssistencia`
  - `presencia.EstatControlAssistencia`
  - `alumnes.Alumne`
- **Camps mínims CSV**:
  - `ralc`, `nom`, `cognoms`, `grup`
  - `n_controls_total`
  - `n_passa_llista`
  - `n_faltes_justificades`
  - `n_faltes_injustificades`
- **Regles de càlcul**:
  - Incloure només alumnes amb `data_baixa` nul·la.
  - `n_passa_llista`: controls on `impartir.professor_passa_llista` no és nul.
  - `n_faltes_justificades`: estat `codi_estat='J'`.
  - `n_faltes_injustificades`: estat `codi_estat='F'`.
  - Mantenir coherència amb informes existents de presència/tutoria.

### C05. Fitxa completa d'activitats (sortides)

- **Slug**: `info_activitats_sortides`
- **Descripció**: Obtenir informació detallada d'activitats.
- **Models principals**:
  - `sortides.Sortida`
  - `usuaris.Departament`
  - `usuaris.Professor`
- **Camps mínims CSV**:
  - `titol`
  - `ambit`
  - `tipus` (display)
  - `estat` (display)
  - `lloc`
  - `aprovada_consell_escolar` (display)
  - `tipus_pagament` (display)
  - `preu_per_alumne`
  - `mitja_transport` (display)
  - `professor_que_proposa`
  - `departament_que_organitza`
  - `data_inici`
  - `data_fi`
  - `n_alumnes_convocats`
- **Regles de càlcul**:
  - `n_alumnes_convocats = alumnes_convocats.count()`.
  - Mostrar camps d'elecció amb la seva etiqueta llegible (`get_<field>_display`).

### C06. Guàrdies realitzades pel professorat

- **Slug**: `guardies_realitzades_professorat`
- **Descripció**: Imparticions amb guàrdia registrada.
- **Models principals**:
  - `presencia.Impartir`
  - `horaris.Horari`
  - `assignatures.Assignatura`
- **Camps mínims CSV**:
  - `dia`
  - `hora`
  - `professor_guardia`
  - `professor_falta` (professor titular de l'horari)
  - `assignatura`
  - `grup`
- **Regles de càlcul**:
  - Filtrar `professor_guardia__isnull=False`.
  - `professor_falta = impartir.horari.professor`.

### C07. Professorat amb avaluació qualitativa incompleta

- **Slug**: `professorat_qualitativa_incompleta`
- **Descripció**: Detectar professorat que no ha avaluat tots els alumnes assignats a qualitativa.
- **Models principals**:
  - `avaluacioQualitativa.AvaluacioQualitativa`
  - `avaluacioQualitativa.RespostaAvaluacioQualitativa`
  - `presencia.Impartir`
  - `alumnes.Alumne`
- **Camps mínims CSV**:
  - `professor`
  - `avaluacio`
  - `assignatura`
  - `grup`
  - `n_alumnes_a_avaluar`
  - `n_alumnes_avaluats`
  - `n_pendents`
- **Regles de càlcul**:
  - Reutilitzar el mateix criteri de càlcul que la vista de qualitativa de professorat:
    - alumnes a avaluar per imparticions reals en finestra d'avaluació.
    - alumnes avaluats per respostes a la mateixa `qualitativa` + `assignatura` + `professor`.
  - Exportar només files amb `n_pendents > 0`.

### C08. Professorat sense foto

- **Slug**: `professorat_sense_foto`
- **Descripció**: Professors sense foto carregada.
- **Models principals**:
  - `usuaris.Professor`
  - `usuaris.DadesAddicionalsProfessor`
- **Camps mínims CSV**:
  - `nom_professor`
- **Regles de càlcul**:
  - Considerar sense foto quan:
    - no existeix `DadesAddicionalsProfessor`, o
    - `DadesAddicionalsProfessor.foto` és nul·la/buida.

### C09. Alumnat sense foto (amb grup i tutor)

- **Slug**: `alumnat_sense_foto`
- **Descripció**: Alumnes sense foto, incloent-hi tutor de grup.
- **Models principals**:
  - `alumnes.Alumne`
  - `tutoria.Tutor`
  - `usuaris.Professor`
- **Camps mínims CSV**:
  - `grup`
  - `tutor`
  - `nom`
  - `cognoms`
  - `ralc`
- **Regles de càlcul**:
  - Filtrar `alumne.foto` buida/nul·la.
  - Excloure alumnes amb `data_baixa` informada.
  - Si un grup té més d'un tutor, concatenar noms amb `; `.

### C10. Estat d'aules per impartició (basada en codi facilitat)

- **Slug**: `imparticions_estat_aula`
- **Descripció**: Exportar l'estat de neteja i metadades d'imparticions fins ahir.
- **Model principal**:
  - `presencia.Impartir`
- **Camps CSV (exactes)**:
  - `dia`, `hora`, `hora_inicio`, `hora_fi`, `assignatura`, `grup`, `aula`,
  - `professor_imparteix`, `professor_guardia`, `professor_passa_llista`,
  - `estat_codi`, `estat_texto`, `comentari`, `dia_passa_llista`,
  - `reserva_manual`, `te_reserva`, `pot_no_tenir_alumnes`
- **Regles de càlcul**:
  - Reproduir la lògica lliurada per l'usuari:
    - filtre `dia_impartir__lte=ahir`
    - excloure imparticions amb `estat_neteja_aula` nul o buit
    - `select_related` d'horari/professor/grup/aula/reserva
    - mapatge de `ESTAT_NETEJA_AULA_CHOICES`
  - Ordre: `dia_impartir`, `horari__hora__hora_inici`.

### C11. Alumnes que han assistit avui a classe

- **Slug**: `alumnes_assistents_avui`
- **Descripció**: Llistar alumnes amb assistència registrada avui i indicar el nombre de classes assistides.
- **Models principals**:
  - `alumnes.Alumne`
  - `presencia.ControlAssistencia`
  - `presencia.Impartir`
  - `presencia.EstatControlAssistencia`
- **Camps mínims CSV**:
  - `ralc`, `nom`, `cognoms`, `grup`
  - `n_classes_assistides`
- **Regles de càlcul**:
  - Limitar `impartir.dia_impartir` a la data d'avui, segons la timezone del projecte.
  - Considerar assistència els estats `P` (present), `R` (retard) i `O` (presència reconeguda pels informes del projecte).
  - Excloure faltes (`F`, `J`), controls sense estat i alumnes de baixa.
  - Retornar una sola fila per alumne i comptar els controls d'assistència diferents del dia.

### C12. Retards a primera hora

- **Slug**: `retards_primera_hora`
- **Camps CSV**: `dia`, `grup`, `cognoms_i_nom`, `matèria`, `professor_passa_llista`.
- **Regles**: una fila per control amb estat `R` d'un alumne actiu, en la franja anomenada `1a HORA` o entre les 14:50 i les 15:50. La data ha de ser entre l'inici i la fi del curs del grup actual de l'alumne i no posterior a avui. Si manca alguna de les dues dates del curs, el control queda exclòs. Ordenació per dia descendent.

## 5. Requisits de dades i format CSV

### 5.1 Requisits comuns

- Codificació UTF-8.
- Primera fila amb capçaleres.
- Separador estàndard `,` i escape/quote segons `csv` de Python.
- Data/hora en format llegible per a usuari (`%d/%m/%Y` o `%d/%m/%Y %H:%M`).
- Nom de fitxer suggerit: `consulta_<slug>_<YYYYmmdd_HHMMSS>.csv`.

### 5.2 Sanejament de sortida

Per evitar CSV injection a cel.les que comencen per `=`, `+`, `-`, `@`:

- Prefixar amb `'` abans d'escriure al CSV.
- Aplicar sanejament a tots els camps de text lliure (`comentari`, `actuacio`, etc.).

## 6. Validacions funcionals

### 6.1 Permisos i accés

- Si l'usuari no està autenticat: redirecció estàndard a login.
- Si està autenticat però no pertany a `direcció`: `Http404` (patró actual `group_required`).
- L'endpoint d'exportació ha de validar `consulta_slug` contra catàleg tancat.

### 6.2 Integritat de paràmetres

- Rebutjar slugs no registrats.
- No executar SQL dinàmic lliure.
- Les consultes amb data actual han de fer servir timezone del projecte (`Europe/Madrid`).

### 6.3 Consistència de dades

- Quan faltin relacions opcionals (usuari associat, responsable, aula, departament, etc.), exportar cadena buida.
- No trencar mai l'exportació per un registre incomplet.
- Excloure entitats de baixa quan apliqui a l'ús operatiu (per defecte: alumnat amb `data_baixa` no nul·la).

## 7. Requisits no funcionals

- Optimització ORM obligatòria amb `select_related`/`prefetch_related`.
- Mantenir memòria acotada: escriptura per streaming o iteració per lots quan sigui viable.
- Auditoria recomanada: registrar execució a `usuaris.Accio` amb tipus descriptiu per traçabilitat.

## 8. Disseny tècnic recomanat

### 8.1 Registre central de consultes

Definir un catàleg únic al backend, per exemple:

- `CONSULTES_REGISTRY = {slug: {title, builder, filename_prefix, headers}}`

Cada `builder(request)` retorna iterable de diccionaris per a CSV.

### 8.2 Separació per capes

- `views.py`: permisos, selecció de consulta, resposta HTTP.
- `services/consultes.py`: lògica ORM de cada consulta.
- `serializers_csv.py` (opcional): normalització de formats i sanejament anti-injecció.

## 9. Pla de proves (Django TestCase)

### 9.1 Tests de permisos

1. Usuari anònim no accedeix al llistat.
2. Usuari autenticat sense grup `direcció` rep denegació (`Http404`).
3. Usuari amb grup `direcció` accedeix al llistat i pot descarregar CSV.

### 9.2 Tests de routing i menú

1. El nom `administracio__sincronitza__consultes` resol correctament.
2. L'entrada `Consultes` apareix a l'arbre de menú Admin per a `direcció`.

### 9.3 Tests de catàleg i validació

1. `consulta_slug` invàlid retorna error controlat (404).
2. Cada slug vàlid retorna CSV amb capçalera no buida.
3. El nom de fitxer segueix el patró definit.

### 9.4 Tests per consulta (mínims)

1. **C01**: recompte de logins i última connexió correctes per a alumne i responsable.
2. **C02**: deduplicació de correus correcta (sense repetir majúscules/minúscules).
3. **C03**: no hi apareixen actuacions futures.
4. **C04**: còmput correcte de `J` i `F`.
5. **C05**: camps d'activitat i `n_alumnes_convocats` correctes.
6. **C06**: només imparticions amb guàrdia i professor titular informat.
7. **C07**: només professorat amb pendents (`n_pendents > 0`).
8. **C08**: inclou professors sense registre addicional i sense foto.
9. **C09**: alumnes sense foto amb tutor concatenat si hi ha múltiples tutors.
10. **C10**: columnes exactes i mapatge d'estat d'aula correcte.
11. **C11**: només controls d'avui amb estat de presència; una fila per alumne i recompte correcte.
12. **C12**: retards dins del curs i fins avui, només a les dues franges, amb dades i ordre correctes.

### 9.5 Tests de format CSV

1. Capçaleres en ordre esperat.
2. UTF-8 vàlid.
3. Sanejament anti-injecció aplicat en camps de text.

### 9.6 Test de rendiment bàsic

1. Dataset de mida mitjana sense error ni timeout.
2. Verificació de no creixement exponencial de queries (ús de `select_related`/`prefetch_related`).

## 10. Criteris d'acceptació

- Des d'Admin, un usuari de `direcció` veu l'opció `Consultes`.
- La pantalla mostra les 12 consultes disponibles.
- Cada consulta descarrega un CSV vàlid amb les columnes definides.
- Permisos i validacions compleixen el patró del projecte.
- La suite de tests nova/actualitzada passa amb `python manage.py test`.

## 11. Riscos i mitigacions

- **Risc**: Ambigüitat en el còmput d'alumnat a avaluar a qualitativa.
  - **Mitigació**: Reutilitzar exactament el criteri de `lesMevesAvaluacionsQualitatives`.
- **Risc**: Camps històrics/deprecats en alumnat i responsables.
  - **Mitigació**: Prioritzar relacions actuals (`responsables`) i deixar fallback controlat a buit.
- **Risc**: Exportacions grans.
  - **Mitigació**: optimització ORM, iteradors i resposta en streaming si cal.

## 12. Notes d'implementació segura

- No exposar secrets ni dades de configuració sensible.
- No tocar migracions existents.
- Mantenir compatibilitat amb el patró de permisos per grups del repositori.
