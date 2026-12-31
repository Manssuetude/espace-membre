// Screen of the commission that holds manage_session_plan (EM-071): draw the groups at random
// among the registrants, with or without a leader per group, then rework them by hand (move a
// person, take out someone who did not come, name a leader). The API checks the right again.
import { useState } from "react";
import { Button, Checkbox, EmptyState, LoadingState, Modal, Select, TextField } from "../../common";
import {
  useClearWorkGroups,
  useDrawWorkGroups,
  usePlaceInWorkGroup,
  useWorkGroupsToManage,
} from "../../../services/hooks/useWorkGroups";
import { WorkGroup, WorkGroupRegistrant } from "../../../types/session";

interface ManageWorkGroupsModalProps {
  sessionId: string;
  open: boolean;
  onClose: () => void;
}

const NO_GROUP = "";

const DrawForm = ({
  sessionId,
  hasGroups,
  registrants,
}: {
  sessionId: string;
  hasGroups: boolean;
  registrants: number;
}) => {
  const draw = useDrawWorkGroups(sessionId);
  const [count, setCount] = useState("2");
  const [withLeaders, setWithLeaders] = useState(false);
  const number = Number(count);
  const error =
    !Number.isInteger(number) || number < 1 || number > 26
      ? "Entre 1 et 26 groupes"
      : number > registrants
        ? `Pas assez d'inscrits (${registrants})`
        : undefined;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (error) return;
    draw.mutate({ numberOfGroups: number, withLeaders });
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border border-gray-200 p-4">
      <TextField
        label="Nombre de groupes"
        type="number"
        min={1}
        max={26}
        value={count}
        onChange={(event) => setCount(event.target.value)}
        error={count ? error : undefined}
        hint={hasGroups ? "Un nouveau tirage remplace les groupes actuels." : undefined}
      />
      <Checkbox
        label="Désigner un responsable par groupe"
        checked={withLeaders}
        onChange={(event) => setWithLeaders(event.target.checked)}
      />
      <Button type="submit" loading={draw.isPending} disabled={!!error}>
        Tirer au hasard
      </Button>
    </form>
  );
};

const RegistrantRow = ({
  sessionId,
  registrant,
  groups,
}: {
  sessionId: string;
  registrant: WorkGroupRegistrant;
  groups: WorkGroup[];
}) => {
  const place = usePlaceInWorkGroup(sessionId);
  const options = [{ value: NO_GROUP, label: "Aucun groupe" }, ...groups.map((g) => ({ value: g.id, label: g.name }))];
  return (
    <li className="flex flex-wrap items-end gap-3 py-2 border-b border-gray-100 last:border-0">
      <span className="flex-1 min-w-[10rem] text-sm text-gray-900 pb-3">{registrant.name}</span>
      <Select
        label={`Groupe de ${registrant.name}`}
        options={options}
        value={registrant.groupId ?? NO_GROUP}
        disabled={place.isPending}
        onChange={(event) => place.mutate({ userId: registrant.id, data: { groupId: event.target.value || null } })}
      />
      <Checkbox
        label="Responsable"
        checked={!!registrant.isLeader}
        disabled={place.isPending || registrant.groupId === null}
        onChange={(event) => place.mutate({ userId: registrant.id, data: { isLeader: event.target.checked } })}
      />
    </li>
  );
};

const ManageWorkGroupsModal = ({ sessionId, open, onClose }: ManageWorkGroupsModalProps) => {
  const { data, isLoading } = useWorkGroupsToManage(sessionId, open);
  const clear = useClearWorkGroups(sessionId);
  const groups = data?.groups ?? [];
  const registrants = data?.registrants ?? [];

  return (
    <Modal open={open} onClose={onClose} title="Gérer les groupes de travail" size="lg">
      {isLoading || !data ? (
        <LoadingState />
      ) : data.isCancelled ? (
        <EmptyState title="Séance annulée" description="Pas de groupes pour une séance annulée." />
      ) : registrants.length === 0 ? (
        <EmptyState title="Aucun inscrit" description="Les groupes se font parmi les inscrits de la séance." />
      ) : (
        <div className="space-y-5">
          <DrawForm sessionId={sessionId} hasGroups={groups.length > 0} registrants={registrants.length} />
          {groups.length > 0 && (
            <>
              <div>
                <h3 className="font-semibold text-gray-900 mb-1">Remanier à la main</h3>
                <p className="text-sm text-gray-600 mb-2">
                  Changez le groupe d'un inscrit, ou choisissez « Aucun groupe » pour une personne absente.
                </p>
                <ul>
                  {registrants.map((registrant) => (
                    <RegistrantRow key={registrant.id} sessionId={sessionId} registrant={registrant} groups={groups} />
                  ))}
                </ul>
              </div>
              <Button variant="danger" size="sm" loading={clear.isPending} onClick={() => clear.mutate()}>
                Supprimer les groupes
              </Button>
            </>
          )}
        </div>
      )}
    </Modal>
  );
};

export default ManageWorkGroupsModal;
