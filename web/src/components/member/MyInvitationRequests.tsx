import { Badge, type Tone } from "../common";
import { useMyInvitationRequests } from "../../services/hooks/useInvitations";
import { InvitationRequestStatus } from "../../types/invitation";
import { formatDate } from "../../utils/dateUtils";

// « Mes demandes d'invitation » (EM-074) : la réponse du Bureau et, pour un refus, sa raison
// (bureau.v_refus_invitations). Jamais qui a répondu. Rien quand le membre n'a fait aucune demande.
const STATUS: Record<InvitationRequestStatus, { label: string; tone: Tone }> = {
  pending: { label: "En attente", tone: "warning" },
  approved: { label: "Acceptée", tone: "success" },
  rejected: { label: "Refusée", tone: "danger" },
};

const MyInvitationRequests = () => {
  const { data: requests = [] } = useMyInvitationRequests();
  if (requests.length === 0) return null;

  return (
    <div className="bg-white/80 backdrop-blur-xl rounded-2xl shadow-lg border border-gray-200/50 p-6">
      <h3 className="text-lg font-semibold text-gray-900 mb-4">Mes demandes d'invitation</h3>
      <ul className="space-y-3">
        {requests.map((request) => {
          const status = STATUS[request.status] ?? STATUS.pending;
          return (
            <li key={request.id} className="rounded-xl border border-gray-100 p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-gray-900 truncate">{request.fullName}</p>
                  <p className="text-xs text-gray-500 truncate">
                    {[request.sessionTitle, formatDate(request.createdAt)].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <Badge tone={status.tone}>{status.label}</Badge>
              </div>
              {request.status === "rejected" && request.refusalReason && (
                <p className="mt-2 text-xs text-gray-600">
                  <span className="font-medium">Raison du refus :</span> {request.refusalReason}
                </p>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
};

export default MyInvitationRequests;
