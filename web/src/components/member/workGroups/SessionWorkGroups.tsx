// Work groups on the page of a session (EM-071). The API sends them only to the registrants
// (guests included) and to the commission that holds manage_session_plan, which also gets
// the « Gérer les groupes » button.
import { useState } from "react";
import { Badge, Button } from "../../common";
import { WorkGroup } from "../../../types/session";
import { useWorkGroupPermissions } from "../../../services/hooks/useWorkGroups";
import ManageWorkGroupsModal from "./ManageWorkGroupsModal";

interface SessionWorkGroupsProps {
  sessionId: string;
  groups: WorkGroup[];
  currentUserId?: string;
  isGuest?: boolean;
}

const SessionWorkGroups = ({ sessionId, groups, currentUserId, isGuest = false }: SessionWorkGroupsProps) => {
  const { data: canManage = false } = useWorkGroupPermissions(isGuest ? "" : sessionId);
  const [open, setOpen] = useState(false);
  if (groups.length === 0 && !canManage) return null;

  return (
    <section className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="text-lg font-bold text-gray-900">Groupes de travail</h2>
        {canManage && (
          <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
            Gérer les groupes
          </Button>
        )}
      </div>
      {groups.length === 0 ? (
        <p className="text-sm text-gray-600">Les groupes ne sont pas encore faits.</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {groups.map((group) => {
            const mine = group.members.some((member) => member.id === currentUserId);
            return (
              <div
                key={group.id}
                className={`rounded-xl border p-4 ${mine ? "border-primary bg-red-50" : "border-gray-200"}`}
              >
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-semibold text-gray-900">{group.name}</h3>
                  {mine && <Badge tone="info">Votre groupe</Badge>}
                </div>
                <ul className="space-y-1 text-sm text-gray-700">
                  {group.members.map((member) => (
                    <li key={member.id} className="flex items-center gap-2">
                      <span>{member.name}</span>
                      {member.isLeader && <Badge tone="success">Responsable</Badge>}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      )}
      {canManage && <ManageWorkGroupsModal sessionId={sessionId} open={open} onClose={() => setOpen(false)} />}
    </section>
  );
};

export default SessionWorkGroups;
