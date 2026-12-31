// Requests on the book, for its owner. Part of BibliothequeBookDetail (EM-087).
import { Dispatch, SetStateAction } from "react";
import { useAuth } from "../../../contexts/AuthContext";
import {
  useAcceptLibraryRequest,
  useCancelLibraryRequest,
  useCreateLibraryLoan,
  useExpireLibraryRequest,
} from "../../../services/hooks/useLibrary";
import { LibraryBook, LibraryBookRequest } from "../../../types/bibliotheque";
import { getLibraryStatusLabel } from "../../../utils/libraryUtils";
import { statusColorMap, formatDateTime, getOfferCountdown, getMemberDisplayName } from "./bookDetail";

interface BookDetailRequestsProps {
  user: ReturnType<typeof useAuth>["user"];
  isAdmin: boolean;
  isOwner: boolean;
  book: LibraryBook;
  dueDaysByRequest: Record<string, number>;
  setDueDaysByRequest: Dispatch<SetStateAction<Record<string, number>>>;
  visibleRequests: LibraryBookRequest[];
  acceptRequestMutation: ReturnType<typeof useAcceptLibraryRequest>;
  cancelRequestMutation: ReturnType<typeof useCancelLibraryRequest>;
  expireRequestMutation: ReturnType<typeof useExpireLibraryRequest>;
  createLoanMutation: ReturnType<typeof useCreateLibraryLoan>;
}

const BookDetailRequests = ({
  user,
  isAdmin,
  isOwner,
  book,
  dueDaysByRequest,
  setDueDaysByRequest,
  visibleRequests,
  acceptRequestMutation,
  cancelRequestMutation,
  expireRequestMutation,
  createLoanMutation,
}: BookDetailRequestsProps) => (
  <div className="space-y-3">
    {visibleRequests.map((request) => {
      const countdown = getOfferCountdown(request.offerExpiresAt);
      const requestOwnerId = request.ownerId || request.owner?.id || request.book?.ownerId;
      const canCreateLoan = request.status === "accepted" && (isOwner || requestOwnerId === user?.id);
      const isRequester = (request.borrowerId || request.requesterId) === user?.id;
      const dueDays = dueDaysByRequest[request.id] || book.defaultLoanDays || 21;
      const borrowerName = getMemberDisplayName(request.borrower || request.requester);

      return (
        <div key={request.id} className="p-4 rounded-xl border border-gray-200 bg-gray-50">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-2">
            <div>
              <p className="font-medium text-gray-900">{borrowerName}</p>
              <p className="text-xs text-gray-500">Demande le {formatDateTime(request.createdAt)}</p>
              {countdown && <p className="text-xs text-amber-700 mt-1">{countdown}</p>}
            </div>
            <span
              className={`px-2 py-0.5 rounded-full text-xs font-medium ${statusColorMap[request.status] || "bg-gray-100 text-gray-700"}`}
            >
              {getLibraryStatusLabel(request.status)}
            </span>
          </div>

          <div className="mt-3 flex flex-wrap gap-2 items-center">
            {request.status === "offered" && isRequester && (
              <button
                onClick={() => acceptRequestMutation.mutate(request.id)}
                className="px-3 py-1.5 rounded-lg text-xs bg-green-100 text-green-700"
              >
                Accepter l'offre
              </button>
            )}

            {(isRequester || isOwner || isAdmin) && ["queued", "offered", "accepted"].includes(request.status) && (
              <button
                onClick={() => cancelRequestMutation.mutate(request.id)}
                className="px-3 py-1.5 rounded-lg text-xs bg-red-100 text-red-700"
              >
                Annuler
              </button>
            )}

            {isAdmin && ["queued", "offered"].includes(request.status) && (
              <button
                onClick={() => expireRequestMutation.mutate(request.id)}
                className="px-3 py-1.5 rounded-lg text-xs bg-gray-200 text-gray-700"
              >
                Forcer expiration
              </button>
            )}

            {canCreateLoan && (
              <>
                <label className="text-xs text-gray-600">Durée (échéance finalisée à l'activation)</label>
                <input
                  type="number"
                  min={7}
                  max={90}
                  value={dueDays}
                  onChange={(e) =>
                    setDueDaysByRequest((prev) => ({
                      ...prev,
                      [request.id]: Math.max(7, Math.min(90, Number(e.target.value) || 21)),
                    }))
                  }
                  className="w-20 px-2 py-1 border border-gray-300 rounded text-xs"
                />
                <button
                  onClick={() =>
                    createLoanMutation.mutate({
                      requestId: request.id,
                      data: { plannedStartAt: new Date().toISOString(), dueDays },
                    })
                  }
                  className="px-3 py-1.5 rounded-lg text-xs bg-indigo-100 text-indigo-700"
                >
                  Créer prêt
                </button>
              </>
            )}
          </div>
        </div>
      );
    })}
  </div>
);

export default BookDetailRequests;
