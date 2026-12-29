import { useState, type ReactNode } from "react";
import {
  Badge,
  Banner,
  Button,
  Checkbox,
  DataView,
  EmptyState,
  ErrorState,
  LoadingState,
  Modal,
  Select,
  TabPanel,
  Tabs,
  TextArea,
  TextField,
  type DataColumn,
} from "../../components/common";

/*
 * Demonstration of the common components (EM-010), at /dev/composants. Shown in local dev and,
 * with VITE_SHOW_DEV_PAGES=true, on the online dev (Preview), never in production (App.tsx).
 * Fictional data only. Check it at 375 px (phone) and 1280 px (computer).
 */

interface Person {
  id: string;
  name: string;
  email: string;
  status: "active" | "suspended" | "guest";
  commission: string;
  sessions: number;
  joined: Date | null;
}

const people: Person[] = [
  {
    id: "1",
    name: "Toto Exemple",
    email: "toto@example.com",
    status: "active",
    commission: "Ressources",
    sessions: 14,
    joined: new Date("2023-10-02"),
  },
  {
    id: "2",
    name: "Élodie Fictive",
    email: "elodie@example.com",
    status: "suspended",
    commission: "Intégration",
    sessions: 3,
    joined: new Date("2024-01-18"),
  },
  {
    id: "3",
    name: "Alain Test",
    email: "alain@example.com",
    status: "guest",
    commission: "—",
    sessions: 1,
    joined: null,
  },
  {
    id: "4",
    name: "Camille Démo",
    email: "camille@example.com",
    status: "active",
    commission: "Vie asso",
    sessions: 22,
    joined: new Date("2022-09-12"),
  },
  {
    id: "5",
    name: "Bruno Essai",
    email: "bruno@example.com",
    status: "active",
    commission: "Ressources",
    sessions: 8,
    joined: new Date("2024-05-30"),
  },
];

const statusBadge: Record<Person["status"], ReactNode> = {
  active: <Badge tone="success">Actif</Badge>,
  suspended: <Badge tone="danger">Suspendu</Badge>,
  guest: <Badge tone="info">Invité</Badge>,
};

const columns: DataColumn<Person>[] = [
  { key: "name", header: "Nom", render: (p) => p.name, sortValue: (p) => p.name, cardTitle: true },
  { key: "email", header: "Mail", render: (p) => p.email },
  {
    key: "status",
    header: "Statut",
    render: (p) => statusBadge[p.status],
    sortValue: (p) => p.status,
    filter: {
      options: [
        { value: "active", label: "Actif" },
        { value: "suspended", label: "Suspendu" },
        { value: "guest", label: "Invité" },
      ],
      value: (p) => p.status,
    },
  },
  {
    key: "commission",
    header: "Commission",
    render: (p) => p.commission,
    filter: {
      options: ["Ressources", "Intégration", "Vie asso"].map((c) => ({ value: c, label: c })),
      value: (p) => p.commission,
      allLabel: "Toutes",
    },
  },
  {
    key: "sessions",
    header: "Séances",
    render: (p) => p.sessions,
    sortValue: (p) => p.sessions,
    className: "text-right",
  },
  {
    key: "joined",
    header: "Arrivée",
    render: (p) => p.joined?.toLocaleDateString("fr-FR") ?? "—",
    sortValue: (p) => p.joined,
  },
];

const longTabs = [
  { value: "profil", label: "Profil" },
  { value: "commissions", label: "Commissions", badge: <Badge tone="primary">3</Badge> },
  { value: "seances", label: "Séances et présences" },
  { value: "avis", label: "Avis" },
  { value: "bibliotheque", label: "Bibliothèque" },
  { value: "awards", label: "Awards" },
  { value: "archives", label: "Archives", disabled: true },
];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-ui border border-ui-border bg-ui-surface p-4 sm:p-6">
      <h2 className="mb-4 text-lg font-semibold text-ui-text">{title}</h2>
      {children}
    </section>
  );
}

const icon = (name: string) => <i className={`fa-solid fa-${name}`} aria-hidden="true" />;

export default function ComposantsDemo() {
  const [modal, setModal] = useState<"none" | "simple" | "locked">("none");
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState(true);
  const [tab, setTab] = useState("profil");
  const [dataState, setDataState] = useState<"data" | "loading" | "error" | "empty">("data");
  const [email, setEmail] = useState("toto@exemple");

  const save = () => {
    setSaving(true);
    window.setTimeout(() => {
      setSaving(false);
      setModal("none");
    }, 1500);
  };

  return (
    <div className="min-h-screen bg-ui-surface-muted font-ui">
      <div className="mx-auto max-w-6xl space-y-6 px-[max(1rem,env(safe-area-inset-left))] pb-[max(2rem,env(safe-area-inset-bottom))] pt-[max(1.5rem,env(safe-area-inset-top))] sm:px-6">
        <header>
          <h1 className="text-2xl font-bold text-ui-text">Composants communs</h1>
          <p className="mt-1 text-sm text-ui-text-muted">
            EM-010 · page réservée au développement · données fictives. À vérifier à 375 px (téléphone) et 1280 px
            (ordinateur).
          </p>
        </header>

        <Section title="Boutons">
          <div className="flex flex-wrap gap-3">
            <Button>Principal</Button>
            <Button variant="secondary">Secondaire</Button>
            <Button variant="danger">Danger</Button>
            <Button variant="ghost">Discret</Button>
            <Button leftIcon={icon("plus")}>Avec icône</Button>
            <Button size="sm">Petit</Button>
            <Button loading>Chargement</Button>
            <Button disabled>Désactivé</Button>
            <Button variant="secondary" aria-label="Paramètres">
              {icon("gear")}
            </Button>
          </div>
          <Button fullWidth className="mt-3 sm:hidden">
            Pleine largeur (téléphone)
          </Button>
        </Section>

        <Section title="Badges">
          <div className="flex flex-wrap gap-2">
            <Badge>Neutre</Badge>
            <Badge tone="primary">Principal</Badge>
            <Badge tone="success" icon={icon("check")}>
              Actif
            </Badge>
            <Badge tone="warning">En attente</Badge>
            <Badge tone="danger">Suspendu</Badge>
            <Badge tone="info">Invité</Badge>
          </div>
        </Section>

        <Section title="Bannières">
          <div className="space-y-3">
            <Banner tone="info" title="Information" icon={icon("circle-info")}>
              La prochaine séance a lieu samedi.
            </Banner>
            <Banner tone="success" title="Enregistré" icon={icon("circle-check")} />
            <Banner
              tone="warning"
              title="Profil incomplet"
              icon={icon("triangle-exclamation")}
              action={
                <Button size="sm" variant="secondary">
                  Compléter
                </Button>
              }
            >
              Ajoutez votre téléphone pour être joint en cas d'annulation.
            </Banner>
            {banner ? (
              <Banner tone="danger" title="Erreur" onDismiss={() => setBanner(false)}>
                L'envoi a échoué. Cette bannière se ferme.
              </Banner>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => setBanner(true)}>
                Réafficher la bannière d'erreur
              </Button>
            )}
          </div>
        </Section>

        <Section title="Modale">
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => setModal("simple")}>Ouvrir une modale</Button>
            <Button variant="secondary" onClick={() => setModal("locked")}>
              Modale non fermable
            </Button>
          </div>
          <Modal
            open={modal === "simple"}
            onClose={() => setModal("none")}
            title="Modifier le profil"
            description="Plein écran sur téléphone, carte centrée sur ordinateur."
            dismissible={!saving}
            footer={
              <>
                <Button variant="secondary" onClick={() => setModal("none")} disabled={saving}>
                  Annuler
                </Button>
                <Button onClick={save} loading={saving}>
                  Enregistrer
                </Button>
              </>
            }
          >
            <div className="space-y-4">
              <TextField label="Prénom" defaultValue="Toto" />
              <TextField label="Nom" defaultValue="Exemple" />
              <TextArea label="Présentation" hint="Visible par les autres membres." />
            </div>
          </Modal>
          <Modal
            open={modal === "locked"}
            onClose={() => setModal("none")}
            title="Action obligatoire"
            dismissible={false}
            size="sm"
            footer={<Button onClick={() => setModal("none")}>J'ai compris</Button>}
          >
            Ni Échap ni le fond ne ferment cette modale.
          </Modal>
        </Section>

        <Section title="Champs de formulaire">
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Nom" placeholder="Toto Exemple" required />
            <TextField
              label="Adresse mail"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              error={email.includes(".") ? undefined : "Adresse invalide"}
              hint="Celle de votre compte"
            />
            <TextField label="Désactivé" value="Lecture seule" disabled readOnly />
            <Select
              label="Commission"
              placeholder="Choisir…"
              options={[
                { value: "ressources", label: "Ressources" },
                { value: "integration", label: "Intégration" },
              ]}
              hint="Une seule à la fois"
            />
            <TextArea label="Message" error="Le message est trop court." className="sm:col-span-2" />
            <Checkbox label="Recevoir les rappels par mail" hint="Désactivable à tout moment" />
            <Checkbox label="J'accepte le règlement" error="Obligatoire" />
          </div>
        </Section>

        <Section title="États">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-ui border border-ui-border">
              <EmptyState
                icon={icon("calendar")}
                title="Aucune séance à venir"
                description="Les prochaines séances apparaîtront ici."
                action={<Button size="sm">Voir le calendrier</Button>}
              />
            </div>
            <div className="rounded-ui border border-ui-border">
              <ErrorState onRetry={() => undefined} />
            </div>
            <div className="rounded-ui border border-ui-border">
              <LoadingState />
            </div>
            <div className="rounded-ui border border-ui-border px-4">
              <LoadingState variant="skeleton" lines={4} />
            </div>
          </div>
        </Section>

        <Section title="Onglets">
          <Tabs id="demo-onglets" label="Fiche membre" tabs={longTabs} value={tab} onChange={setTab} />
          <TabPanel id="demo-onglets" value={tab} className="pt-4 text-sm text-ui-text">
            Contenu de l'onglet « {longTabs.find((t) => t.value === tab)?.value} ». Sur téléphone, la barre défile
            horizontalement.
          </TabPanel>
        </Section>

        <Section title="Tableau et cartes">
          <div className="mb-4 flex flex-wrap gap-2">
            {(["data", "loading", "error", "empty"] as const).map((state) => (
              <Button
                key={state}
                size="sm"
                variant={dataState === state ? "primary" : "secondary"}
                onClick={() => setDataState(state)}
              >
                {{ data: "Données", loading: "Chargement", error: "Erreur", empty: "Vide" }[state]}
              </Button>
            ))}
          </div>
          <DataView
            id="demo-membres"
            caption="Membres (fictifs)"
            rows={dataState === "empty" ? [] : people}
            columns={columns}
            getRowId={(p) => p.id}
            searchText={(p) => `${p.name} ${p.email}`}
            initialSort={{ key: "name", direction: "asc" }}
            loading={dataState === "loading"}
            error={dataState === "error" ? "Le réseau ne répond pas." : undefined}
            onRetry={() => setDataState("data")}
            onRowClick={(p) => console.info("Ligne choisie :", p.id)}
            empty={{ title: "Aucun membre", description: "Les membres ajoutés apparaîtront ici.", icon: icon("users") }}
          />
        </Section>
      </div>
    </div>
  );
}
