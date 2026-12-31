# Schéma de données Manssuétude Workspace

**Ce dossier existe à l'identique dans les deux dépôts** (`espace-membre`
et `Espace-Bureau`). En cas d'écart, la branche `develop` de
l'**Espace Membre fait foi**, car il possède le schéma `public`.

Comment le garder à jour :

1. La PR qui change une table, une colonne, une vue ou un droit met à
   jour ce dossier dans son propre dépôt.
2. Le même jour, une PR recopie le dossier entier dans l'autre dépôt.
   Avant de recopier, vérifier que l'autre dépôt n'a pas un changement
   que celui-ci n'a pas encore : on réunit les deux, on n'écrase rien.
3. Vérifier, avec les deux dépôts à jour sur `develop` et côte à côte.
   Rien ne doit s'afficher :

   ```bash
   diff -r Espace-Bureau/docs/schema-workspace espace-membre/docs/schema-workspace
   ```

Version 1 du 23/12/2026. Résultat de l'atelier des tables partagées
(COM-003), mené avec Wilfried. Le détail colonne par colonne est dans le
[dictionnaire de
données](https://docs.google.com/spreadsheets/d/1f7ubd47KQ49MOZROORFwoJyubTPKnYesTH5jqK1kD24/edit)
(COM-005), qui contient aussi le tableau « qui écrit quoi » (COM-007) et
les valeurs possibles des listes.

Mise à jour du 30/12/2026 : le schéma public, figé au lot 0, gagne la
table member_sessions (EM-008, vraie déconnexion). Voir § 3. Dans le
schéma bureau, roles gagne archived_at, archived_by et archive_reason
(EB-009, archivage d'un rôle).

Mise à jour du 31/12/2026 (EB-010, écran Commissions de l'EB) :
commissions gagne applications_open, whatsapp_url, drive_url,
google_group_email, archived_at, archived_by et archive_reason ;
commission_permissions gagne les capacités manage_session_plan et
manage_awards, et un index unique (une capacité active par commission).
Le droit de gérer les Awards passe par manage_awards, plus par le nom de
la commission.

Mise à jour du 30/12/2026 (EB-022, statuts des membres) : le schéma
bureau gagne la table member_suspensions. L'EM ne la lit pas : pour elle,
seule public.users.status compte.

Mise à jour du 31/12/2026 (EB-025 à EB-033, domaine Séances) : le
journal d'audit couvre 10 tables de plus dans public (voir § 2). Le
schéma bureau gagne les tables theme_votes et theme_vote_options et la
vue v_sessions. L'EM ne les lit pas. Aucune colonne de public ne change.

Mise à jour du 31/12/2026 (EB-025, raison d'annulation) : le schéma
bureau gagne la table session_cancellations et la vue
v_annulations_seances. L'EM lit la vue (séance, raison, date), jamais la
table ni l'auteur.

Mise à jour du 31/12/2026 (EB-024, vitrine des commissions) : le schéma
bureau gagne la table commission_showcases et les vues
v_vitrines_commissions et v_objectifs_commissions, lues par l'EM. La
présentation reste public.commissions.description.

Mise à jour du 31/12/2026 (EB-030, salles) : le schéma bureau gagne la
table location_archives. L'EM ne la lit pas : une salle archivée reste
affichée sur ses séances. eb_api supprime une salle de public.locations
seulement si aucune séance ni aucun événement ne l'utilise.

Mise à jour du 31/12/2026 (EB-112, demandes d'invitation) : l'EB répond
aux demandes (status, reviewed_by, reviewed_at de invitation_requests).
Le schéma bureau gagne la table invitation_request_refusals et la vue
v_refus_invitations, lue par l'EM (demande, raison, date, jamais
l'auteur), qui la filtre sur le membre connecté. Le journal couvre
session_invites, sans le code du lien, et invitation_requests.

Mise à jour du 31/12/2026 (EB-044, formulaire du site) : le schéma
bureau gagne la table website_guest_requests, écrite par l'API de l'EB
quand le serveur du site lui envoie une demande. L'EM ne la lit pas. Une
demande acceptée crée une session_invites avec origin = 'website_form'.

Mise à jour du 31/12/2026 (EB-042, nouveaux membres) : le schéma bureau
gagne la table new_member_progress et la vue v_suivi_nouveaux_membres,
que l'EM ne lit pas. v_parametres_em donne trois clés de plus du module
integration : mail_premiers_pas_objet, mail_premiers_pas_texte et
mail_premiers_pas_documents, pour le mail que l'EM envoie quand un
invité validé confirme son adhésion.

Mise à jour du 31/12/2026 (COM-013, notifications communes, 1re PR) :
notifications gagne target_app, source_app, link_eb, email_priority et
email_expires_at ; les domaines polls et awards s'ajoutent à la liste
(notifications et notification_preferences). Deux fonctions,
public.reserve_emails et public.release_emails, tiennent le quota de
mails du jour et du mois dans email_daily_counters (§ 6).

## 1. Principe

- Une seule base Supabase pour l'Espace Membre (EM) et l'Espace Bureau
  (EB), en trois schémas.
- **public** appartient à l'EM : il est créé et modifié par Alembic,
  dans le dépôt EM.
- **bureau** et **tresorerie** appartiennent à l'EB : ils sont créés par
  une migration SQL, dans le dépôt EB.
- Toutes les tables dont les deux apps ont besoin sont créées
  maintenant, en une seule migration par dépôt, écrite une seule fois.
  On lance d'abord celle de l'EM, puis celle de l'EB. Ensuite, on ne
  touche plus au schéma.
- Les tables ne sont jamais créées à la main dans Supabase, même en dev.
  À la mise en production, on rejoue les deux mêmes migrations sur la
  prod, après une répétition sur une copie jetable.
- L'EM écrit les actions du membre, l'EB celles du Bureau. Une action
  n'est jamais codée dans les deux apps.
- On part de l'existant : on ajoute, on ne casse rien de la v1, qui
  tourne sur la prod jusqu'à la mise en production.

## 2. Règles communes

- Identifiants en uuid (gen_random_uuid()), sauf exercice (année) et
  audit_log (compteur).
- Dates : timestamptz pour un instant, date pour un jour. Affichage en
  heure de Paris.
- created_at et updated_at sur chaque table ; updated_at mis à jour par
  un trigger.
- Listes de valeurs en text avec une contrainte CHECK dans public et
  bureau ; types énumérés déjà définis dans tresorerie (onglet Valeurs
  du dictionnaire).
- RLS activée sur chaque table. Les apps passent par leur API ; la RLS
  est la deuxième barrière.
- Historique plutôt que suppression : départs, changements de rôle,
  annulations et révocations sont datés.
- Aucune suppression sur les tables financières : on annule avec un
  motif.
- Journal d'audit unique (bureau.audit_log) alimenté par trigger sur les
  tables de bureau et tresorerie, et sur les tables sensibles de public
  (users, commission_members, session_attendances, guest_decisions,
  commissions, commission_permissions) et celles que le Bureau écrit
  pour les séances (sessions, locations, themes, theme_proposal_windows,
  polls, poll_questions, poll_options, questionnaires,
  questionnaire_questions, questionnaire_options), pour les Awards
  (award_categories, award_candidates, award_settings, award_winners,
  user_award_wins) et pour les invités (guest_limit_exceptions,
  session_invites, invitation_requests). Jamais
  sur session_registrations, poll_votes, questionnaire_responses,
  questionnaire_answers, award_votes ni award_nominations : le journal casserait l'anonymat. L'EM n'écrit
  donc aucun compteur de votes ou d'avis dans les tables journalisées.
- Noms : anglais dans public et bureau ; français dans tresorerie
  (modèle et dictionnaire déjà écrits).
- Chaque API se connecte avec son propre rôle, jamais avec postgres
  (réservé aux migrations) : em_api pour l'EM (EM-065, migration Alembic
  27ec4af28567), eb_api pour l'EB (décision 0012 du dépôt EB). Leurs
  droits suivent le tableau « qui écrit quoi », table par table. Une
  migration qui crée une table donne ses droits au rôle de chaque app
  qui l'utilise.

## 3. Schéma public (EM, Alembic)

Tables lues ou écrites par les deux apps. Les écrans d'administration de
l'EM disparaissent : toute la gestion se fait dans l'EB.

### Tables existantes modifiées

**users** : Fiche membre unique (invités et membres). Écrite par : EM
(profil par le membre), EB (rôle, statut, fiche).

- **role** (text) : Invité ou membre. Les droits viennent des rôles de
  l'EB. CHECK role IN ('guest','member') ; les admins v1 passent en
  member à la MEP
- **status** (text) : Actif ou suspendu (sert aussi pour les membres
  sortis). CHECK status IN ('active','suspended')
- **directory_visibility** (jsonb) : Ce que le membre affiche dans
  l'annuaire, champ par champ (au choix, masqué par défaut)
- **personal_email** (text) : Mail perso affichable (le mail de
  connexion reste email)
- **birth_date** (date) : Date de naissance (EM-031)
- **emergency_contact** (jsonb) : Contact d'urgence : nom et téléphone
  (EM-031). Jamais renvoyé aux membres, lu par le Bureau seulement
- **job_title** (text) : Métier
- **links** (jsonb) : Liens (LinkedIn en premier, plusieurs liens)
- **cv_url** (text) : CV ou présentation (fichier R2)
- **what_i_do** (text) : Annuaire de compétences : ce que je fais
  (EM-036)
- **skills** (text\[\]) : Ce que je peux apporter (étiquettes)
- **needs** (text) : Ce dont j'ai besoin
- **announcements_seen_at** (timestamptz) : Dernière visite des
  annonces, sert seulement au badge non lu ; jamais affichée au Bureau
- **password_hash** (varchar) : Gardée pour la v1, vidée à la MEP. Plus
  utilisée (connexion par code)

**otps** : Codes de connexion à 6 chiffres. Écrite par : EM.

- **code_hash** (text) : Code haché (EM-007). Remplace code (en clair)
- **attempts** (integer) : Nombre d'essais faux. CHECK \>= 0
- **locked_until** (timestamptz) : Blocage après 5 essais faux
- **code** (varchar) : Ancien code en clair (v1). Supprimée à la MEP

**commissions** : Commissions de l'asso, Bureau compris. Écrite par :
EB.

- **kind** (text) : Le Bureau existe comme une commission pour recevoir
  les dépenses générales. CHECK kind IN ('commission','bureau') ; une
  seule ligne bureau
- **leader_id** (uuid) : Ancien responsable unique. Plus lue ni écrite
  par l'EM (EB-116) : recopiée dans commission_members.role = leader
  (migration 4c6e8a0b2d14), gardée pour une migration de l'EB qui la lit,
  supprimée après la mise en production
- **applications_open** (boolean) : Candidatures ouvertes. Défaut true.
  Lue par l'EM : une candidature est refusée si false (EM-015)
- **whatsapp_url** (text) : Lien du groupe WhatsApp. Jamais montré aux
  non-membres ; pas encore renvoyé par l'API de l'EM (EM-015)
- **drive_url** (text) : Lien du dossier Drive de la commission
- **google_group_email** (text) : Adresse du groupe Google de la
  commission
- **archived_at** (timestamptz) : Archivage de la commission. CHECK :
  archived_by et archive_reason sont vides si archived_at est vide. Pas
  liée à status : l'admin v1 de l'EM archive encore sans raison
- **archived_by** (uuid) : Qui a archivé la commission. FK vers
  public.users, ON DELETE SET NULL
- **archive_reason** (text) : Raison de l'archivage. CHECK : jamais vide
  ni blanche

**commission_members** : Membres des commissions, avec historique.
Écrite par : EB.

- **role** (text) : Responsable, vice-responsable ou membre. CHECK role
  IN ('leader','vice','member') ; deux leaders et un seul vice actifs
  par commission (EB-116 : index unique partiel sur (commission_id,
  role, coalesce(lead_seat, 1)) where role in ('leader','vice') and
  left_at is null)
- **lead_seat** (smallint) : Place du responsable, 1 ou 2 (EB-116).
  Vide par défaut ; CHECK : vide, ou 1 ou 2 seulement pour role =
  leader. Une place vide d'un leader compte comme la place 1
- **left_at** (timestamptz) : Départ ou changement de rôle : la ligne
  est fermée et une nouvelle est ouverte. UNIQUE (commission_id,
  user_id) where left_at is null

**session_registrations** : Inscriptions aux séances. Écrite par : EM
(inscription), EB (inscrit sur place).

- **source** (text) : Inscrit dans l'app ou ajouté sur place par le
  Bureau. CHECK source IN ('app','on_site')
- **attended** (boolean) : Ancienne présence. Gardée pour la v1,
  recopiée dans session_attendances à la MEP

**session_invites** : Invitation d'un invité à une séance. Écrite par :
EB (création, annulation), EM (lien utilisé : status, used_at, used_by,
à l'inscription de l'invité).

- **origin** (text) : D'où vient l'invitation. CHECK origin IN
  ('member_request','integration','website_form')
- **expires_at** (timestamp) : Expiration du lien. Fixée à 7 jours par
  l'app

**resources** : Ressources des séances et comptes rendus. Écrite par :
EM (commissions qui ont la capacité).

- **kind** (text) : Ressource de séance ou compte rendu. CHECK kind IN
  ('session_resource','minutes')
- **status** (varchar) : Ancien circuit de validation, gardé pour la v1.
  Ne sert plus (validation retirée)

**feedbacks** : Boîte à retours, traitée par le Bureau. Écrite par : EM
(envoi), EB (traitement).

- **treatment_status** (text) : Suivi du traitement. CHECK IN
  ('received','in_progress','done')
- **response** (text) : Réponse du Bureau
- **responded_by** (uuid) : Qui a répondu. FK
- **responded_at** (timestamptz) : Date de la réponse

**questionnaires** : Questionnaires. Écrite par : EB.

- **is_anonymous** (boolean) : Réponses anonymes ou nominatives, au
  choix du créateur ; le membre le voit avant de répondre. Défaut true :
  les questionnaires existants passent à true

**award_categories** : Awards : catégories. Écrite par : EB.

- **edition_year** (integer) : Édition du prix : même année que
  award_settings.edition_year de cette édition. Index. Les prix
  existants passent à 2026. Nominations et vote : édition en cours
  seulement ; palmarès et trophées : toutes les éditions

### Nouvelles tables

**member_consents** : Historique des consentements. Écrite par : EM. Lue
par : EM, EB.

- **user_id** : Membre
- **consent_type** : Droit à l'image ou CGU et confidentialité
- **granted** : Accepté ou refusé
- **text_version** : Version du texte accepté

**commission_permissions** : Capacités données à une commission dans
l'EM (rôles de groupe). Écrite par : EB. Lue par : EM, EB.

- **commission_id** : Commission
- **capability** : CHECK IN ('publish_session_resources',
  'publish_minutes', 'manage_session_plan', 'manage_awards') :
  - publish_session_resources : déposer les ressources des séances ;
  - publish_minutes : déposer les comptes rendus ;
  - manage_session_plan : Activités, plan de séance et groupes de
    travail ; dans l'EB, donne aussi au responsable les séances,
    présences, thèmes, sondages et questionnaires (COM-016) ;
  - manage_awards : gestion des Awards (catégories, nominations, liste
    finale, cérémonie), pour les membres actuels (left_at vide) et le
    responsable d'une commission active (EB-010). Donnée à la commission
    « Vie asso » par la migration ; le nom de la commission ne compte
    plus.
- **granted_by** : Qui l'a donnée
- **revoked_at** : Retrait de la capacité. UNIQUE (commission_id,
  capability) where revoked_at is null : une seule capacité active par
  commission

**attendance_windows** : Fenêtre de présence par QR d'une séance. Écrite
par : EB. Lue par : EM (API seulement).

- **session_id** : Séance
- **secret** : Secret qui génère le QR renouvelé
- **rotation_seconds** : Durée de vie d'un QR
- **opened_by** : Qui a ouvert la fenêtre
- **opened_at** : Ouverture
- **closes_at** : Fermeture prévue
- **closed_at** : Fermeture réelle

**session_attendances** : Présences aux séances. Écrite par : EM (scan
qr), EB (manual, on_site). Lue par : EM, EB. L'EB supprime la ligne d'une
présence enregistrée à tort (qr, manual ou on_site), avec une raison ; la
ligne supprimée reste dans bureau.audit_log.

- **session_id** : Séance
- **user_id** : Présent (membre ou invité)
- **method** : Comment la présence a été enregistrée
- **window_id** : Fenêtre QR utilisée
- **recorded_by** : Qui l'a saisie (vide pour un scan)
- **recorded_at** : Heure d'enregistrement

**guest_decisions** : Passage invité vers membre ou refus. Écrite par :
EB. Lue par : EB.

- **guest_user_id** : Invité
- **decision** : Décision
- **reason** : Motif
- **decided_by** : Qui a décidé
- **decided_at** : Date

**guest_limit_exceptions** : Levée exceptionnelle de la limite de 3
invitations. Écrite par : EB. Lue par : EB, EM (via la vue
guest_invitation_counts).

- **guest_user_id** : Invité
- **extra_invitations** : Invitations en plus
- **reason** : Motif
- **granted_by** : Qui l'a levée

**resource_reads** : Lectures des ressources, anonymes (EM-049). Écrite
par : EM. Lue par : EB.

- **resource_id** : Ressource
- **reader_hash** : Empreinte du lecteur, jamais l'identifiant : compte
  les lecteurs uniques
- **first_read_at** : Jour de la première lecture
- **opens** : Nombre d'ouvertures

**events** : Événements internes et externes. Écrite par : EB. Lue par :
EM (membres seulement), EB.

- **title** : Titre
- **description** : Description
- **kind** : Interne (inscription dans l'app) ou externe (affiché
  seulement)
- **status** : État
- **starts_at** : Début
- **ends_at** : Fin
- **location_id** : Lieu connu
- **location_text** : Lieu libre
- **ticket_url** : Billetterie (Eventbrite) pour un externe
- **photos_url** : Dossier Drive des photos
- **max_participants** : Places (facultatif)
- **organizer_commission_id** : Commission organisatrice

**event_registrations** : Inscriptions aux événements internes. Écrite
par : EM. Lue par : EM, EB.

- **event_id** : Événement
- **user_id** : Membre
- **registered_at** : Inscription
- **cancelled_at** : Annulation

**announcements** : Annonces publiées par le Bureau. Écrite par : EB.
Lue par : EM, EB.

- **title** : Titre
- **body** : Texte
- **importance** : Seule une annonce important part aussi par mail
- **author_id** : Auteur
- **published_at** : Publication (vide = brouillon)

**announcement_targets** : Cibles d'une annonce (plusieurs possibles).
Écrite par : EB. Lue par : EM, EB.

- **announcement_id** : Annonce
- **target_type** : Type de cible
- **target_id** : Commission ou taskforce visée

**announcement_reads** : Lectures des annonces, anonymes (EM-048,
EB-060). Écrite par : EM. Lue par : EB.

- **announcement_id** : Annonce
- **reader_hash** : Empreinte du lecteur : donne le taux de lecture sans
  savoir qui a lu
- **first_read_at** : Jour de la première lecture

**notifications** : Notifications dans l'app et par mail. Écrite par :
EM, EB (service commun COM-013). Lue par : EM, EB.

- **recipient_id** : Destinataire
- **domain** : Domaine, pour les préférences
- **type** : Type précis (ex. session_reminder)
- **title** : Titre
- **body** : Texte
- **link** : Lien dans l'app
- **link_eb** : Lien dans l'EB, quand la notification s'y affiche
- **target_app** : App où elle s'affiche : em (défaut), eb ou both
- **source_app** : App qui l'a écrite : em ou eb (défaut)
- **read_at** : Lecture
- **email_status** : Envoi par mail (garde-fou de quota COM-014)
- **email_priority** : Priorité du mail sous le quota du jour, de 2 (la
  plus haute) à 4 ; vide si pas de mail. La priorité 1 est réservée aux
  codes de connexion, qui ne passent pas par notifications
- **email_expires_at** : Au-delà, un mail qui n'a pas pu partir n'est
  plus envoyé

**notification_preferences** : Préférences par domaine. Écrite par : EM.
Lue par : EM, EB.

- **user_id** : Membre
- **domain** : Domaine
- **in_app** : Recevoir dans l'app
- **push** : Recevoir sur le téléphone (notification de l'app installée)
- **email** : Recevoir par mail

**push_subscriptions** : Abonnements aux notifications du téléphone
(apps installées). Écrite par : EM, EB. Lue par : EM, EB.

- **user_id** : Personne
- **app** : App installée
- **endpoint** : Adresse d'envoi du navigateur
- **keys** : Clés de chiffrement (p256dh, auth)
- **last_used_at** : Dernier envoi réussi

**email_daily_counters** : Compteur de mails du jour (quota Resend
gratuit). Écrite par : EM, EB (service commun COM-014), par les
fonctions reserve_emails et release_emails (§ 6). Lue par : EM, EB.

- **day** : Jour UTC (celui du quota Resend)
- **sent** : Mails envoyés
- **received** : Mails reçus (factures)

**calendar_feeds** : Lien d'abonnement agenda personnel. Écrite par :
EM. Lue par : EM.

- **user_id** : Membre
- **token_hash** : Jeton du lien, haché
- **include_sessions** : Séances
- **include_events** : Événements
- **include_commission** : Commission
- **include_taskforce** : Taskforce
- **revoked_at** : Lien régénéré : l'ancien ne marche plus

**member_sessions** : Sessions de connexion de l'EM, une par appareil
(EM-008, décision du 30/12/2026, sur le modèle de bureau.login_sessions).
Écrite par : EM. Lue par : EM. Seul ajout au schéma public depuis le lot 0.
Aucun jeton stocké : le JWT, signé, porte l'id de la session (claim sid).
Le JWT est refusé dès que la session est terminée. Droits d'em_api :
SELECT, INSERT, UPDATE, et DELETE pour la purge quotidienne des sessions
terminées depuis plus de 30 jours.

- **user_id** : Membre ou invité connecté (suppression en cascade avec la
  fiche)
- **expires_at** : Fin de la session, à l'expiration du JWT (7 jours)
- **last_seen_at** : Dernière activité, écrite au plus toutes les 5 minutes ;
  la session cesse après 24 h sans activité
- **revoked_at** : Déconnexion de cet appareil, ou suspension du membre
  (toutes ses sessions)

**projects** : Projets de l'asso. Écrite par : EB. Lue par : EM, EB.

- **name** : Nom
- **description** : Description
- **status** : Cycle complet du projet (EB-103)
- **lead_user_id** : Chef de projet
- **commission_id** : Commission porteuse
- **drive_url** : Dossier Drive (documentation et passation)
- **closing_report** : Bilan

**project_milestones** : Jalons datés d'un projet. Écrite par : EB. Lue
par : EM, EB.

- **project_id** : Projet
- **title** : Jalon
- **due_on** : Date prévue
- **done_at** : Atteint le

**taskforces** : Taskforces d'un projet. Écrite par : EB (création), EM
(vie de la taskforce). Lue par : EM, EB.

- **project_id** : Projet
- **name** : Nom
- **description** : Description
- **status** : En recrutement, active, terminée
- **lead_user_id** : Responsable de la taskforce

**taskforce_members** : Membres d'une taskforce, avec historique. Écrite
par : EM. Lue par : EM, EB.

- **taskforce_id** : Taskforce
- **user_id** : Membre
- **joined_at** : Arrivée
- **left_at** : Départ

**taskforce_tasks** : Tâches d'une taskforce (outil To-Do). Écrite par :
EM. Lue par : EM, EB.

- **taskforce_id** : Taskforce
- **title** : Titre
- **description** : Description
- **owner_id** : Responsable : valide la tâche
- **assignee_ids** : Personnes assignées
- **priority** : Priorité
- **postponed_count** : Nombre de reports de l'échéance
- **status** : Statut (tableau en colonnes)
- **starts_on** : Début (Gantt)
- **due_on** : Échéance (Gantt, relances)
- **estimate_hours** : Charge estimée (vue de charge)
- **validated_by** : Qui a validé
- **validated_at** : Validation

**governance_documents** : CR de Bureau et PV d'AG (liens Drive). Écrite
par : EB. Lue par : EM, EB.

- **title** : Titre
- **doc_type** : CR de Bureau ou PV d'AG
- **doc_date** : Date de la réunion
- **drive_url** : Lien Drive
- **published_by** : Qui l'a publié

### Tables existantes gardées telles quelles

activity_templates, locations, session_objectives, work_groups,
work_group_members, invitation_requests, commission_applications, polls,
poll_questions, poll_options, poll_votes, questionnaire_questions,
questionnaire_options, questionnaire_responses,
questionnaire_answers, themes, theme_proposal_windows, books,
book_requests, book_loans, book_wishlist_items, book_notifications,
award_nominations, award_candidates, award_votes,
award_settings, award_winners, user_award_wins, alembic_version,
sessions.

Depuis le 28/12/2026, activity_templates, session_objectives, work_groups
et work_group_members sont écrites par l'EM (lues par l'EM et l'EB).

## 4. Schéma bureau (EB, SQL)

Tables réservées au Bureau. L'EM n'y accède pas, sauf six vues :
v_public_bureau pour la page Bureau, v_parametres_em pour les messages
réglés par le Bureau, v_annulations_seances pour la raison d'annulation
d'une séance, v_vitrines_commissions et v_objectifs_commissions pour la
page d'une commission, v_refus_invitations pour la raison d'un refus.

### Nouvelles tables

**google_accounts** : Lien compte @manssuetude.com et fiche membre
(connexion Google). Écrite par : EB. Lue par : EB.

- **user_id** : Fiche membre
- **workspace_email** : Compte Google
- **google_sub** : Identifiant Google stable
- **is_admin** : Admin : voit et modifie tout
- **is_active** : Accès ouvert
- **last_login_at** : Dernière connexion

**rights_catalog** : Parties de module et droits spéciaux nommés (EB-007).
Liste fixée par migration. Écrite par : EB (migration). Lue par : EB.

- **module**, **part** : Module et partie (ex. tresorerie, operations)
- **label** : Libellé affiché
- **kind** : part (aucun, lecture, modification) ou special (droit
  nommé, accordé par le niveau write : noter_seances, valider_budget…)
- **commission_scope** : Limitable à une commission (ma_commission,
  annonces.commission, actions, demandes_budget)

**login_codes** : Codes de connexion par mail (EB-006, décision 0015).
Écrite par : EB. Lue par : EB. Ni l'adresse ni le code en clair, seulement
leurs empreintes. Usage unique, 10 minutes, 5 codes faux puis blocage de
15 minutes. Pas de trigger d'audit, aucune suppression. public.otps reste à
l'EM.

- **email_hash**, **code_hash** : Empreintes (HMAC) de l'adresse et du code
- **expires_at**, **used_at** : Fin de validité, utilisation ou annulation
- **attempts**, **locked_until** : Codes faux, blocage de l'adresse

**login_sessions** : Sessions de l'EB (EB-006). Écrite par : EB. Lue par :
EB. 7 jours au plus, fin après 24 h sans activité. Pas de trigger d'audit,
aucune suppression : une déconnexion révoque la session.

- **token_hash** : Empreinte du jeton du cookie eb_session
- **user_id** : Personne connectée
- **expires_at**, **last_seen_at**, **revoked_at** : Fin, dernière activité,
  déconnexion

**scheduled_runs** : Passages des tâches planifiées (COM-015, décision
0016). Écrite par : EB. Lue par : EB. Cron quotidien ou lancement manuel en
dev (EB-019). Auditée, aucune suppression.

- **trigger**, **run_day** : cron ou manuel, jour en Europe/Paris
- **requested_by** : Admin d'un lancement manuel
- **tasks_succeeded**, **tasks_failed**, **tasks_skipped** : Compteurs

**scheduled_task_runs** : Une tâche dans un passage. Écrite par : EB. Lue
par : EB. Une seule ligne cron par tâche et par jour (verrou). Auditée,
aucune suppression.

- **task_name**, **status** : Tâche du registre, statut
- **result** : Compteurs renvoyés (jamais de donnée personnelle)
- **error_type** : Classe d'erreur (jamais son message)

**roles** : Rôles définis par l'admin. Écrite par : EB. Lue par : EB.

- **code** : Code stable (ex. tresorier)
- **is_admin** : Rôle admin : voit et modifie tout
- **scope** : global, ou commission (le responsable ne gère que la
  sienne)
- **name** : Nom (ex. Trésorier)
- **description** : Description
- **public_title** : Fonction affichée sur la page Bureau de l'EM
- **google_group_email** : Groupe Google suivi par le rôle (ex.
  tresorerie@)
- **archived_at** : Archivage : le rôle ne s'attribue plus (vide =
  utilisable) ; jamais pour le rôle admin
- **archived_by** : Qui a archivé le rôle
- **archive_reason** : Raison de l'archivage

**role_rights** : Droits d'un rôle par partie de module. Écrite par :
EB. Lue par : EB.

- **role_id** : Rôle
- **module** : Module
- **part** : Partie du module (ex. depenses)
- **level** : Aucun, lecture, modification

**role_assignments** : Qui a quel rôle, avec historique (personne par
personne). Écrite par : EB. Lue par : EB.

- **role_id** : Rôle
- **user_id** : Personne
- **starts_on** : Début
- **ends_on** : Fin (vide = en cours)
- **assigned_by** : Qui l'a attribué
- **commission_id** : Commission, pour un rôle de portée commission
  (source de vérité : leader actif de public.commission_members)
- **reason** : Raison de l'attribution
- **ended_at**, **ended_by**, **end_reason** : Retrait, avec qui et
  pourquoi (jamais de suppression)

**one_off_rights** : Droits ponctuels, date de fin facultative. Écrite
par : EB. Lue par : EB.

- **user_id** : Personne
- **module** : Module
- **part** : Partie
- **level** : Niveau
- **reason** : Motif
- **granted_by** : Qui l'a donné
- **starts_at** : Début
- **expires_at** : Expire tout seul (vide = jusqu'à révocation)
- **commission_id** : Commission, sur une partie limitable
- **revoked_at**, **revoked_by**, **revoke_reason** : Révocation, avec
  qui et pourquoi

**member_suspensions** : Suspensions des membres, une ligne par
suspension, jamais supprimée. Écrite par : EB. Lue par : EB. Le statut
lui-même est public.users.status, seule colonne que l'EM lit.

- **user_id** : Personne suspendue (une seule suspension en cours)
- **starts_on** : Date de la suspension
- **reason** : Raison
- **suspended_by** : Qui a suspendu
- **ended_at**, **ended_by**, **end_reason** : Réactivation, avec qui et
  pourquoi

**commission_showcases** : Vitrine d'une commission. Écrite par : EB
(responsable de la commission ou admin). Lue par : EB (EM par la vue
v_vitrines_commissions).

- **commission_id** : Commission (clé primaire)
- **activities** : Ce que fait la commission
- **media** : Liens Drive, dans l'ordre d'affichage (titre et adresse)

**invitation_request_refusals** : Raison, auteur et date du refus d'une
demande d'invitation. Écrite par : EB. Lue par : EB (EM par la vue
v_refus_invitations, sans l'auteur). La réponse elle-même est
public.invitation_requests.status.

- **request_id** : Demande refusée (clé primaire)
- **reason** : Raison, montrée au membre qui a demandé
- **refused_by** : Qui a refusé, jamais montré à l'EM

**new_member_progress** : Suivi des nouveaux membres.
Écrite par : EB (tâche quotidienne). Lue par : EB.

- **user_id** : Membre suivi (clé primaire)
- **steps** : Étapes déjà vues, même perdues depuis
- **progressed_on** : Jour de la dernière étape de plus, sinon jour
  d'entrée
- **alerted_on** : Dernière alerte à l'Intégration

**website_guest_requests** : Demandes du formulaire du site public.
Écrite par : EB. Lue par : EB. Données effacées 3 ans après le dernier
contact, jamais recopiées dans le journal.

- **submission_id** : Identifiant de la demande dans la base du site
- **participation_reason** : Motif choisi sur le site
- **consent_version** : Version du texte de consentement accepté
- **submitted_at** : Envoi du formulaire, donc date du consentement
- **invite_id** : Invitation créée si la demande est acceptée
- **erased_at** : Date d'effacement des données de la personne

**session_cancellations** : Raison, auteur et date de l'annulation d'une
séance. Écrite par : EB. Lue par : EB (EM par la vue
v_annulations_seances, sans l'auteur). Le statut lui-même est
public.sessions.status.

- **session_id** : Séance annulée (clé primaire)
- **reason** : Raison, montrée aux membres
- **cancelled_by** : Qui a annulé, jamais montré à l'EM
- **cancelled_at** : Date de l'annulation
- **created_at** : Date de création de la ligne
- **updated_at** : Dernière modification

**location_archives** : Salles archivées, plus proposées pour une nouvelle
séance. Écrite par : EB. Lue par : EB. La raison est dans
bureau.audit_log.

- **location_id** : Salle (clé primaire)
- **archived_at** : Date de l'archivage, vide si la salle est remise en
  service
- **changed_by** : Qui a archivé ou remis en service en dernier
- **created_at** : Date de création de la ligne
- **updated_at** : Dernière modification

**theme_votes** : Sondages qui sont un vote de thèmes, écrits avec le
sondage. Écrite par : EB. Lue par : EB. Le titre du sondage ne sert
jamais à reconnaître un vote de thèmes (EB-031).

- **poll_id** : Sondage (clé primaire)
- **theme_proposal_window_id** : Période de propositions conclue par ce
  vote
- **created_at** : Date de création de la ligne
- **updated_at** : Dernière modification

**theme_vote_options** : Thème derrière chaque choix d'un vote de
thèmes. Écrite par : EB. Lue par : EB.

- **poll_option_id** : Choix du sondage (clé primaire)
- **poll_id** : Vote de thèmes
- **theme_id** : Thème, une seule fois par vote
- **created_at** : Date de création de la ligne
- **updated_at** : Dernière modification

**audit_log** : Journal d'audit unique : qui, quoi, quand, sur qui,
motif. Écrite par : Trigger en base (les deux apps). Lue par : EB
(admin).

- **at** : Horodatage
- **actor_user_id** : Auteur (vide = système)
- **app** : App d'origine
- **action** : Action
- **schema_name** : Schéma
- **table_name** : Table
- **row_id** : Ligne touchée
- **target_user_id** : Membre concerné
- **before** : Avant
- **after** : Après
- **reason** : Motif

**settings** : Paramètres par module. Écrite par : EB. Lue par : EB (EM
par la vue v_parametres_em).

- **module** : Module
- **key** : Clé
- **value** : Valeur
- **updated_by** : Dernier auteur

**google_sync_log** : Journal des synchronisations Google (groupes,
agenda, Drive). Écrite par : EB. Lue par : EB.

- **kind** : Service
- **target** : Groupe, agenda ou dossier
- **operation** : Ex. add_member, remove_member, create_event
- **subject_user_id** : Personne concernée
- **status** : Résultat
- **error** : Erreur

**engagement_alerts** : Alertes d'engagement. Écrite par : EB (tâche
quotidienne). Lue par : EB.

- **user_id** : Membre
- **alert_type** : Type d'alerte
- **details** : Détail (séances manquées)
- **status** : État

**engagement_followups** : Relances après une alerte. Écrite par : EB.
Lue par : EB.

- **alert_id** : Alerte
- **author_id** : Qui a relancé
- **action** : Action
- **note** : Note

**member_assessments** : Appréciations du Bureau par axe (historique).
Écrite par : EB. Lue par : EB.

- **user_id** : Membre
- **axis** : Axe
- **level** : Appréciation
- **comment** : Commentaire
- **author_id** : Auteur

**tasks** : Actions internes du Bureau (outil To-Do, EB-101). Écrite par
: EB. Lue par : EB.

- **commission_id** : Commission concernée
- **title** : Titre
- **description** : Description
- **owner_id** : Responsable : valide la tâche
- **assignee_ids** : Personnes assignées
- **priority** : Priorité
- **postponed_count** : Nombre de reports de l'échéance
- **status** : Statut (tableau en colonnes)
- **starts_on** : Début (Gantt)
- **due_on** : Échéance (Gantt, relances)
- **estimate_hours** : Charge estimée (vue de charge)
- **validated_by** : Qui a validé
- **validated_at** : Validation

**commission_objectives** : Objectifs de l'année par commission
(EB-105). Écrite par : EB. Lue par : EB.

- **commission_id** : Commission
- **year** : Année
- **title** : Objectif
- **status** : État
- **review** : Bilan

## 5. Schéma tresorerie (EB, SQL)

On reprend le modèle de données et le dictionnaire du dépôt EB
(docs/modele-donnees.md, docs/dictionnaire-donnees.md), avec les
décisions du 13/12, du 17/12 et de l'atelier du 23/12. Les tables
habilitation, droit_module, parametre, notification et journal_audit du
modèle sont remplacées par celles du schéma bureau. Les tables
simulation, simulation_ligne et prediction restent hors périmètre. La
table evenement est remplacée par public.events.

### Changements par rapport au modèle du dépôt EB

- **mouvement** : commission_id devient obligatoire pour une dépense ;
  ce qui ne relève d'aucune commission est rattaché au Bureau. Ajout de
  seance_id (loyer de salle), date_limite, regle_le,
  preuve_paiement_path, facture_recue_id. evenement_id devient event_id
  vers public.events.
- **echeance** : annulation d'une dette avec motif obligatoire et auteur
  (annulee_par).
- **paiement** : abonnement_id ; event_id vers public.events ; type de
  recette billetterie ajouté (saisie à la main, hors Stripe).
- **relance** : canal (mail ou WhatsApp).
- **budget_ligne, demande_budget, financement** : gardés (budgets,
  financements, demandes des commissions) ; event_id vers public.events
  ; budget_ligne perd simulation_source_id.
- **nature** : chargée au départ avec location, grignotage et boissons
  des séances, factures (type libre), abonnements, activités externes,
  impression, équipement, autres.

### Tables du schéma

**exercice** : Exercices comptables (année).

**grille_tarifaire** : Montants de cotisation par statut et période.

**statut_cotisant** : Statut de cotisant d'un membre dans le temps.

**echeance** : Montant dû par membre et par mois.

**paiement** : Encaissements (Stripe, virement).

**compte_tresorerie** : Porte-monnaie (Stripe, banque, fonds).

**mouvement** : Tout l'argent qui bouge (recettes, dépenses,
transferts).

**nature** : Natures de dépense et de recette.

**avance_membre** : Avances faites par des membres.

**depense_recurrente** : Dépenses récurrentes (loyer, abonnements).

**dossier_recouvrement** : Dossiers de recouvrement.

**action_recouvrement** : Actions sur un dossier.

**relance** : Relances de cotisation (mail, WhatsApp).

**rapport_mensuel** : Rapport mensuel au Bureau.

**tiers** : Tiers (donateurs, financeurs, fournisseurs).

**financement** : Financements accordés.

**budget_ligne** : Budget prévisionnel par nature, commission,
événement.

**demande_budget** : Demandes de budget des commissions.

**abonnement** : Abonnements Stripe (prélèvement mensuel) (nouvelle,
atelier du 23/12).

- **user_id** : Membre
- **stripe_subscription_id** : Abonnement Stripe
- **stripe_customer_id** : Client Stripe
- **statut** : État
- **debut** : Début
- **fin** : Fin

**frais_bancaire** : Frais bancaires, suivis à part des dépenses
(nouvelle, atelier du 23/12).

- **compte_id** : Compte
- **exercice** : Exercice
- **date_operation** : Date
- **mois_rattachement** : Mois
- **montant** : Montant
- **libelle** : Libellé (ex. frais de tenue de compte)
- **est_annule** : Annulé
- **motif_annulation** : Motif

**facture_recue** : Factures reçues par mail sur tresorerie@ (nouvelle,
atelier du 23/12).

- **resend_message_id** : Identifiant du mail reçu
- **recu_le** : Réception
- **expediteur** : Adresse de l'expéditeur
- **objet** : Objet du mail
- **corps_texte** : Corps du mail (la facture y est souvent)
- **pieces_jointes** : Pièces jointes rangées dans le Drive
- **montant_detecte** : Montant lu dans le mail, à vérifier
- **statut** : Traitement
- **traitee_par** : Qui l'a traitée

## 6. Vues

- **public.active_members** : Membres actifs : role = member et status =
  active (COM-004). Seule définition pour tous les compteurs
- **public.member_current_consents** : Dernier choix de chaque membre
  par type de consentement
- **public.directory_members** : Annuaire : membres actifs, champs
  toujours visibles et champs rendus visibles par chaque membre
- **public.guest_invitation_counts** : Invitations reçues par invité,
  limite (3 + exceptions) et reste
- **bureau.v_public_bureau** : Page Bureau de l'EM : nom, photo et
  fonction seulement, jamais les droits
- **bureau.v_parametres_em** : Paramètres lus par l'EM (module, clé,
  valeur) : seulement les clés listées dans la vue (EB-015)
- **bureau.v_annulations_seances** : Raison et date d'annulation des
  séances annulées, lues par l'EM, sans l'auteur (EB-025)
- **bureau.v_vitrines_commissions** : Ce que font les commissions actives
  et leurs médias, lus par l'EM (EB-024)
- **bureau.v_objectifs_commissions** : Objectifs des commissions actives
  (année, objectif, état), lus par l'EM, sans le bilan (EB-024)
- **bureau.v_refus_invitations** : Raison et date du refus des demandes
  d'invitation, lues par l'EM pour le membre connecté, sans l'auteur
- **bureau.v_suivi_nouveaux_membres** : Étapes d'arrivée des membres
  actifs, calculées, sans le contenu du profil. EB seulement (EB-042)
  (EB-112)
- **bureau.v_effective_rights** : Droits effectifs d'une personne par
  partie et commission (vide = toutes) : rôles en cours, droits
  ponctuels actifs, capacités manage_awards (partie Awards) et
  manage_session_plan (séances, thèmes, sondages, après la séance, pour
  le responsable), le plus élevé l'emporte
- **bureau.v_active_role_assignments** : Attributions de rôle en cours
- **bureau.v_bureau_access** : Accès à l'EB par adresse
  @manssuetude.com (fiche active, compte ouvert, au moins un rôle ou
  droit ponctuel), admin, raison du refus
- **bureau.v_sessions** : État d'une séance à l'heure de Paris, inscrits
  (membres, invités) et avis comptés sur session_registrations (EB-025)
- **bureau.v_commission_leader_mismatch** : Attributions de responsable
  de commission qui ne correspondent plus au leader actif
- **bureau.v_engagement_indicators** : Indicateurs calculés par axe
  (présence, cotisation, commissions, vie asso) selon settings
- **tresorerie.v_situation_membre** : Dû, payé, solde, état (à jour, en
  retard, en avance). Lue par l'EM pour le membre connecté
- **tresorerie.v_mois_dus** : Mois restant dus, du plus ancien au plus
  récent, avec montant
- **tresorerie.v_historique_cotisations** : Paiements du membre avec
  mois couverts (calculés) et reçu
- **tresorerie.v_solde_compte** : Solde par porte-monnaie
- **tresorerie.v_solde_apres_reglements** : Solde moins les dépenses à
  régler
- **tresorerie.v_avances_en_cours** : Avances de membres à rembourser
- **tresorerie.v_blocage_seances** : Loyer de salle impayé d'un mois
  précédent : bloque la création d'une séance
- **tresorerie.v_depenses_par_commission** : Total des dépenses par
  commission et par mois (Bureau compris)
- **tresorerie.v_comparaison_n_1** : Recettes et dépenses d'un mois
  comparées au même mois de l'année précédente

### Fonctions

- **public.reserve_emails(nombre, priorité)** : réserve des places dans
  le quota (une ligne par jour UTC d'email_daily_counters, verrou de la
  ligne du jour) et répond combien de mails peuvent partir : le plus
  petit du nombre demandé, du reste du jour et du reste du mois UTC
  (somme sent + received depuis le 1er du mois), reçus compris.
  Plafonds validés par Wilfried le 31/12/2026, par jour et par mois :
  priorité 1 (codes de connexion) 100 et 3 000, 2 : 80 et 2 800,
  3 : 65 et 2 600, 4 : 50 et 2 400. Exécutable par em_api et eb_api
  (COM-013)
- **public.release_emails(nombre, jour)** : rend des places (mail réservé
  mais pas parti) ; jour = aujourd'hui (UTC) par défaut, jamais
  au-dessous de 0. Exécutable par em_api et eb_api (COM-013)

## 7. Ce que les migrations ne font pas, et que fait la mise en production

Les migrations créent les tables. La reprise des données de la v1 se
fait par des scripts lancés à la mise en production, répétés avant sur
la copie jetable :

- users : admins et super-admins passent en member, et reçoivent le rôle
  correspondant dans bureau.role_assignments ; password_hash est vidé.
- commissions : création de la ligne Bureau (kind = bureau) ; leader_id
  est recopié dans commission_members.role = leader.
- session_registrations : attended = true est recopié dans
  session_attendances avec method = manual.
- otps : les codes en clair sont supprimés ; la colonne code est
  retirée.
- resources : le circuit de validation ne sert plus ; kind =
  session_resource par défaut.
- settings : chargement des paramètres par défaut (règles d'engagement,
  limite de 3 invitations, rappels).
- tresorerie.nature : chargement de la liste des natures ;
  tresorerie.exercice : création de l'exercice en cours.

## 8. Points de vigilance pour les développeurs

- La migration EB dépend de celle de l'EM (clés étrangères vers public).
  Ordre obligatoire : EM puis EB.
- Alembic doit ignorer les schémas bureau et tresorerie (include_name
  dans env.py), sinon un autogenerate proposera de les supprimer
  (COM-002).
- L'EM lit trois vues de tresorerie (v_situation_membre, v_mois_dus,
  v_historique_cotisations), en lecture seule, filtrées sur le membre
  connecté, et six vues de bureau. Cinq sont les mêmes pour tous :
  v_public_bureau, v_parametres_em, v_annulations_seances,
  v_vitrines_commissions et v_objectifs_commissions. La sixième,
  v_refus_invitations, se filtre aussi sur le membre connecté.
- attendance_windows.secret n'est jamais lisible hors API (RLS refuse
  tout accès direct).
- email_daily_counters est écrite par les deux apps : c'est le seul
  compteur technique partagé, voulu pour respecter le quota Resend
  gratuit.
- resource_reads et announcement_reads ne stockent qu'une empreinte
  (sha256 d'un sel secret, du membre et de la ressource ou de l'annonce)
  : on compte les lecteurs uniques sans pouvoir savoir qui a lu. Le sel
  est une variable secrète de l'API EM.
- users.emergency_contact n'est jamais renvoyé aux membres : seul le
  Bureau le lit, dans l'EB.
- Aucune donnée réelle de membre dans les tests et le jeu de données de
  dev (COM-006).
